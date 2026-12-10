"""Small helpers shared by all the test files (users, money, API clients)."""
import itertools

from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts import services as accounts_services
from accounts.models import User
from transactions import services as transaction_services

PASSWORD = "S3curePassw0rd!"
_numbers = itertools.count(1)


def make_customer(**overrides) -> User:
    """A registered customer (with wallet). Every call produces a unique email and phone."""
    n = next(_numbers)
    data = {
        "name": f"Customer {n}",
        "email": f"customer{n}@example.com",
        "phone": f"010555{n:05d}",
        "password": PASSWORD,
    }
    data.update(overrides)
    return accounts_services.register_customer(**data)


def make_admin() -> User:
    n = next(_numbers)
    return User.objects.create_superuser(
        f"admin{n}@example.com", f"Admin {n}", f"+201299{n:06d}", PASSWORD
    )


def fund(user, amount="1000.00"):
    """Put money into a customer's wallet with a real deposit (so ledger and journal stay consistent)."""
    return transaction_services.deposit(
        actor=user, wallet_id=user.wallet.pk, amount=amount,
        idempotency_key=f"fund-{user.pk}-{next(_numbers)}",
    )


def api_client(user=None) -> APIClient:
    """An API client, logged in as `user` (without going through the login endpoint)."""
    client = APIClient()
    if user is not None:
        token = RefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def idem(key: str) -> dict:
    """Extra kwargs for client.post(): sets the Idempotency-Key header."""
    return {"HTTP_IDEMPOTENCY_KEY": key}
