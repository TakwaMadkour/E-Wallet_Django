import datetime
import threading
from concurrent.futures import ThreadPoolExecutor

from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from accounting import services as accounting_services
from accounting.models import JournalLine
from accounts import services as account_services
from audit.models import AuditLog
from core.exceptions import (
    BusinessRuleViolation, Conflict, Forbidden, InvalidInput, NotFound, ServiceError,
)
from core.factories import api_client, fund, idem, make_admin, make_customer
from notifications.models import Notification
from policies import services as policy_services
from transactions import intents, services, statements
from transactions.models import (
    IntentState, LedgerEntry, Transaction, TransactionIntentEvent, TransactionStateEvent,
    TransactionWorkflow,
)
from wallets import services as wallet_services

BASE = "/api/v1/"


def balance(user):
    return wallet_services.get_balance_minor(user.wallet.pk)


class DepositWithdrawServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        self.wallet_id = self.ali.wallet.pk

    def deposit(self, amount="100", key="d1", actor=None, wallet_id=None):
        return services.deposit(actor=actor or self.ali, wallet_id=wallet_id or self.wallet_id,
                                amount=amount, idempotency_key=key)

    def withdraw(self, amount="10", key="w1"):
        return services.withdraw(actor=self.ali, wallet_id=self.wallet_id, amount=amount, idempotency_key=key)

    def test_deposit_posts_ledger_journal_workflow_notification_and_audit(self):
        result = self.deposit("150.50")
        tx = result.transaction
        self.assertEqual(
            (result.balance_minor, result.replayed), (15050, False))
        self.assertEqual(
            (tx.transaction_type, tx.amount_minor), ("deposit", 15050))
        self.assertEqual(tx.workflow.state, "completed")
        self.assertEqual(list(tx.ledger_entries.values_list(
            "wallet_id", "amount_minor")), [(self.wallet_id, 15050)])
        lines = {(l.account_code, l.debit_minor, l.credit_minor)
                 for l in tx.journal_lines.all()}
        self.assertEqual(lines, {("cash", 15050, 0),
                         ("wallet_liability", 0, 15050)})
        self.assertEqual(TransactionStateEvent.objects.get(
            transaction=tx).new_state, "completed")
        self.assertTrue(Notification.objects.filter(
            user=self.ali, notification_type="DEPOSIT", transaction=tx).exists())
        self.assertTrue(AuditLog.objects.filter(
            action="DEPOSIT_POSTED", entity_id=str(tx.pk)).exists())

    def test_withdraw_posts_the_mirror_image(self):
        fund(self.ali, "100.00")
        result = self.withdraw("40")
        self.assertEqual(result.balance_minor, 6000)
        self.assertEqual(list(result.transaction.ledger_entries.values_list(
            "amount_minor", flat=True)), [-4000])
        lines = {(l.account_code, l.debit_minor, l.credit_minor)
                 for l in result.transaction.journal_lines.all()}
        self.assertEqual(
            lines, {("wallet_liability", 4000, 0), ("cash", 0, 4000)})
        self.assertTrue(Notification.objects.filter(
            notification_type="WITHDRAWAL").exists())

    def test_retrying_with_the_same_key_posts_nothing_twice(self):
        first = self.deposit("100", key="same")
        again = self.deposit("100", key="same")
        self.assertTrue(again.replayed)
        self.assertEqual(again.transaction.pk, first.transaction.pk)
        self.assertEqual(Transaction.objects.filter(
            idempotency_key="same").count(), 1)
        self.assertEqual(balance(self.ali), 10000)

    def test_reusing_a_key_for_a_different_request_is_a_conflict(self):
        self.deposit("100", key="same")
        with self.assertRaises(Conflict) as ctx:
            self.deposit("200", key="same")
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_the_idempotency_key_is_required_and_bounded(self):
        for key in ["", "   ", None, "k" * 101]:
            with self.subTest(key=key):
                with self.assertRaises(InvalidInput):
                    self.deposit(key=key)

    def test_invalid_amounts_are_rejected(self):
        for amount in ["0", "-1", "abc", "1.234"]:
            with self.subTest(amount=amount):
                with self.assertRaises(InvalidInput) as ctx:
                    self.deposit(amount)
                self.assertEqual(ctx.exception.code, "INVALID_AMOUNT")

    def test_only_the_owner_may_move_money_in_a_wallet(self):
        for actor in [self.sara, self.admin]:
            with self.subTest(actor=actor.role):
                with self.assertRaises(Forbidden):
                    self.deposit(actor=actor)
        with self.assertRaises(NotFound) as ctx:
            self.deposit(wallet_id=999999)
        self.assertEqual(ctx.exception.code, "WALLET_NOT_FOUND")

    def test_cannot_withdraw_more_than_the_balance(self):
        fund(self.ali, "10.00")
        with self.assertRaises(BusinessRuleViolation) as ctx:
            self.withdraw("10.01")
        self.assertEqual(ctx.exception.code, "INSUFFICIENT_FUNDS")
        self.assertEqual(ctx.exception.data, {"balance_minor": 1000})
        self.withdraw("10.00")  # exactly the balance is fine
        self.assertEqual(balance(self.ali), 0)

    def test_inactive_customers_cannot_move_money(self):
        account_services.set_customer_status(
            actor=self.admin, user_id=self.ali.pk, active=False)
        with self.assertRaises(Forbidden) as ctx:
            self.deposit()
        self.assertEqual(ctx.exception.code, "ACCOUNT_INACTIVE")

    def test_a_failed_operation_leaves_no_trace(self):
        before = (Transaction.objects.count(), LedgerEntry.objects.count(), JournalLine.objects.count(),
                  Notification.objects.count(), AuditLog.objects.count())
        with self.assertRaises(BusinessRuleViolation):
            self.withdraw("50")
        after = (Transaction.objects.count(), LedgerEntry.objects.count(), JournalLine.objects.count(),
                 Notification.objects.count(), AuditLog.objects.count())
        self.assertEqual(before, after)


class TransferServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "200.00")

    def transfer(self, amount="40", key="t1", actor=None, sender=None, receiver=None):
        return services.transfer(
            actor=actor or self.ali, sender_wallet_id=(sender or self.ali).wallet.pk,
            receiver_wallet_id=(receiver or self.sara).wallet.pk, amount=amount, idempotency_key=key)

    def set_fee(self, bps=0, fixed=0):
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=bps)
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_fixed_minor", value=fixed)

    def test_transfer_moves_money_and_notifies_both_sides(self):
        result = self.transfer("40")
        self.assertEqual(
            (balance(self.ali), balance(self.sara)), (16000, 4000))
        self.assertEqual(
            (result.balance_minor, result.receiver_balance_minor, result.fee_minor), (16000, 4000, 0))
        entries = sorted(result.transaction.ledger_entries.values_list(
            "amount_minor", flat=True))
        self.assertEqual(entries, [-4000, 4000])
        self.assertTrue(Notification.objects.filter(
            user=self.ali, notification_type="TRANSFER_SENT").exists())
        self.assertTrue(Notification.objects.filter(
            user=self.sara, notification_type="TRANSFER_RECEIVED").exists())

    def test_the_sender_pays_the_fee_and_it_becomes_revenue(self):
        self.set_fee(bps=100, fixed=50)  # 1 % + 0.50 EGP
        result = self.transfer("100")
        self.assertEqual(result.fee_minor, 150)
        self.assertEqual((balance(self.ali), balance(
            self.sara)), (20000 - 10150, 10000))
        revenue = result.transaction.journal_lines.get(
            account_code="fee_revenue")
        self.assertEqual(
            (revenue.credit_minor, revenue.wallet_id), (150, self.ali.wallet.pk))
        report = accounting_services.trial_balance(actor=self.admin)
        self.assertEqual(report["total_debits"], report["total_credits"])

    def test_retry_returns_the_original_result_including_the_fee(self):
        self.set_fee(bps=100)
        first = self.transfer("100", key="same")
        again = self.transfer("100", key="same")
        self.assertTrue(again.replayed)
        self.assertEqual((again.transaction.pk, again.fee_minor),
                         (first.transaction.pk, 100))
        self.assertEqual(balance(self.ali), 20000 - 10100)

    def test_the_balance_must_cover_amount_plus_fee(self):
        self.set_fee(fixed=150)
        with self.assertRaises(BusinessRuleViolation) as ctx:
            self.transfer("200")  # 200.00 + 1.50 > 200.00 balance
        self.assertEqual(ctx.exception.code, "INSUFFICIENT_FUNDS")
        self.assertEqual(ctx.exception.data, {
                         "balance_minor": 20000, "required_minor": 20150})

    def test_invalid_transfers(self):
        with self.assertRaises(InvalidInput) as same:
            self.transfer(receiver=self.ali)
        self.assertEqual(same.exception.code, "SAME_WALLET")
        with self.assertRaises(NotFound):
            services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk, receiver_wallet_id=999999,
                              amount="1", idempotency_key="x")
        with self.assertRaises(Forbidden):  # Sara cannot spend Ali's money
            self.transfer(actor=self.sara)
        with self.assertRaises(Forbidden):
            self.transfer(actor=self.admin)

    def test_both_accounts_must_be_active(self):
        account_services.set_customer_status(
            actor=self.admin, user_id=self.sara.pk, active=False)
        with self.assertRaises(Forbidden) as ctx:
            self.transfer()
        self.assertEqual(ctx.exception.code, "ACCOUNT_INACTIVE")


class ReversalServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "200.00")
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100)
        self.original = services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                          receiver_wallet_id=self.sara.wallet.pk, amount="100",
                                          idempotency_key="t1").transaction

    def reverse(self, tx=None, key="r1", reason="dispute", actor=None):
        return services.reverse(actor=actor or self.admin, transaction_id=(tx or self.original).pk,
                                idempotency_key=key, reason=reason)

    def test_reversal_restores_both_wallets_including_the_fee(self):
        self.assertEqual((balance(self.ali), balance(
            self.sara)), (20000 - 10100, 10000))
        result = self.reverse()
        self.assertEqual((balance(self.ali), balance(self.sara)), (20000, 0))
        reversal = result.transaction
        self.assertEqual((reversal.transaction_type,
                         reversal.reversal_of_id), ("reversal", self.original.pk))

    def test_original_is_marked_reversed_but_never_edited(self):
        self.reverse()
        original = Transaction.objects.get(pk=self.original.pk)
        self.assertEqual(original.amount_minor, 10000)
        self.assertEqual(original.workflow.state, "reversed")
        event = TransactionStateEvent.objects.filter(
            transaction=original).order_by("id").last()
        self.assertEqual((event.old_state, event.new_state, event.actor_id, event.reason),
                         ("completed", "reversed", self.admin.pk, "dispute"))
        self.assertTrue(AuditLog.objects.filter(
            action="TRANSACTION_REVERSED").exists())

    def test_books_stay_balanced_and_reconciled(self):
        self.reverse()
        report = accounting_services.trial_balance(actor=self.admin)
        self.assertEqual(report["total_debits"], report["total_credits"])
        self.assertEqual(accounting_services.run_reconciliation(
            actor=self.admin).status, "passed")

    def test_both_customers_are_notified(self):
        self.reverse()
        for user in (self.ali, self.sara):
            self.assertTrue(Notification.objects.filter(
                user=user, notification_type="TRANSACTION_REVERSED").exists())

    def test_retrying_the_same_reversal_is_safe_but_a_second_one_is_refused(self):
        first = self.reverse(key="r1")
        self.assertTrue(self.reverse(key="r1").replayed)
        with self.assertRaises(Conflict) as ctx:
            self.reverse(key="r2")
        self.assertEqual(ctx.exception.code, "ALREADY_REVERSED")
        self.assertEqual(Transaction.objects.filter(
            reversal_of=self.original).count(), 1)
        with self.assertRaises(BusinessRuleViolation) as nested:
            self.reverse(tx=first.transaction, key="r3")
        self.assertEqual(nested.exception.code, "INVALID_REVERSAL")

    def test_only_admins_may_reverse_and_the_transaction_must_exist(self):
        with self.assertRaises(Forbidden):
            self.reverse(actor=self.ali)
        with self.assertRaises(NotFound) as ctx:
            services.reverse(actor=self.admin,
                             transaction_id=999999, idempotency_key="x")
        self.assertEqual(ctx.exception.code, "TRANSACTION_NOT_FOUND")

    def test_cannot_reverse_if_the_recipient_already_spent_the_money(self):
        services.withdraw(actor=self.sara, wallet_id=self.sara.wallet.pk,
                          amount="95", idempotency_key="spend")
        with self.assertRaises(BusinessRuleViolation) as ctx:
            self.reverse()
        self.assertEqual(ctx.exception.code, "REVERSAL_INSUFFICIENT_FUNDS")
        self.assertEqual(TransactionWorkflow.objects.get(
            transaction=self.original).state, "completed")

    def test_deposits_and_withdrawals_can_be_reversed_too(self):
        withdrawal = services.withdraw(actor=self.ali, wallet_id=self.ali.wallet.pk, amount="20",
                                       idempotency_key="w1").transaction
        before = balance(self.ali)
        self.reverse(tx=withdrawal, key="rw")
        self.assertEqual(balance(self.ali), before + 2000)


class IntentServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "100.00")

    def create(self, key="i1", operation="transfer", amount="25", **extra):
        extra.setdefault("counterparty_wallet_id", self.sara.wallet.pk)
        return intents.create_intent(actor=self.ali, wallet_id=self.ali.wallet.pk, operation=operation,
                                     amount=amount, idempotency_key=key, **extra)

    def test_an_intent_is_pending_and_moves_no_money(self):
        before = balance(self.ali)
        intent, created = self.create()
        self.assertTrue(created)
        self.assertEqual((intent.state, intent.amount_minor),
                         ("pending", 2500))
        self.assertEqual(balance(self.ali), before)
        self.assertEqual(TransactionIntentEvent.objects.get(
            intent=intent).new_state, "pending")
        self.assertTrue(AuditLog.objects.filter(
            action="TRANSACTION_INTENT_CREATED").exists())

    def test_same_key_same_request_returns_the_existing_intent(self):
        first, _ = self.create()
        again, created = self.create()
        self.assertFalse(created)
        self.assertEqual(again.pk, first.pk)

    def test_same_key_different_request_conflicts(self):
        self.create()
        with self.assertRaises(Conflict):
            self.create(amount="26")

    def test_invalid_intents(self):
        with self.assertRaises(InvalidInput) as no_counterparty:
            self.create(counterparty_wallet_id=None)
        self.assertEqual(no_counterparty.exception.code,
                         "INVALID_COUNTERPARTY")
        with self.assertRaises(InvalidInput):
            self.create(counterparty_wallet_id=self.ali.wallet.pk)
        with self.assertRaises(InvalidInput) as bad_operation:
            self.create(operation="refund")
        self.assertEqual(bad_operation.exception.code, "INVALID_INTENT")
        with self.assertRaises(Forbidden):  # admins cannot create intents
            intents.create_intent(actor=self.admin, wallet_id=self.ali.wallet.pk, operation="deposit",
                                  amount="1", idempotency_key="x")

    def test_state_machine_allows_only_legal_moves(self):
        intent, _ = self.create()
        with self.assertRaises(BusinessRuleViolation) as ctx:
            intents.transition_intent(
                actor=self.admin, intent_id=intent.pk, new_state="completed")
        self.assertEqual(ctx.exception.code, "INVALID_STATE_TRANSITION")
        intents.transition_intent(
            actor=self.admin, intent_id=intent.pk, new_state="processing", reason="picked up")
        with self.assertRaises(Forbidden):  # only the customer can complete it
            intents.transition_intent(
                actor=self.admin, intent_id=intent.pk, new_state="completed")
        done = intents.transition_intent(
            actor=self.admin, intent_id=intent.pk, new_state="failed")
        self.assertEqual(done.state, IntentState.FAILED)
        self.assertEqual(intent.events.count(), 3)
        with self.assertRaises(BusinessRuleViolation):  # completed is final
            intents.transition_intent(
                actor=self.admin, intent_id=intent.pk, new_state="processing")
        self.assertTrue(Notification.objects.filter(
            user=self.ali, notification_type="INTENT_STATE_CHANGED").exists())

    def test_transition_input_and_permissions(self):
        intent, _ = self.create()
        with self.assertRaises(InvalidInput):
            intents.transition_intent(
                actor=self.admin, intent_id=intent.pk, new_state="banana")
        with self.assertRaises(NotFound):
            intents.transition_intent(
                actor=self.admin, intent_id=999999, new_state="processing")
        with self.assertRaises(Forbidden):
            intents.transition_intent(
                actor=self.ali, intent_id=intent.pk, new_state="processing")
        with self.assertRaises(Forbidden):
            intents.list_intents(actor=self.ali)
        self.assertEqual(intents.list_intents(actor=self.admin).count(), 1)


class StatementServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "100.00")
        services.withdraw(
            actor=self.ali, wallet_id=self.ali.wallet.pk, amount="20", idempotency_key="w")
        self.out = services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                     receiver_wallet_id=self.sara.wallet.pk, amount="30", idempotency_key="t1").transaction
        services.transfer(actor=self.sara, sender_wallet_id=self.sara.wallet.pk,
                          receiver_wallet_id=self.ali.wallet.pk, amount="10", idempotency_key="t2")

    def statement(self, **kwargs):
        return statements.build_statement(actor=self.ali, wallet_id=self.ali.wallet.pk, **kwargs)

    def test_totals_running_balance_and_closing_balance(self):
        result = self.statement()
        self.assertEqual(result["totals"], {"deposits_minor": 10000, "withdrawals_minor": 2000,
                                            "incoming_transfers_minor": 1000, "outgoing_transfers_minor": 3000,
                                            "fees_paid_minor": 0})
        self.assertEqual([e["balance_after_minor"]
                         for e in result["entries"]], [10000, 8000, 5000, 6000])
        self.assertEqual(
            (result["opening_balance_minor"], result["closing_balance_minor"]), (0, 6000))

    def test_a_reversal_cancels_out_the_transfer_it_reverses(self):
        extra = services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                  receiver_wallet_id=self.sara.wallet.pk, amount="5", idempotency_key="t9").transaction
        services.reverse(actor=self.admin,
                         transaction_id=extra.pk, idempotency_key="r")
        totals = self.statement()["totals"]
        # 30 + 5 - 5 (the reversed one nets out)
        self.assertEqual(totals["outgoing_transfers_minor"], 3000)
        self.assertEqual(totals["incoming_transfers_minor"], 1000)
        last = self.statement()["entries"][-1]
        self.assertEqual(
            (last["transaction_type"], last["effective_transaction_type"]), ("reversal", "transfer"))
        self.assertEqual(self.statement()["closing_balance_minor"], 6000)

    def test_fees_paid_appear_in_the_totals(self):
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_fixed_minor", value=50)
        services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk, receiver_wallet_id=self.sara.wallet.pk,
                          amount="5", idempotency_key="t3")
        self.assertEqual(self.statement()["totals"]["fees_paid_minor"], 50)

    def test_date_filters_use_opening_balance(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        future = self.statement(start_date=tomorrow)
        self.assertEqual(
            (future["entries"], future["opening_balance_minor"]), ([], 6000))
        past = self.statement(end_date=yesterday)
        self.assertEqual(
            (past["entries"], past["closing_balance_minor"]), ([], 0))
        with self.assertRaises(InvalidInput) as ctx:
            self.statement(start_date=tomorrow, end_date=yesterday)
        self.assertEqual(ctx.exception.code, "INVALID_DATE_RANGE")

    def test_who_can_read_a_statement(self):
        self.assertEqual(statements.build_statement(
            actor=self.admin, wallet_id=self.ali.wallet.pk)["closing_balance_minor"], 6000)
        with self.assertRaises(Forbidden):
            statements.build_statement(
                actor=self.sara, wallet_id=self.ali.wallet.pk)
        with self.assertRaises(NotFound):
            statements.build_statement(actor=self.ali, wallet_id=999999)

    def test_csv_exports(self):
        text = statements.statement_to_csv(self.statement())
        lines = text.strip().splitlines()
        self.assertTrue(lines[0].startswith(
            "id,transaction_id,transaction_type"))
        self.assertEqual(len(lines), 5)  # header + 4 entries
        report = statements.admin_report_to_csv(
            actor=self.admin).strip().splitlines()
        self.assertEqual(len(report), Transaction.objects.count() + 1)
        with self.assertRaises(Forbidden):
            statements.admin_report_to_csv(actor=self.ali)


class MoneyApiTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        self.client = api_client(self.ali)
        self.deposit_url = BASE + f"wallets/{self.ali.wallet.pk}/deposit/"

    def test_deposit_returns_201_then_200_for_a_retry(self):
        first = self.client.post(
            self.deposit_url, {"amount": "1000.50"}, format="json", **idem("k1"))
        self.assertEqual(first.status_code, 201)
        data = first.json()
        self.assertEqual((data["balance"], data["balance_minor"],
                         data["replayed"]), ("1000.50", 100050, False))
        self.assertEqual((data["transaction"]["transaction_type"],
                         data["transaction"]["workflow_state"]), ("deposit", "completed"))
        retry = self.client.post(
            self.deposit_url, {"amount": "1000.50"}, format="json", **idem("k1"))
        self.assertEqual((retry.status_code, retry.json()["replayed"], retry.json()[
                         "balance_minor"]), (200, True, 100050))

    def test_deposit_errors(self):
        post = lambda body, key="k": self.client.post(
            self.deposit_url, body, format="json", **idem(key))
        no_key = self.client.post(
            self.deposit_url, {"amount": "5"}, format="json")
        self.assertEqual((no_key.status_code, no_key.json()[
                         "error"]["code"]), (400, "IDEMPOTENCY_KEY_REQUIRED"))
        post({"amount": "5"}, key="k1")
        conflict = post({"amount": "7"}, key="k1")
        self.assertEqual((conflict.status_code, conflict.json()[
                         "error"]["code"]), (409, "IDEMPOTENCY_CONFLICT"))
        for bad in [{"amount": "1.234"}, {"amount": "-5"}, {"amount": "abc"}, {}]:
            with self.subTest(body=bad):
                response = post(bad, key="k2")
                self.assertEqual((response.status_code, response.json()[
                                 "error"]["code"]), (400, "VALIDATION_ERROR"))
        # a JSON number is accepted too
        self.assertEqual(post({"amount": 25}, key="k3").status_code, 201)

    def test_permissions(self):
        body = {"amount": "5"}
        self.assertEqual(api_client().post(self.deposit_url,
                         body, format="json", **idem("a")).status_code, 401)
        self.assertEqual(api_client(self.sara).post(
            self.deposit_url, body, format="json", **idem("b")).status_code, 403)
        self.assertEqual(api_client(self.admin).post(
            self.deposit_url, body, format="json", **idem("c")).status_code, 403)
        missing = self.client.post(
            BASE + "wallets/999999/deposit/", body, format="json", **idem("d"))
        self.assertEqual((missing.status_code, missing.json()[
                         "error"]["code"]), (404, "WALLET_NOT_FOUND"))

    def test_withdraw_and_insufficient_funds(self):
        fund(self.ali, "100.00")
        url = BASE + f"wallets/{self.ali.wallet.pk}/withdraw/"
        too_much = self.client.post(
            url, {"amount": "100.01"}, format="json", **idem("w1"))
        self.assertEqual((too_much.status_code, too_much.json()[
                         "error"]["code"]), (422, "INSUFFICIENT_FUNDS"))
        self.assertEqual(too_much.json()["error"]["data"], {
                         "balance_minor": 10000})
        ok = self.client.post(url, {"amount": "40"},
                              format="json", **idem("w2"))
        self.assertEqual((ok.status_code, ok.json()[
                         "balance"]), (201, "60.00"))

    def test_transfer_never_reveals_the_receivers_balance(self):
        fund(self.ali, "100.00")
        fund(self.sara, "999.00")
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100)
        response = self.client.post(BASE + f"wallets/{self.ali.wallet.pk}/transfer/",
                                    {"to_wallet_id": self.sara.wallet.pk, "amount": "50"}, format="json", **idem("t1"))
        data = response.json()
        self.assertEqual(
            (response.status_code, data["balance_minor"], data["fee_minor"], data["fee"]), (201, 4950, 50, "0.50"))
        self.assertNotIn("receiver", str(data).lower())
        self.assertNotIn("99900", str(data))
        same = self.client.post(BASE + f"wallets/{self.ali.wallet.pk}/transfer/",
                                {"to_wallet_id": self.ali.wallet.pk, "amount": "1"}, format="json", **idem("t2"))
        self.assertEqual(same.json()["error"]["code"], "SAME_WALLET")

    def test_statement_json_and_csv(self):
        fund(self.ali, "100.00")
        url = BASE + f"wallets/{self.ali.wallet.pk}/statement/"
        data = self.client.get(url).json()
        self.assertEqual((data["closing_balance"], data["totals"]["deposits_minor"], len(
            data["entries"])), ("100.00", 10000, 1))
        self.assertEqual(self.client.get(
            url + "?start_date=notadate").json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.client.get(
            url + "?start_date=2026-02-01&end_date=2026-01-01").json()["error"]["code"], "INVALID_DATE_RANGE")
        csv = self.client.get(url + "csv/")
        self.assertEqual(csv.status_code, 200)
        self.assertTrue(csv["Content-Type"].startswith("text/csv"))
        self.assertIn("attachment", csv["Content-Disposition"])
        self.assertEqual(api_client(self.sara).get(url).status_code, 403)

    def test_admin_reverses_a_transaction_over_http(self):
        fund(self.ali, "100.00")
        tx = services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk, receiver_wallet_id=self.sara.wallet.pk,
                               amount="30", idempotency_key="t1").transaction
        url = BASE + f"transactions/{tx.pk}/reverse/"
        self.assertEqual(self.client.post(
            url, {}, format="json", **idem("r0")).status_code, 403)
        admin = api_client(self.admin)
        first = admin.post(url, {"reason": "dispute"},
                           format="json", **idem("r1"))
        self.assertEqual((first.status_code, first.json()[
                         "transaction"]["reversal_of_id"]), (201, tx.pk))
        self.assertEqual(admin.post(
            url, {"reason": "dispute"}, format="json", **idem("r1")).status_code, 200)
        twice = admin.post(url, {}, format="json", **idem("r2"))
        self.assertEqual((twice.status_code, twice.json()[
                         "error"]["code"]), (409, "ALREADY_REVERSED"))
        self.assertEqual(balance(self.ali), 10000)

    def test_intents_over_http(self):
        body = {"wallet_id": self.ali.wallet.pk, "operation": "transfer", "amount": "10",
                "counterparty_wallet_id": self.sara.wallet.pk}
        created = self.client.post(
            BASE + "intents/", body, format="json", **idem("i1"))
        self.assertEqual((created.status_code, created.json()
                         ["state"]), (201, "pending"))
        again = self.client.post(
            BASE + "intents/", body, format="json", **idem("i1"))
        self.assertEqual((again.status_code, again.json()[
                         "id"]), (200, created.json()["id"]))
        self.assertEqual(self.client.get(BASE + "intents/").status_code, 403)
        admin = api_client(self.admin)
        self.assertEqual(admin.post(BASE + "intents/", body,
                         format="json", **idem("i2")).status_code, 403)
        self.assertEqual(admin.get(BASE + "intents/").json()["count"], 1)
        url = BASE + f"intents/{created.json()['id']}/transition/"
        illegal = admin.post(url, {"state": "completed"}, format="json")
        self.assertEqual((illegal.status_code, illegal.json()[
                         "error"]["code"]), (422, "INVALID_STATE_TRANSITION"))
        self.assertEqual(admin.post(url, {"state": "processing"}, format="json").json()[
                         "state"], "processing")
        self.assertEqual(admin.post(
            url, {"state": "banana"}, format="json").status_code, 400)

    def test_admin_listings_and_export(self):
        fund(self.ali, "10.00")
        admin = api_client(self.admin)
        listing = admin.get(BASE + "transactions/").json()
        self.assertEqual(
            (listing["count"], listing["results"][0]["workflow_state"]), (1, "completed"))
        self.assertEqual(
            admin.get(BASE + "ledger-entries/").json()["count"], 1)
        export = admin.get(BASE + "transactions/export/")
        self.assertTrue(export["Content-Type"].startswith("text/csv"))
        for path in ["transactions/", "ledger-entries/", "transactions/export/"]:
            self.assertEqual(self.client.get(BASE + path).status_code, 403)


