from django.test import TestCase

from accounts import services
from accounts.models import User
from core.factories import api_client, fund, make_admin, make_customer
from transactions import services as transaction_services
from transactions.models import LedgerEntry, Transaction
from wallets.models import Wallet

BASE = "/api/v1/"


class CustomerBalanceTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.ali = make_customer(name="Ali Hassan")
        self.sara = make_customer(name="Sara Samir")

    def balances(self):
        return {c.pk: c.balance_minor for c in services.list_customers(actor=self.admin)}

    def test_each_row_shows_the_balance_calculated_from_the_ledger(self):
        fund(self.ali, "250.75")
        transaction_services.withdraw(
            actor=self.ali, wallet_id=self.ali.wallet.pk, amount="50", idempotency_key="b1")
        self.assertEqual(self.balances(), {
                         self.ali.pk: 20075, self.sara.pk: 0})

    def test_a_customer_with_no_activity_has_a_zero_balance(self):
        self.assertEqual(self.balances(), {self.ali.pk: 0, self.sara.pk: 0})

    def test_the_balance_follows_every_transfer_and_reversal(self):
        fund(self.ali, "100.00")
        tx = transaction_services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                           receiver_wallet_id=self.sara.wallet.pk, amount="30", idempotency_key="b2").transaction
        self.assertEqual(self.balances(), {
                         self.ali.pk: 7000, self.sara.pk: 3000})
        transaction_services.reverse(
            actor=self.admin, transaction_id=tx.pk, idempotency_key="b3")
        self.assertEqual(self.balances(), {
                         self.ali.pk: 10000, self.sara.pk: 0})

    def test_the_balance_is_really_computed_not_stored(self):
        # No column anywhere holds a balance ...
        for model in (Wallet, User):
            names = [f.name for f in model._meta.get_fields()]
            self.assertFalse([n for n in names if "balance" in n],
                             f"{model.__name__} must not have a balance column")
        # ... so a ledger entry added directly shows up in the list at once.
        tx = Transaction.objects.create(
            idempotency_key="direct", request_hash="h", transaction_type="deposit", amount_minor=500)
        LedgerEntry.objects.create(
            transaction=tx, wallet=self.ali.wallet, amount_minor=500)
        self.assertEqual(self.balances()[self.ali.pk], 500)

    def test_it_costs_one_query_however_many_customers_there_are(self):
        for _ in range(5):
            fund(make_customer(), "10.00")
        with self.assertNumQueries(1):
            rows = list(services.list_customers(actor=self.admin))
        self.assertEqual(len(rows), 7)
        self.assertEqual(sum(r.balance_minor for r in rows), 5000)

    def test_search_results_carry_the_balance_too(self):
        fund(self.sara, "12.00")
        found = list(services.search_customers(actor=self.admin, term="sara"))
        self.assertEqual([(c.pk, c.balance_minor)
                         for c in found], [(self.sara.pk, 1200)])


class CustomerBalanceApiTests(TestCase):
    def test_the_admin_table_includes_balance_in_egp_and_piastres(self):
        admin, ali, sara = make_admin(), make_customer(
            name="Ali Hassan"), make_customer(name="Sara Samir")
        fund(ali, "250.75")
        client = api_client(admin)
        rows = {row["email"]: row for row in client.get(
            BASE + "customers/").json()["results"]}
        self.assertEqual(
            (rows[ali.email]["balance"], rows[ali.email]["balance_minor"]), ("250.75", 25075))
        self.assertEqual((rows[sara.email]["balance"],
                         rows[sara.email]["balance_minor"]), ("0.00", 0))
        found = client.get(BASE + "customers/?search=ali").json()["results"]
        self.assertEqual([(r["email"], r["balance"])
                         for r in found], [(ali.email, "250.75")])

    def test_other_user_responses_do_not_gain_a_balance(self):
        ali = make_customer()
        self.assertNotIn("balance", api_client(
            ali).get(BASE + "users/me/").json())
