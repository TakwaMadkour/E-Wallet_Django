from django.test import TestCase

from audit.models import AuditLog
from core.exceptions import BusinessRuleViolation, Forbidden, InvalidInput
from core.factories import api_client, fund, make_admin, make_customer
from policies import services
from policies.models import DEFAULT_POLICY_VALUES, PolicyKey
from transactions import services as transaction_services

BASE = "/api/v1/"


class PolicyServiceTests(TestCase):
    def setUp(self):
        self.admin, self.ali = make_admin(), make_customer()

    def test_defaults_apply_until_an_admin_changes_a_policy(self):
        for key in PolicyKey:
            self.assertEqual(services.get_policy(
                key), DEFAULT_POLICY_VALUES[key])
        services.set_policy(
            actor=self.admin, key="max_single_minor", value=5000)
        self.assertEqual(services.get_policy("max_single_minor"), 5000)

    def test_changes_are_audited_with_old_and_new_value(self):
        services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=100, reason="launch")
        services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=200)
        first, second = AuditLog.objects.filter(
            action="POLICY_UPDATED").order_by("id")
        self.assertEqual((first.old_value, first.new_value,
                         first.reason), ("", "100", "launch"))
        self.assertEqual((second.old_value, second.new_value), ("100", "200"))

    def test_invalid_updates_are_rejected(self):
        for key, value in [("nope", 1), ("max_single_minor", -1), ("max_single_minor", "abc"),
                           ("transfer_fee_bps", 10001), ("max_single_minor", 10**19)]:
            with self.subTest(key=key, value=value):
                with self.assertRaises(InvalidInput) as ctx:
                    services.set_policy(actor=self.admin, key=key, value=value)
                self.assertEqual(ctx.exception.code, "INVALID_POLICY")

    def test_customers_cannot_read_or_change_policies(self):
        with self.assertRaises(Forbidden):
            services.set_policy(
                actor=self.ali, key="max_single_minor", value=1)
        with self.assertRaises(Forbidden):
            services.list_policies(actor=self.ali)

    def test_fee_is_a_percentage_rounded_up_plus_a_fixed_part(self):
        self.assertEqual(services.calculate_transfer_fee(
            10000), 0)  # default: no fee
        services.set_policy(
            actor=self.admin, key="transfer_fee_bps", value=250)       # 2.5 %
        services.set_policy(
            actor=self.admin, key="transfer_fee_fixed_minor", value=5)
        self.assertEqual(services.calculate_transfer_fee(
            1001), 26 + 5)  # 25.025 rounds UP to 26

    def test_max_single_transaction_limit(self):
        services.set_policy(
            actor=self.admin, key="max_single_minor", value=10000)  # 100 EGP
        wallet_id = self.ali.wallet.pk
        transaction_services.deposit(
            actor=self.ali, wallet_id=wallet_id, amount="100.00", idempotency_key="a")
        with self.assertRaises(BusinessRuleViolation) as ctx:
            transaction_services.deposit(
                actor=self.ali, wallet_id=wallet_id, amount="100.01", idempotency_key="b")
        self.assertEqual(ctx.exception.code, "TRANSACTION_LIMIT_EXCEEDED")

    def test_daily_withdrawal_limit_ignores_reversed_withdrawals(self):
        fund(self.ali, "1000.00")
        services.set_policy(
            actor=self.admin, key="daily_withdrawal_minor", value=30000)  # 300 EGP a day
        wallet_id = self.ali.wallet.pk
        first = transaction_services.withdraw(
            actor=self.ali, wallet_id=wallet_id, amount="200", idempotency_key="w1")
        with self.assertRaises(BusinessRuleViolation) as ctx:
            transaction_services.withdraw(
                actor=self.ali, wallet_id=wallet_id, amount="150", idempotency_key="w2")
        self.assertEqual(ctx.exception.code, "DAILY_LIMIT_EXCEEDED")
        transaction_services.reverse(
            actor=self.admin, transaction_id=first.transaction.pk, idempotency_key="r1")
        transaction_services.withdraw(
            actor=self.ali, wallet_id=wallet_id, amount="150", idempotency_key="w2")  # now fine

    def test_daily_transfer_limit(self):
        fund(self.ali, "1000.00")
        sara = make_customer()
        services.set_policy(
            actor=self.admin, key="daily_transfer_minor", value=10000)  # 100 EGP a day
        transaction_services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                      receiver_wallet_id=sara.wallet.pk, amount="60", idempotency_key="t1")
        with self.assertRaises(BusinessRuleViolation) as ctx:
            transaction_services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                          receiver_wallet_id=sara.wallet.pk, amount="60", idempotency_key="t2")
        self.assertEqual(ctx.exception.code, "DAILY_LIMIT_EXCEEDED")


class PolicyApiTests(TestCase):
    def setUp(self):
        self.admin, self.ali = make_admin(), make_customer()

    def test_admin_lists_and_changes_policies(self):
        client = api_client(self.admin)
        self.assertEqual(len(client.get(BASE + "policies/").json()), 5)
        response = client.put(BASE + "policies/transfer_fee_bps/",
                              {"value": 100, "reason": "1% fee"}, format="json")
        self.assertEqual(
            (response.status_code, response.json()["value"]), (200, 100))
        bad = client.put(BASE + "policies/nope/", {"value": 1}, format="json")
        self.assertEqual((bad.status_code, bad.json()[
                         "error"]["code"]), (400, "INVALID_POLICY"))

    def test_customers_are_forbidden(self):
        client = api_client(self.ali)
        self.assertEqual(client.get(BASE + "policies/").status_code, 403)
        self.assertEqual(client.put(BASE + "policies/transfer_fee_bps/",
                         {"value": 0}, format="json").status_code, 403)
