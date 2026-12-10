from django.core.cache import cache
from django.test import TestCase

from accounts import services
from accounts.models import User, UserRole, UserStatus
from audit.models import AuditLog
from core.exceptions import AuthenticationFailed, Conflict, Forbidden, InvalidInput, NotFound
from core.factories import PASSWORD, api_client, make_admin, make_customer
from notifications.models import Notification
from wallets.models import Wallet

BASE = "/api/v1/"


class RegistrationServiceTests(TestCase):
    def test_creates_customer_with_wallet_and_clean_data(self):
        user = services.register_customer(name=" Ali ", email="Ali@Example.com",
                                          phone="01012345678", password=PASSWORD)
        self.assertEqual((user.name, user.email, user.phone),
                         ("Ali", "ali@example.com", "+201012345678"))
        self.assertEqual(user.role, UserRole.CUSTOMER)
        self.assertEqual(user.status, UserStatus.ACTIVE)
        self.assertTrue(Wallet.objects.filter(user=user).exists())

    def test_password_is_stored_hashed(self):
        user = make_customer()
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_duplicate_email_is_rejected_ignoring_case(self):
        make_customer(email="ali@example.com")
        with self.assertRaises(Conflict) as ctx:
            make_customer(email="ALI@example.com")
        self.assertEqual(ctx.exception.code, "DUPLICATE_USER")

    def test_duplicate_phone_is_rejected_in_any_format(self):
        make_customer(phone="01055599999")
        with self.assertRaises(Conflict):
            make_customer(phone="+201055599999")

    def test_failed_registration_leaves_nothing_behind(self):
        make_customer(phone="01055599999")
        users, wallets = User.objects.count(), Wallet.objects.count()
        with self.assertRaises(Conflict):
            make_customer(phone="01055599999")
        self.assertEqual(
            (User.objects.count(), Wallet.objects.count()), (users, wallets))

    def test_invalid_input_is_rejected_with_specific_codes(self):
        cases = [({"name": " "}, "INVALID_INPUT"), ({"email": "nope"}, "INVALID_EMAIL"),
                 ({"phone": "123"}, "INVALID_PHONE"), ({"password": "short"}, "INVALID_PASSWORD")]
        for overrides, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(InvalidInput) as ctx:
                    make_customer(**overrides)
                self.assertEqual(ctx.exception.code, code)


class AuthenticationServiceTests(TestCase):
    def setUp(self):
        self.ali = make_customer(email="ali@example.com", phone="01055511111")

    def test_login_with_email_ignores_case(self):
        self.assertEqual(services.authenticate(
            identifier="ALI@example.com", password=PASSWORD), self.ali)

    def test_login_with_phone_in_local_or_international_format(self):
        for identifier in ["01055511111", "+201055511111"]:
            with self.subTest(identifier=identifier):
                self.assertEqual(services.authenticate(
                    identifier=identifier, password=PASSWORD), self.ali)

    def test_wrong_password_and_unknown_user_look_identical(self):
        for identifier, password in [("ali@example.com", "wrong-wrong-wrong"), ("ghost@example.com", PASSWORD)]:
            with self.subTest(identifier=identifier):
                with self.assertRaises(AuthenticationFailed) as ctx:
                    services.authenticate(
                        identifier=identifier, password=password)
                self.assertEqual(ctx.exception.code, "INVALID_CREDENTIALS")

    def test_inactive_account_cannot_log_in(self):
        services.set_customer_status(
            actor=make_admin(), user_id=self.ali.pk, active=False)
        with self.assertRaises(Forbidden) as ctx:
            services.authenticate(
                identifier="ali@example.com", password=PASSWORD)
        self.assertEqual(ctx.exception.code, "ACCOUNT_INACTIVE")

    def test_garbage_input_is_rejected(self):
        for identifier, password in [(None, PASSWORD), ("ali@example.com", None), (" ", PASSWORD)]:
            with self.subTest(identifier=identifier):
                with self.assertRaises(AuthenticationFailed):
                    services.authenticate(
                        identifier=identifier, password=password)


