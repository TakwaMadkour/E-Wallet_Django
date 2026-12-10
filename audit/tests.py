from django.test import TestCase

from audit import services
from audit.models import AuditLog
from core.exceptions import Forbidden
from core.factories import api_client, idem, make_admin, make_customer
from core.observability import correlation_id_var

BASE = "/api/v1/"


class AuditServiceTests(TestCase):
    def test_record_stores_who_what_and_the_correlation_id(self):
        ali = make_customer()
        token = correlation_id_var.set("trace-42")
        try:
            row = services.record(actor=ali, action="TEST_ACTION", entity_type="thing", entity_id=7,
                                  old_value="a", new_value=5, reason="because")
        finally:
            correlation_id_var.reset(token)
        row.refresh_from_db()
        self.assertEqual((row.actor_id, row.action, row.entity_type, row.entity_id), (ali.pk, "TEST_ACTION", "thing", "7"))
        self.assertEqual((row.old_value, row.new_value, row.reason, row.correlation_id), ("a", "5", "because", "trace-42"))

    def test_system_events_have_no_actor(self):
        self.assertIsNone(services.record(actor=None, action="SYSTEM", entity_type="x").actor_id)

    def test_only_admins_read_the_audit_log(self):
        services.record(actor=None, action="A", entity_type="x")
        self.assertEqual(services.list_logs(actor=make_admin()).count(), 1)
        with self.assertRaises(Forbidden):
            services.list_logs(actor=make_customer())


class AuditApiTests(TestCase):
    def test_admin_reads_the_log_and_customers_cannot(self):
        admin, ali = make_admin(), make_customer()
        services.record(actor=ali, action="A", entity_type="x")
        self.assertEqual(api_client(admin).get(BASE + "audit-logs/").json()["count"], 1)
        self.assertEqual(api_client(ali).get(BASE + "audit-logs/").status_code, 403)

    def test_a_request_can_be_traced_from_response_header_to_audit_row(self):
        ali = make_customer()
        response = api_client(ali).post(BASE + f"wallets/{ali.wallet.pk}/deposit/", {"amount": "10"}, format="json",
                                        HTTP_X_CORRELATION_ID="req-abc-1", **idem("trace-1"))
        self.assertEqual(response["X-Correlation-ID"], "req-abc-1")
        self.assertEqual(AuditLog.objects.get(action="DEPOSIT_POSTED").correlation_id, "req-abc-1")
