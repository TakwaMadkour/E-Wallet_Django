from django.db import IntegrityError, connection, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from accounting.models import JournalLine
from audit.models import AuditLog
from core.exceptions import InvalidInput
from core.factories import api_client, fund, make_admin, make_customer
from core.idempotency import request_fingerprint
from core.models import ImmutableRecordError
from core.money import format_money, to_minor_units
from core.validators import normalize_email, normalize_phone, validate_new_password
from transactions import intents
from transactions.models import (
    LedgerEntry, Transaction, TransactionIntentEvent, TransactionStateEvent, TransactionWorkflow,
)


class MoneyTests(SimpleTestCase):
    def test_converts_egp_to_piastres(self):
        self.assertEqual(to_minor_units("150.50"), 15050)
        self.assertEqual(to_minor_units(10), 1000)
        self.assertEqual(to_minor_units("0.01"), 1)
        self.assertEqual(to_minor_units(" 5 "), 500)

    def test_rejects_invalid_amounts(self):
        for bad in ["0", "-5", "abc", "1.234", "NaN", "Infinity", "", None, "9" * 30]:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidInput) as ctx:
                    to_minor_units(bad)
                self.assertEqual(ctx.exception.code, "INVALID_AMOUNT")

    def test_formats_piastres_as_egp(self):
        self.assertEqual(format_money(15050), "150.50 EGP")
        self.assertEqual(format_money(100_000_000), "1,000,000.00 EGP")
        self.assertEqual(format_money(-5), "-0.05 EGP")


class ValidatorTests(SimpleTestCase):
    def test_email_is_trimmed_and_lowercased(self):
        self.assertEqual(normalize_email(
            "  Ali@Example.COM "), "ali@example.com")

    def test_invalid_or_reserved_emails_are_rejected(self):
        for bad in ["nope", "a@", "user@smoke.test", "user@localhost", 123]:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidInput) as ctx:
                    normalize_email(bad)
                self.assertEqual(ctx.exception.code, "INVALID_EMAIL")

    def test_phone_is_normalised_to_e164(self):
        self.assertEqual(normalize_phone("01012345678"), "+201012345678")
        self.assertEqual(normalize_phone("+20 101 234 5678"), "+201012345678")

    def test_invalid_phone_is_rejected(self):
        for bad in ["123", "abc", "", None]:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidInput) as ctx:
                    normalize_phone(bad)
                self.assertEqual(ctx.exception.code, "INVALID_PHONE")

    def test_password_rules(self):
        validate_new_password("S3curePassw0rd!")  # fine
        for bad in ["short", "1234567890123", "x" * 129, None]:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidInput) as ctx:
                    validate_new_password(bad)
                self.assertEqual(ctx.exception.code, "INVALID_PASSWORD")


class IdempotencyFingerprintTests(SimpleTestCase):
    def test_same_request_same_fingerprint(self):
        self.assertEqual(request_fingerprint("transfer", [1, 2], 500),
                         request_fingerprint("transfer", [1, 2], 500))

    def test_any_difference_changes_the_fingerprint(self):
        base = request_fingerprint("transfer", [1, 2], 500)
        self.assertNotEqual(base, request_fingerprint("transfer", [1, 2], 501))
        self.assertNotEqual(base, request_fingerprint("transfer", [1, 3], 500))
        self.assertNotEqual(base, request_fingerprint("deposit", [1, 2], 500))
        self.assertNotEqual(base, request_fingerprint(
            "transfer", [1, 2], 500, {"reason": "x"}))


class AppendOnlyTests(TestCase):
    """The ledger, journal and audit trail can never be edited or deleted: not by Django, not by SQL."""

    APPEND_ONLY_MODELS = [Transaction, LedgerEntry, JournalLine, TransactionStateEvent,
                          TransactionIntentEvent, AuditLog]

    def setUp(self):
        self.ali = make_customer()
        fund(self.ali)
        intents.create_intent(actor=self.ali, wallet_id=self.ali.wallet.pk, operation="deposit",
                              amount="5", idempotency_key="append-only-1")

    def test_every_append_only_table_has_rows_to_protect(self):
        for model in self.APPEND_ONLY_MODELS:
            with self.subTest(model=model.__name__):
                self.assertTrue(model.objects.exists())

    def test_django_blocks_second_save_and_delete(self):
        row = AuditLog.objects.first()
        row.reason = "changed"
        with self.assertRaises(ImmutableRecordError):
            row.save()
        with self.assertRaises(ImmutableRecordError):
            row.delete()

    def test_database_blocks_bulk_updates(self):
        for model in self.APPEND_ONLY_MODELS:
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.update(created_at=timezone.now())

    def test_database_blocks_raw_sql_deletes(self):
        for model in self.APPEND_ONLY_MODELS:
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute(f'DELETE FROM "{model._meta.db_table}"')

    def test_inserts_are_still_allowed(self):
        before = AuditLog.objects.count()
        AuditLog.objects.create(action="TEST", entity_type="test")
        self.assertEqual(AuditLog.objects.count(), before + 1)

    def test_workflow_state_is_the_one_mutable_part(self):
        TransactionWorkflow.objects.update(state="completed")  # must not raise


class CorrelationIdMiddlewareTests(TestCase):
    def test_a_sane_incoming_id_is_kept_and_echoed(self):
        response = api_client().get("/api/v1/users/me/", HTTP_X_CORRELATION_ID="trace-123")
        self.assertEqual(response["X-Correlation-ID"], "trace-123")
        self.assertEqual(response.json()["error"]
                         ["correlation_id"], "trace-123")

    def test_an_unsafe_incoming_id_is_replaced(self):
        response = api_client().get("/api/v1/users/me/", HTTP_X_CORRELATION_ID="bad id!!\n")
        self.assertNotEqual(response["X-Correlation-ID"], "bad id!!\n")
        self.assertEqual(len(response["X-Correlation-ID"]), 36)  # a fresh UUID


class ErrorFormatTests(TestCase):
    def test_every_error_uses_the_same_shape(self):
        admin_only = api_client(make_customer()).get("/api/v1/audit-logs/")
        missing_token = api_client().get("/api/v1/users/me/")
        bad_body = api_client().post("/api/v1/auth/register/", {}, format="json")
        for response, status, code in [(admin_only, 403, "FORBIDDEN"),
                                       (missing_token, 401, "NOT_AUTHENTICATED"),
                                       (bad_body, 400, "VALIDATION_ERROR")]:
            with self.subTest(code=code):
                self.assertEqual(response.status_code, status)
                error = response.json()["error"]
                self.assertEqual(
                    set(error), {"code", "message", "data", "correlation_id"})
                self.assertEqual(error["code"], code)