class ProfileServiceTests(TestCase):
    def setUp(self):
        self.ali = make_customer(email="ali@example.com")
        self.sara = make_customer(email="sara@example.com")

    def update(self, **overrides):
        data = {"name": "Ali H", "email": "ali.h@example.com", "phone": "01055511111",
                "current_password": PASSWORD}
        data.update(overrides)
        return services.update_profile(user=self.ali, **data)

    def test_updates_profile_and_writes_audit_row(self):
        self.update()
        fresh = User.objects.get(pk=self.ali.pk)
        self.assertEqual((fresh.name, fresh.email, fresh.phone),
                         ("Ali H", "ali.h@example.com", "+201055511111"))
        self.assertTrue(AuditLog.objects.filter(
            action="PROFILE_UPDATED", entity_id=str(self.ali.pk)).exists())

    def test_requires_the_current_password(self):
        with self.assertRaises(InvalidInput) as ctx:
            self.update(current_password="nope-nope-nope")
        self.assertEqual(ctx.exception.code, "INVALID_CREDENTIALS")

    def test_duplicate_email_conflicts_and_changes_nothing(self):
        with self.assertRaises(Conflict):
            self.update(email="sara@example.com")
        self.assertEqual(User.objects.get(
            pk=self.ali.pk).email, "ali@example.com")
        # the in-memory object is restored too
        self.assertEqual(self.ali.email, "ali@example.com")

    def test_admins_cannot_use_the_customer_profile_update(self):
        with self.assertRaises(Forbidden):
            services.update_profile(user=make_admin(), current_password=PASSWORD, name="A",
                                    email="a@example.com", phone="01055511111")

    def test_change_password(self):
        services.change_password(
            user=self.ali, current_password=PASSWORD, new_password="An0therStrongPass!")
        self.assertTrue(User.objects.get(
            pk=self.ali.pk).check_password("An0therStrongPass!"))
        self.assertTrue(AuditLog.objects.filter(
            action="PASSWORD_CHANGED").exists())

    def test_change_password_checks_current_and_new(self):
        with self.assertRaises(InvalidInput) as wrong_current:
            services.change_password(
                user=self.ali, current_password="nope-nope-nope", new_password="An0therStrongPass!")
        self.assertEqual(wrong_current.exception.code, "INVALID_CREDENTIALS")
        with self.assertRaises(InvalidInput) as weak_new:
            services.change_password(
                user=self.ali, current_password=PASSWORD, new_password="short")
        self.assertEqual(weak_new.exception.code, "INVALID_PASSWORD")


class CustomerManagementServiceTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.ali = make_customer(name="Ali Hassan")
        self.sara = make_customer(name="Sara Samir")

    def test_admins_are_not_listed_as_customers(self):
        self.assertEqual(set(services.list_customers(
            actor=self.admin)), {self.ali, self.sara})

    def test_search_matches_name_email_or_phone(self):
        self.assertEqual(list(services.search_customers(
            actor=self.admin, term="hassan")), [self.ali])
        self.assertEqual(list(services.search_customers(
            actor=self.admin, term=self.sara.email)), [self.sara])
        self.assertEqual(list(services.search_customers(
            actor=self.admin, term=self.ali.phone[-6:])), [self.ali])

    def test_only_admins_may_manage_customers(self):
        for call in (lambda: services.list_customers(actor=self.ali),
                     lambda: services.search_customers(
                         actor=self.ali, term="x"),
                     lambda: services.set_customer_status(actor=self.ali, user_id=self.sara.pk, active=False)):
            with self.assertRaises(Forbidden):
                call()

    def test_status_change_notifies_the_customer_and_is_audited(self):
        services.set_customer_status(
            actor=self.admin, user_id=self.sara.pk, active=False, reason="fraud check")
        self.assertEqual(User.objects.get(
            pk=self.sara.pk).status, UserStatus.INACTIVE)
        self.assertTrue(Notification.objects.filter(
            user=self.sara, notification_type="ACCOUNT_STATUS_CHANGED").exists())
        log = AuditLog.objects.get(action="CUSTOMER_STATUS_CHANGED")
        self.assertEqual((log.old_value, log.new_value, log.reason),
                         ("active", "inactive", "fraud check"))
        services.set_customer_status(
            actor=self.admin, user_id=self.sara.pk, active=True)
        self.assertEqual(User.objects.get(
            pk=self.sara.pk).status, UserStatus.ACTIVE)

    def test_unknown_customer(self):
        with self.assertRaises(NotFound) as ctx:
            services.set_customer_status(
                actor=self.admin, user_id=999999, active=True)
        self.assertEqual(ctx.exception.code, "CUSTOMER_NOT_FOUND")


