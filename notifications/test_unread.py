from django.test import TestCase

from core.exceptions import Forbidden
from core.factories import api_client, fund, make_customer
from notifications import services

BASE = "/api/v1/"


class UnreadServiceTests(TestCase):
    def setUp(self):
        self.ali, self.sara = make_customer(), make_customer()
        fund(self.ali, "10.00")
        fund(self.ali, "20.00")
        fund(self.sara, "30.00")

    def test_unread_only_filters_the_list(self):
        newest = services.list_for_user(actor=self.ali).first()
        services.mark_read(actor=self.ali, notification_id=newest.pk)
        self.assertEqual(services.list_for_user(actor=self.ali).count(), 2)
        unread = services.list_for_user(actor=self.ali, unread_only=True)
        self.assertEqual(unread.count(), 1)
        self.assertFalse(unread.first().is_read)

    def test_unread_count_counts_only_your_own_unread_notifications(self):
        self.assertEqual(services.unread_count(actor=self.ali), 2)
        self.assertEqual(services.unread_count(actor=self.sara), 1)
        services.mark_read(actor=self.ali, notification_id=services.list_for_user(
            actor=self.ali).first().pk)
        self.assertEqual(services.unread_count(actor=self.ali), 1)

    def test_anonymous_users_are_refused(self):
        from django.contrib.auth.models import AnonymousUser
        with self.assertRaises(Forbidden):
            services.unread_count(actor=AnonymousUser())


class UnreadApiTests(TestCase):
    def setUp(self):
        self.ali, self.sara = make_customer(), make_customer()
        for amount in ["10.00", "20.00", "30.00"]:
            fund(self.ali, amount)
        fund(self.sara, "5.00")
        self.client = api_client(self.ali)

    def test_the_list_carries_the_unread_count_for_the_bell_badge(self):
        data = self.client.get(BASE + "notifications/").json()
        self.assertEqual((data["count"], data["unread_count"]), (3, 3))
        self.assertEqual(
            set(data), {"count", "next", "previous", "results", "unread_count"})

    def test_unread_true_lists_only_unread_but_the_count_stays_the_total(self):
        first = self.client.get(
            BASE + "notifications/").json()["results"][0]["id"]
        self.client.post(BASE + f"notifications/{first}/read/")
        data = self.client.get(BASE + "notifications/",
                               {"unread": "true"}).json()
        self.assertEqual((data["count"], data["unread_count"]), (2, 2))
        self.assertTrue(all(not row["is_read"] for row in data["results"]))
        everything = self.client.get(BASE + "notifications/").json()
        self.assertEqual(
            (everything["count"], everything["unread_count"]), (3, 2))

    def test_the_count_ignores_pagination(self):
        data = self.client.get(BASE + "notifications/",
                               {"page_size": 1}).json()
        self.assertEqual((len(data["results"]), data["unread_count"]), (1, 3))

    def test_marking_read_lowers_the_count_and_other_users_are_not_counted(self):
        note = self.client.get(
            BASE + "notifications/").json()["results"][0]["id"]
        self.client.post(BASE + f"notifications/{note}/read/")
        self.assertEqual(self.client.get(
            BASE + "notifications/").json()["unread_count"], 2)
        self.assertEqual(api_client(self.sara).get(
            BASE + "notifications/").json()["unread_count"], 1)

    def test_login_is_required(self):
        self.assertEqual(api_client().get(
            BASE + "notifications/").status_code, 401)
