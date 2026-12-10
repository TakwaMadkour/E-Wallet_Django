from django.test import TestCase

from accounts.models import User, UserRole
from core.exceptions import Conflict, Forbidden, NotFound
from core.factories import api_client, fund, idem, make_admin, make_customer
from transactions import services as transaction_services
from wallets import services

BASE = "/api/v1/"


class WalletServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()

    def test_new_wallet_is_empty_egp_with_computed_balance(self):
        wallet = services.get_wallet(
            wallet_id=self.ali.wallet.pk, actor=self.ali)
        self.assertEqual((wallet.balance_minor, wallet.currency), (0, "EGP"))

    def test_balance_is_the_sum_of_ledger_entries(self):
        fund(self.ali, "100.00")
        transaction_services.withdraw(
            actor=self.ali, wallet_id=self.ali.wallet.pk, amount="30.25", idempotency_key="w-1")
        self.assertEqual(services.get_balance_minor(self.ali.wallet.pk), 6975)
        self.assertEqual(services.get_wallet(
            wallet_id=self.ali.wallet.pk, actor=self.ali).balance_minor, 6975)

    def test_only_the_owner_or_an_admin_may_view_a_wallet(self):
        self.assertEqual(services.get_wallet(
            wallet_id=self.ali.wallet.pk, actor=self.admin).pk, self.ali.wallet.pk)
        with self.assertRaises(Forbidden):
            services.get_wallet(wallet_id=self.ali.wallet.pk, actor=self.sara)
        with self.assertRaises(NotFound):
            services.get_wallet(wallet_id=999999, actor=self.ali)

    def test_my_wallet(self):
        self.assertEqual(services.get_wallet_for_user(
            user=self.ali).pk, self.ali.wallet.pk)
        with self.assertRaises(NotFound):  # admins have no wallet
            services.get_wallet_for_user(user=self.admin)

    def test_history_is_newest_first_and_private(self):
        fund(self.ali, "10.00")
        fund(self.ali, "20.00")
        amounts = [e.amount_minor for e in services.history(
            wallet_id=self.ali.wallet.pk, actor=self.ali)]
        self.assertEqual(amounts, [2000, 1000])
        with self.assertRaises(Forbidden):
            services.history(wallet_id=self.ali.wallet.pk, actor=self.sara)

    def test_admin_can_create_a_missing_wallet_once(self):
        orphan = User.objects.create_user(email="orphan@example.com", name="Orphan",
                                          phone="+201055588888", password="S3curePassw0rd!", role=UserRole.CUSTOMER)
        wallet = services.create_wallet(actor=self.admin, user_id=orphan.pk)
        self.assertEqual(wallet.user_id, orphan.pk)
        with self.assertRaises(Conflict) as ctx:
            services.create_wallet(actor=self.admin, user_id=orphan.pk)
        self.assertEqual(ctx.exception.code, "WALLET_EXISTS")
        with self.assertRaises(NotFound):
            services.create_wallet(actor=self.admin, user_id=999999)
        with self.assertRaises(Forbidden):
            services.create_wallet(actor=self.ali, user_id=orphan.pk)


class WalletApiTests(TestCase):
    def setUp(self):
        self.ali, self.sara, self.admin = make_customer(), make_customer(), make_admin()

    def test_my_wallet_shows_balance_in_egp_and_piastres(self):
        fund(self.ali, "250.75")
        data = api_client(self.ali).get(BASE + "wallets/me/").json()
        self.assertEqual((data["id"], data["balance"], data["balance_minor"]),
                         (self.ali.wallet.pk, "250.75", 25075))

    def test_wallet_detail_permissions(self):
        url = BASE + f"wallets/{self.ali.wallet.pk}/"
        self.assertEqual(api_client(self.ali).get(url).status_code, 200)
        self.assertEqual(api_client(self.admin).get(url).status_code, 200)
        self.assertEqual(api_client(self.sara).get(url).status_code, 403)
        self.assertEqual(api_client().get(url).status_code, 401)
        self.assertEqual(api_client(self.ali).get(
            BASE + "wallets/999999/").json()["error"]["code"], "WALLET_NOT_FOUND")

    def test_history_is_paginated_newest_first(self):
        for amount in ["1.00", "2.00", "3.00"]:
            fund(self.ali, amount)
        client = api_client(self.ali)
        page = client.get(
            BASE + f"wallets/{self.ali.wallet.pk}/history/?page_size=2").json()
        self.assertEqual((page["count"], len(page["results"])), (3, 2))
        self.assertIsNotNone(page["next"])
        self.assertEqual(page["results"][0]["amount"], "3.00")
        self.assertEqual(page["results"][0]["transaction_type"], "deposit")

    def test_admin_can_create_a_wallet_but_customers_cannot(self):
        orphan = User.objects.create_user(email="orphan@example.com", name="Orphan",
                                          phone="+201055588888", password="S3curePassw0rd!", role=UserRole.CUSTOMER)
        self.assertEqual(api_client(self.ali).post(
            BASE + "wallets/", {"user_id": orphan.pk}, format="json").status_code, 403)
        created = api_client(self.admin).post(
            BASE + "wallets/", {"user_id": orphan.pk}, format="json")
        self.assertEqual((created.status_code, created.json()
                         ["balance"]), (201, "0.00"))