class AuthApiTests(TestCase):
    def setUp(self):
        cache.clear()  # the login throttle counts attempts in the cache
        self.client = api_client()
        self.body = {"name": "Ali", "email": "ali@example.com",
                     "phone": "01055511111", "password": PASSWORD}

    def register(self):
        return self.client.post(BASE + "auth/register/", self.body, format="json")

    def login(self, identifier="ali@example.com", password=PASSWORD):
        return self.client.post(BASE + "auth/login/", {"identifier": identifier, "password": password}, format="json")

    def test_register_returns_the_user_and_never_the_password(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual((data["email"], data["role"]),
                         ("ali@example.com", "customer"))
        self.assertIsNotNone(data["wallet_id"])
        self.assertNotIn("password", data)

    def test_register_errors(self):
        self.register()
        duplicate = self.register()
        self.assertEqual((duplicate.status_code, duplicate.json()[
                         "error"]["code"]), (409, "DUPLICATE_USER"))
        invalid = self.client.post(
            BASE + "auth/register/", {"email": "bad"}, format="json")
        self.assertEqual((invalid.status_code, invalid.json()[
                         "error"]["code"]), (400, "VALIDATION_ERROR"))
        self.assertIn("email", invalid.json()["error"]["data"])
        weak = self.client.post(BASE + "auth/register/", {**self.body, "email": "b@example.com",
                                                          "phone": "01055522222", "password": "short"}, format="json")
        self.assertEqual(weak.json()["error"]["code"], "INVALID_PASSWORD")

    def test_login_by_email_and_phone_returns_tokens(self):
        self.register()
        for identifier in ["ali@example.com", "01055511111"]:
            with self.subTest(identifier=identifier):
                response = self.login(identifier)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(set(response.json()), {
                                 "access", "refresh", "user"})

    def test_login_failures(self):
        self.register()
        wrong = self.login(password="wrong-wrong-wrong")
        self.assertEqual((wrong.status_code, wrong.json()[
                         "error"]["code"]), (401, "INVALID_CREDENTIALS"))
        user_id = User.objects.get(email="ali@example.com").pk
        api_client(make_admin()).patch(
            BASE + f"customers/{user_id}/status/", {"status": "inactive"}, format="json")
        inactive = self.login()
        self.assertEqual((inactive.status_code, inactive.json()[
                         "error"]["code"]), (403, "ACCOUNT_INACTIVE"))

    def test_login_is_throttled_after_10_attempts_a_minute(self):
        codes = [self.login("nobody@example.com",
                            "wrong-wrong-wrong").status_code for _ in range(12)]
        self.assertEqual(codes, [401] * 10 + [429, 429])
        self.assertEqual(self.login().json()["error"]["code"], "THROTTLED")

    def test_protected_endpoints_need_a_valid_token(self):
        self.assertEqual(self.client.get(BASE + "users/me/").status_code, 401)
        bad = api_client()
        bad.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        self.assertEqual(bad.get(BASE + "users/me/").status_code, 401)

    def test_me_returns_the_logged_in_user(self):
        user = make_customer()
        response = api_client(user).get(BASE + "users/me/")
        self.assertEqual((response.status_code, response.json()[
                         "email"]), (200, user.email))

    def test_refresh_rotates_and_logout_revokes_refresh_tokens(self):
        self.register()
        first = self.login().json()["refresh"]
        rotated = self.client.post(
            BASE + "auth/refresh/", {"refresh": first}, format="json")
        self.assertEqual(rotated.status_code, 200)
        second = rotated.json()["refresh"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.client.post(BASE + "auth/refresh/",
                         {"refresh": first}, format="json").status_code, 401)
        self.assertEqual(self.client.post(BASE + "auth/logout/",
                         {"refresh": second}, format="json").status_code, 204)
        self.assertEqual(self.client.post(BASE + "auth/refresh/",
                         {"refresh": second}, format="json").status_code, 401)
        bad = self.client.post(BASE + "auth/logout/",
                               {"refresh": "garbage"}, format="json")
        self.assertEqual((bad.status_code, bad.json()[
                         "error"]["code"]), (400, "INVALID_TOKEN"))

    def test_changing_the_password_revokes_all_older_tokens(self):
        self.register()
        old = api_client()
        old.credentials(HTTP_AUTHORIZATION="Bearer " +
                        self.login().json()["access"])
        self.assertEqual(old.get(BASE + "users/me/").status_code, 200)
        changed = old.post(BASE + "users/me/change-password/",
                           {"current_password": PASSWORD, "new_password": "An0therStrongPass!"}, format="json")
        self.assertEqual(changed.status_code, 204)
        self.assertEqual(old.get(BASE + "users/me/").status_code, 401)
        self.assertEqual(self.login(
            password="An0therStrongPass!").status_code, 200)

    def test_deactivating_a_customer_blocks_their_existing_token_at_once(self):
        ali = make_customer()
        token_client = api_client(ali)
        self.assertEqual(token_client.get(
            BASE + "wallets/me/").status_code, 200)
        api_client(make_admin()).patch(
            BASE + f"customers/{ali.pk}/status/", {"status": "inactive"}, format="json")
        self.assertEqual(token_client.get(
            BASE + "wallets/me/").status_code, 401)

    def test_profile_update_checks_the_current_password(self):
        ali = make_customer()
        client = api_client(ali)
        body = {"name": "New Name", "email": ali.email,
                "phone": ali.phone, "current_password": PASSWORD}
        self.assertEqual(client.put(BASE + "users/me/", body,
                         format="json").json()["name"], "New Name")
        body["current_password"] = "nope-nope-nope"
        response = client.put(BASE + "users/me/", body, format="json")
        self.assertEqual((response.status_code, response.json()[
                         "error"]["code"]), (400, "INVALID_CREDENTIALS"))

    def test_customer_management_is_admin_only(self):
        ali, sara, admin = make_customer(
            name="Ali"), make_customer(name="Sara"), make_admin()
        self.assertEqual(api_client(ali).get(
            BASE + "customers/").status_code, 403)
        listing = api_client(admin).get(BASE + "customers/").json()
        self.assertEqual(listing["count"], 2)
        found = api_client(admin).get(BASE + "customers/?search=sara").json()
        self.assertEqual([c["email"] for c in found["results"]], [sara.email])
        patch = api_client(admin).patch(
            BASE + f"customers/{sara.pk}/status/", {"status": "inactive"}, format="json")
        self.assertEqual(patch.json()["status"], "inactive")
        self.assertEqual(api_client(admin).patch(
            BASE + f"customers/{sara.pk}/status/", {"status": "bogus"}, format="json").status_code, 400)
        self.assertEqual(api_client(admin).patch(
            BASE + "customers/999999/status/", {"status": "active"}, format="json").status_code, 404)
