from django.core.cache import cache
from django.db import transaction
from rest_framework.test import APIClient

from accounts.models import User

BASE = "/api/v1/"
PW = "S3curePassw0rd!"


class Rollback(Exception):
    pass


def api(token=None):
    client = APIClient(SERVER_NAME="localhost")
    if token:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


try:
    with transaction.atomic():  # everything below is undone at the end
        cache.clear()
        anon = api()
        for name, email, phone in [("Ali", "ali@smoketest.com", "01055500001"), ("Sara", "sara@smoketest.com", "01055500002")]:
            r = anon.post(BASE + "auth/register/", {
                          "name": name, "email": email, "phone": phone, "password": PW}, format="json")
            print(
                f"1. register {name:5} -> HTTP {r.status_code}, wallet_id = {r.json()['wallet_id']}")
        ali_wallet = User.objects.get(email="ali@smoketest.com").wallet.pk
        sara_wallet = User.objects.get(email="sara@smoketest.com").wallet.pk

        r = anon.post(BASE + "auth/login/",
                      {"identifier": "ali@smoketest.com", "password": PW}, format="json")
        ali = api(r.json()["access"])
        print("2. login            -> HTTP",
              r.status_code, "| keys:", sorted(r.json()))

        r = ali.post(BASE + f"wallets/{ali_wallet}/deposit/", {
                     "amount": "500.00"}, format="json", HTTP_IDEMPOTENCY_KEY="smoke-1")
        print("3. deposit 500      -> HTTP", r.status_code,
              "| balance:", r.json()["balance"])
        r = ali.post(BASE + f"wallets/{ali_wallet}/deposit/", {
                     "amount": "500.00"}, format="json", HTTP_IDEMPOTENCY_KEY="smoke-1")
        print("4. same request     -> HTTP", r.status_code, "| replayed:",
              r.json()["replayed"], "| balance:", r.json()["balance"])
        r = ali.post(BASE + f"wallets/{ali_wallet}/transfer/", {"to_wallet_id": sara_wallet,
                     "amount": "120.25"}, format="json", HTTP_IDEMPOTENCY_KEY="smoke-2")
        print("5. transfer 120.25  -> HTTP", r.status_code,
              "| my balance:", r.json()["balance"])
        r = ali.post(BASE + f"wallets/{ali_wallet}/withdraw/", {
                     "amount": "9999"}, format="json", HTTP_IDEMPOTENCY_KEY="smoke-3")
        print("6. withdraw 9999    -> HTTP", r.status_code,
              "|", r.json()["error"]["code"])
        r = ali.get(BASE + "customers/")
        print("7. customer -> admin endpoint -> HTTP",
              r.status_code, "|", r.json()["error"]["code"])

        User.objects.create_superuser(
            "admin@smoketest.com", "Admin", "+201055500003", PW)
        r = anon.post(BASE + "auth/login/",
                      {"identifier": "admin@smoketest.com", "password": PW}, format="json")
        admin = api(r.json()["access"])
        r = admin.get(BASE + "customers/")
        print("8. admin lists customers -> HTTP",
              r.status_code, "| count:", r.json()["count"])
        r = admin.get(BASE + "accounting/trial-balance/")
        print("9. trial balance    -> debits == credits:", r.json()
              ["total_debits"] == r.json()["total_credits"])
        r = admin.post(BASE + "accounting/reconciliations/")
        print("10. reconciliation  -> HTTP",
              r.status_code, "|", r.json()["status"])
        raise Rollback()
except Rollback:
    print("\nDone. Everything was rolled back, so your database is unchanged.")
