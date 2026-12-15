from django.test import TestCase

from audit.models import AuditLog
from accounting.models import JournalLine
from accounts import services as account_services
from core.exceptions import BusinessRuleViolation, Forbidden, InvalidInput, NotFound
from core.factories import api_client, fund, idem, make_admin, make_customer
from notifications.models import Notification
from policies import services as policy_services
from transactions import intents, services
from transactions.models import LedgerEntry, Transaction

BASE = "/api/v1/"


class QuoteTransferServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "200.00")
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100)  # 1 % fee

    def quote(self, amount="100", receiver=None, actor=None):
        return services.quote_transfer(actor=actor or self.ali, sender_wallet_id=self.ali.wallet.pk,
                                       receiver_wallet_id=(receiver or self.sara).wallet.pk, amount=amount)

    def test_the_quote_shows_fee_total_and_balance_afterwards(self):
        quote = self.quote("100")
        self.assertEqual((quote.amount_minor, quote.fee_minor,
                         quote.total_minor), (10000, 100, 10100))
        self.assertEqual(
            (quote.balance_minor, quote.balance_after_minor), (20000, 9900))
        self.assertEqual((quote.can_transfer, quote.problem), (True, None))

    def test_the_quote_is_exactly_what_the_real_transfer_then_does(self):
        quote = self.quote("100")
        result = services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                   receiver_wallet_id=self.sara.wallet.pk, amount="100", idempotency_key="q-1")
        self.assertEqual(result.fee_minor, quote.fee_minor)
        self.assertEqual(result.balance_minor, quote.balance_after_minor)

    def test_a_quote_changes_nothing(self):
        def snapshot():
            return (Transaction.objects.count(), LedgerEntry.objects.count(), JournalLine.objects.count(),
                    Notification.objects.count(), AuditLog.objects.count())
        before = snapshot()
        self.quote("100")
        self.quote("99999")
        self.assertEqual(snapshot(), before)

    def test_problems_are_reported_inside_the_quote(self):
        broke = self.quote("500")  # needs 505.00, has 200.00
        self.assertEqual(
            (broke.can_transfer, broke.problem["code"]), (False, "INSUFFICIENT_FUNDS"))
        self.assertIsNone(broke.balance_after_minor)
        self.assertEqual(broke.fee_minor, 500)  # the fee is still shown

        policy_services.set_policy(
            actor=self.admin, key="daily_transfer_minor", value=5000)
        daily = self.quote("60")
        self.assertEqual(
            (daily.can_transfer, daily.problem["code"]), (False, "DAILY_LIMIT_EXCEEDED"))

        policy_services.set_policy(
            actor=self.admin, key="max_single_minor", value=1000)
        single = self.quote("20")
        self.assertEqual(
            (single.can_transfer, single.problem["code"]), (False, "TRANSACTION_LIMIT_EXCEEDED"))

    def test_mistakes_in_the_request_raise_errors_like_a_real_transfer(self):
        with self.assertRaises(InvalidInput) as bad_amount:
            self.quote("1.234")
        self.assertEqual(bad_amount.exception.code, "INVALID_AMOUNT")
        with self.assertRaises(InvalidInput) as same:
            self.quote(receiver=self.ali)
        self.assertEqual(same.exception.code, "SAME_WALLET")
        with self.assertRaises(NotFound):
            services.quote_transfer(
                actor=self.ali, sender_wallet_id=self.ali.wallet.pk, receiver_wallet_id=999999, amount="1")
        with self.assertRaises(Forbidden):  # Sara cannot ask about Ali's wallet
            self.quote(actor=self.sara)
        with self.assertRaises(Forbidden):
            self.quote(actor=self.admin)

    def test_an_inactive_receiver_is_refused(self):
        account_services.set_customer_status(
            actor=self.admin, user_id=self.sara.pk, active=False)
        with self.assertRaises(Forbidden) as ctx:
            self.quote()
        self.assertEqual(ctx.exception.code, "ACCOUNT_INACTIVE")


class QuoteTransferApiTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "200.00")
        policy_services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100)
        self.url = BASE + f"wallets/{self.ali.wallet.pk}/transfer/quote/"
        self.client = api_client(self.ali)

    def test_returns_every_number_the_confirmation_screen_needs(self):
        response = self.client.post(
            self.url, {"to_wallet_id": self.sara.wallet.pk, "amount": "100"}, format="json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["amount"], data["fee"],
                         data["total"]), ("100.00", "1.00", "101.00"))
        self.assertEqual(
            (data["balance"], data["balance_after"]), ("200.00", "99.00"))
        self.assertEqual((data["can_transfer"], data["problem"]), (True, None))

    def test_a_blocked_transfer_is_still_a_200_with_the_reason(self):
        response = self.client.post(
            self.url, {"to_wallet_id": self.sara.wallet.pk, "amount": "500"}, format="json")
        data = response.json()
        self.assertEqual((response.status_code, data["can_transfer"],
                         data["problem"]["code"]), (200, False, "INSUFFICIENT_FUNDS"))
        self.assertIsNone(data["balance_after"])

    def test_errors_and_permissions(self):
        body = {"to_wallet_id": self.sara.wallet.pk, "amount": "10"}
        invalid = self.client.post(
            self.url, {"to_wallet_id": self.sara.wallet.pk, "amount": "-5"}, format="json")
        self.assertEqual((invalid.status_code, invalid.json()[
                         "error"]["code"]), (400, "VALIDATION_ERROR"))
        missing = self.client.post(
            self.url, {"to_wallet_id": 999999, "amount": "10"}, format="json")
        self.assertEqual((missing.status_code, missing.json()[
                         "error"]["code"]), (404, "WALLET_NOT_FOUND"))
        self.assertEqual(api_client().post(
            self.url, body, format="json").status_code, 401)
        self.assertEqual(api_client(self.admin).post(
            self.url, body, format="json").status_code, 403)
        self.assertEqual(api_client(self.sara).post(
            self.url, body, format="json").status_code, 403)

    def test_the_quote_never_reveals_anything_about_the_receiver(self):
        data = self.client.post(self.url, {
                                "to_wallet_id": self.sara.wallet.pk, "amount": "10"}, format="json").json()
        self.assertNotIn(self.sara.name, str(data))
        self.assertNotIn(self.sara.email, str(data))
        self.assertNotIn("receiver", str(data).lower())


class MyIntentsTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()
        fund(self.ali, "100.00")

    def make_intent(self, user, key, amount="5"):
        return intents.create_intent(actor=user, wallet_id=user.wallet.pk, operation="deposit",
                                     amount=amount, idempotency_key=key)[0]

    def test_a_customer_sees_only_their_own_intents_newest_first(self):
        first = self.make_intent(self.ali, "m1")
        second = self.make_intent(self.ali, "m2")
        self.make_intent(self.sara, "m3")
        mine = list(intents.list_my_intents(actor=self.ali))
        self.assertEqual([i.pk for i in mine], [second.pk, first.pk])

    def test_admins_use_the_admin_list_instead(self):
        with self.assertRaises(Forbidden):
            intents.list_my_intents(actor=self.admin)

    def test_over_http(self):
        self.make_intent(self.ali, "m1")
        self.make_intent(self.ali, "m2")
        self.make_intent(self.sara, "m3")
        data = api_client(self.ali).get(BASE + "intents/mine/").json()
        self.assertEqual((data["count"], len(data["results"])), (2, 2))
        self.assertEqual({row["wallet_id"]
                         for row in data["results"]}, {self.ali.wallet.pk})
        self.assertEqual(api_client(self.admin).get(
            BASE + "intents/mine/").status_code, 403)
        self.assertEqual(api_client().get(
            BASE + "intents/mine/").status_code, 401)
