from django.test import TestCase

from core.exceptions import NotFound
from core.factories import api_client, fund, make_customer
from notifications import services
from notifications.models import Notification, NotificationType
from transactions import services as transaction_services

BASE = "/api/v1/"


class NotificationServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara = make_customer(), make_customer()

    def test_money_movements_notify_the_people_involved(self):
        fund(self.ali, "100.00")
        transaction_services.transfer(actor=self.ali, sender_wallet_id=self.ali.wallet.pk,
                                      receiver_wallet_id=self.sara.wallet.pk, amount="40", idempotency_key="t1")
        ali_types = list(services.list_for_user(
            actor=self.ali).values_list("notification_type", flat=True))
        sara_types = list(services.list_for_user(
            actor=self.sara).values_list("notification_type", flat=True))
        # newest first
        self.assertEqual(ali_types, ["TRANSFER_SENT", "DEPOSIT"])
        self.assertEqual(sara_types, ["TRANSFER_RECEIVED"])

    def test_message_uses_egp_formatting(self):
        fund(self.ali, "1234.50")
        self.assertIn("1,234.50 EGP", services.list_for_user(
            actor=self.ali).first().message)

    def test_you_only_see_your_own_notifications(self):
        services.enqueue(
            user_id=self.ali.pk, notification_type=NotificationType.DEPOSIT, title="t", message="m")
        self.assertEqual(services.list_for_user(actor=self.sara).count(), 0)

    def test_mark_read_only_works_on_your_own(self):
        note = services.enqueue(
            user_id=self.ali.pk, notification_type=NotificationType.DEPOSIT, title="t", message="m")
        with self.assertRaises(NotFound):
            services.mark_read(actor=self.sara, notification_id=note.pk)
        self.assertFalse(Notification.objects.get(pk=note.pk).is_read)
        self.assertTrue(services.mark_read(
            actor=self.ali, notification_id=note.pk).is_read)


class NotificationApiTests(TestCase):
    def test_list_and_mark_read(self):
        ali, sara = make_customer(), make_customer()
        fund(ali)
        client = api_client(ali)
        listing = client.get(BASE + "notifications/").json()
        self.assertEqual(listing["count"], 1)
        note_id = listing["results"][0]["id"]
        self.assertEqual(api_client(sara).post(
            BASE + f"notifications/{note_id}/read/").status_code, 404)
        marked = client.post(BASE + f"notifications/{note_id}/read/")
        self.assertEqual(
            (marked.status_code, marked.json()["is_read"]), (200, True))
        self.assertEqual(api_client().get(
            BASE + "notifications/").status_code, 401)
