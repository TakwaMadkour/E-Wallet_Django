from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from accounts import services as account_services
from core.exceptions import Forbidden, InvalidInput, NotFound
from core.factories import api_client, fund, idem, make_admin, make_customer
from wallets import services

BASE = "/api/v1/"


class MaskNameTests(SimpleTestCase):
    def test_the_first_name_stays_and_the_other_names_become_initials(self):
        self.assertEqual(services.mask_name("Sara Samir Hassan"), "Sara S. H.")
        self.assertEqual(services.mask_name("  Ali   Hassan "), "Ali H.")
        self.assertEqual(services.mask_name("Sara"), "Sara")
        self.assertEqual(services.mask_name("سارة سمير"), "سارة س.")
        self.assertEqual(services.mask_name(""), "")


class LookupRecipientServiceTests(TestCase):
    def setUp(self):
        self.ali = make_customer()
        self.sara = make_customer(
            name="Sara Samir Hassan", email="sara.lookup@example.com", phone="01055599001")
        self.admin = make_admin()

    def test_finds_the_wallet_by_phone_in_any_format(self):
        for phone in ["01055599001", "+201055599001", "+20 105 559 9001"]:
            with self.subTest(phone=phone):
                result = services.lookup_recipient(actor=self.ali, phone=phone)
                self.assertEqual(
                    result, {"wallet_id": self.sara.wallet.pk, "display_name": "Sara S. H."})

    def test_only_the_wallet_id_and_a_masked_name_are_returned(self):
        result = services.lookup_recipient(actor=self.ali, phone="01055599001")
        self.assertEqual(set(result), {"wallet_id", "display_name"})
        self.assertNotIn("Samir", str(result))

    def test_unknown_inactive_and_admin_numbers_look_exactly_the_same(self):
        account_services.set_customer_status(
            actor=self.admin, user_id=self.sara.pk, active=False)
        for phone in ["01055599002", "01055599001", self.admin.phone]:  # unknown, inactive, admin
            with self.subTest(phone=phone):
                with self.assertRaises(NotFound) as ctx:
                    services.lookup_recipient(actor=self.ali, phone=phone)
                self.assertEqual(ctx.exception.code, "RECIPIENT_NOT_FOUND")

    def test_an_invalid_phone_number_is_rejected(self):
        with self.assertRaises(InvalidInput) as ctx:
            services.lookup_recipient(actor=self.ali, phone="123")
        self.assertEqual(ctx.exception.code, "INVALID_PHONE")

    def test_only_customers_may_look_people_up(self):
        with self.assertRaises(Forbidden):
            services.lookup_recipient(actor=self.admin, phone="01055599001")


class LookupRecipientApiTests(TestCase):
    def setUp(self):
        cache.clear()  # the lookup rate limit counts requests in the cache
        self.ali = make_customer()
        self.sara = make_customer(
            name="Sara Samir Hassan", email="sara.lookup@example.com", phone="01055599001")
        self.client = api_client(self.ali)

    def test_returns_the_wallet_id_and_a_masked_name_only(self):
        response = self.client.get(
            BASE + "wallets/lookup/", {"phone": "01055599001"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
                         "wallet_id": self.sara.wallet.pk, "display_name": "Sara S. H."})

    def test_a_plus_sign_that_turned_into_a_space_still_works(self):
        # Typing +20... straight into a URL turns the "+" into a space; the API copes with that.
        response = self.client.get(
            BASE + "wallets/lookup/?phone=+201055599001")
        self.assertEqual((response.status_code, response.json()[
                         "wallet_id"]), (200, self.sara.wallet.pk))

    def test_errors(self):
        missing = self.client.get(BASE + "wallets/lookup/")
        self.assertEqual((missing.status_code, missing.json()[
                         "error"]["code"]), (400, "VALIDATION_ERROR"))
        invalid = self.client.get(BASE + "wallets/lookup/", {"phone": "123"})
        self.assertEqual((invalid.status_code, invalid.json()[
                         "error"]["code"]), (400, "INVALID_PHONE"))
        unknown = self.client.get(
            BASE + "wallets/lookup/", {"phone": "01055599002"})
        self.assertEqual((unknown.status_code, unknown.json()[
                         "error"]["code"]), (404, "RECIPIENT_NOT_FOUND"))

    def test_permissions(self):
        url = BASE + "wallets/lookup/"
        self.assertEqual(api_client().get(
            url, {"phone": "01055599001"}).status_code, 401)
        self.assertEqual(api_client(make_admin()).get(
            url, {"phone": "01055599001"}).status_code, 403)

    def test_lookups_are_limited_to_20_a_minute(self):
        statuses = [self.client.get(
            BASE + "wallets/lookup/", {"phone": "01055599002"}).status_code for _ in range(22)]
        self.assertEqual(statuses, [404] * 20 + [429, 429])
        self.assertEqual(self.client.get(BASE + "wallets/lookup/",
                         {"phone": "01055599001"}).json()["error"]["code"], "THROTTLED")

    def test_the_wallet_id_from_the_lookup_can_be_used_for_the_transfer(self):
        fund(self.ali, "100.00")
        receiver = self.client.get(
            BASE + "wallets/lookup/", {"phone": "01055599001"}).json()
        response = self.client.post(BASE + f"wallets/{self.ali.wallet.pk}/transfer/",
                                    {"to_wallet_id": receiver["wallet_id"], "amount": "25"}, format="json", **idem("lk-1"))
        self.assertEqual((response.status_code, response.json()[
                         "balance"]), (201, "75.00"))
