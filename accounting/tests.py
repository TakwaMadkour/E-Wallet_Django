from django.test import TestCase

from accounting import services
from accounting.models import AccountCode, JournalLine, ReconciliationRun
from core.exceptions import Forbidden
from core.factories import api_client, fund, make_admin, make_customer
from policies import services as policy_services
from transactions import services as transaction_services
from transactions.models import LedgerEntry, Transaction

BASE = "/api/v1/"


class PostJournalTests(TestCase):
    def setUp(self):
        self.ali = make_customer()
        self.tx = Transaction.objects.create(
            idempotency_key="j", request_hash="h", transaction_type="deposit", amount_minor=100)

    def test_balanced_entry_is_posted(self):
        services.post_journal(tx=self.tx, lines=[
            {"account_code": AccountCode.CASH, "debit": 100},
            {"account_code": AccountCode.WALLET_LIABILITY, "wallet_id": self.ali.wallet.pk, "credit": 100}])
        self.assertEqual(JournalLine.objects.filter(
            transaction=self.tx).count(), 2)

    def test_bad_entries_are_refused_and_nothing_is_written(self):
        bad_entries = {
            "unbalanced": [{"account_code": "cash", "debit": 100}, {"account_code": "wallet_liability", "credit": 90}],
            "line with both sides": [{"account_code": "cash", "debit": 5, "credit": 5}, {"account_code": "cash", "credit": 0}],
            "line with neither side": [{"account_code": "cash"}],
            "empty": [],
        }
        for name, lines in bad_entries.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    services.post_journal(tx=self.tx, lines=lines)
        self.assertFalse(JournalLine.objects.filter(
            transaction=self.tx).exists())


class TrialBalanceAndReconciliationTests(TestCase):
    def setUp(self):
        self.admin, self.ali, self.sara = make_admin(), make_customer(), make_customer()
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100)

    def activity(self):
        fund(self.ali, "500.00")
        transaction_services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                      receiver_wallet_id=self.sara.wallet.pk, amount="100", idempotency_key="t1")
        transaction_services.withdraw(
            actor=self.ali, wallet_id=self.ali.wallet.pk, amount="50", idempotency_key="w1")

    def test_trial_balance_balances_and_shows_each_account(self):
        self.activity()
        report = services.trial_balance(actor=self.admin)
        self.assertEqual(report["total_debits"], report["total_credits"])
        by_code = {a["account_code"]: a for a in report["accounts"]}
        self.assertEqual(
            set(by_code), {"cash", "wallet_liability", "fee_revenue"})
        self.assertEqual(by_code["fee_revenue"]
                         ["credit_minor"], 100)  # 1 % of 100.00 EGP

    def test_reconciliation_passes_on_healthy_books(self):
        self.activity()
        run = services.run_reconciliation(actor=self.admin)
        self.assertEqual((run.status, run.discrepancies), ("passed", []))
        self.assertEqual(ReconciliationRun.objects.count(), 1)

    def test_reconciliation_detects_tampered_books(self):
        self.activity()
        tx = Transaction.objects.filter(transaction_type="withdrawal").first()
        # Inserts are still possible, so this simulates a bug or an attacker adding bad rows.
        JournalLine.objects.bulk_create(
            [JournalLine(transaction=tx, account_code="cash", debit_minor=7)])
        LedgerEntry.objects.bulk_create(
            [LedgerEntry(transaction=tx, wallet=self.ali.wallet, amount_minor=3)])
        run = services.run_reconciliation(actor=self.admin)
        kinds = {issue["type"] for issue in run.discrepancies}
        self.assertEqual(run.status, "failed")
        self.assertTrue({"UNBALANCED_JOURNAL", "TRANSACTION_WALLET_JOURNAL_MISMATCH",
                         "WALLET_RECONCILIATION_MISMATCH"} <= kinds)

    def test_only_admins_may_use_accounting(self):
        for call in (services.trial_balance, services.run_reconciliation, services.list_reconciliation_runs):
            with self.assertRaises(Forbidden):
                call(actor=self.ali)


class AccountingApiTests(TestCase):
    def test_admin_endpoints(self):
        admin, ali = make_admin(), make_customer()
        fund(ali, "100.00")
        client = api_client(admin)
        balance = client.get(BASE + "accounting/trial-balance/").json()
        self.assertEqual(balance["total_debits"], balance["total_credits"])
        run = client.post(BASE + "accounting/reconciliations/")
        self.assertEqual((run.status_code, run.json()
                         ["status"]), (201, "passed"))
        self.assertEqual(client.get(
            BASE + "accounting/reconciliations/").json()["count"], 1)

    def test_customers_are_forbidden(self):
        client = api_client(make_customer())
        for method, path in [("get", "accounting/trial-balance/"), ("post", "accounting/reconciliations/"),
                             ("get", "accounting/reconciliations/")]:
            self.assertEqual(getattr(client, method)(
                BASE + path).status_code, 403)