class ConcurrencyTests(TransactionTestCase):
    """
    Real parallel requests against PostgreSQL (each thread has its own connection).
    This proves the wallet row locking: no overdraft, no double posting, no deadlock.
    """

    def run_parallel(self, jobs):
        barrier = threading.Barrier(len(jobs))

        def wrap(job):
            def inner():
                try:
                    barrier.wait()
                    return ("ok", job())
                except ServiceError as exc:
                    return ("error", exc.code)
                finally:
                    connection.close()
            return inner

        with ThreadPoolExecutor(len(jobs)) as pool:
            futures = [pool.submit(wrap(job)) for job in jobs]
            return [future.result() for future in futures]

    def test_parallel_withdrawals_can_never_overdraw_a_wallet(self):
        ali = make_customer()
        fund(ali, "100.00")
        results = self.run_parallel([
            lambda i=i: services.withdraw(
                actor=ali, wallet_id=ali.wallet.pk, amount="30", idempotency_key=f"race-{i}")
            for i in range(6)])
        self.assertEqual(sum(1 for kind, _ in results if kind == "ok"), 3)
        self.assertEqual([code for kind, code in results if kind == "error"], [
                         "INSUFFICIENT_FUNDS"] * 3)
        self.assertEqual(balance(ali), 1000)

    def test_parallel_retries_with_one_key_post_exactly_once(self):
        ali = make_customer()
        results = self.run_parallel([
            lambda: services.deposit(
                actor=ali, wallet_id=ali.wallet.pk, amount="10", idempotency_key="same-key")
            for _ in range(5)])
        self.assertTrue(all(kind == "ok" for kind, _ in results))
        self.assertEqual(sorted(result.replayed for _, result in results), [
                         False, True, True, True, True])
        self.assertEqual(Transaction.objects.filter(
            idempotency_key="same-key").count(), 1)
        self.assertEqual(balance(ali), 1000)

    def test_opposite_transfers_in_parallel_do_not_deadlock_or_lose_money(self):
        ali, sara = make_customer(), make_customer()
        fund(ali, "100.00")
        fund(sara, "100.00")
        jobs = []
        for i in range(3):
            jobs.append(lambda i=i: services.transfer(actor=ali, sender_wallet_id=ali.wallet.pk,
                                                      receiver_wallet_id=sara.wallet.pk, amount="1", idempotency_key=f"ab-{i}"))
            jobs.append(lambda i=i: services.transfer(actor=sara, sender_wallet_id=sara.wallet.pk,
                                                      receiver_wallet_id=ali.wallet.pk, amount="1", idempotency_key=f"ba-{i}"))
        results = self.run_parallel(jobs)
        self.assertTrue(all(kind == "ok" for kind, _ in results), results)
        self.assertEqual(balance(ali) + balance(sara), 20000)
        self.assertEqual(accounting_services.run_reconciliation(
            actor=make_admin()).status, "passed")
