from django.db.models import BigIntegerField, Sum, Value
from django.db.models.functions import Coalesce

from accounts.models import User, UserRole
from core.access import authorize_wallet, require_admin
from core.exceptions import Conflict, NotFound
from transactions.models import LedgerEntry

from .models import Wallet


def _with_balance(queryset):
    """Adds `balance_minor` = SUM of the wallet's ledger entries (there is no balance column)."""
    return queryset.annotate(
        balance_minor=Coalesce(
            Sum("ledger_entries__amount_minor"), Value(0), output_field=BigIntegerField()
        )
    )


def get_balance_minor(wallet_id) -> int:
    total = LedgerEntry.objects.filter(wallet_id=wallet_id).aggregate(
        total=Coalesce(Sum("amount_minor"), Value(0),
                       output_field=BigIntegerField())
    )["total"]
    return int(total)


def create_wallet_for_user(user) -> Wallet:
    """Internal helper used by registration. No permission check here."""
    return Wallet.objects.create(user=user)


def create_wallet(*, actor, user_id) -> Wallet:
    """Admin only: create a wallet for an existing customer that has none."""
    require_admin(actor)
    customer = User.objects.filter(pk=user_id, role=UserRole.CUSTOMER).first()
    if customer is None:
        raise NotFound("Customer does not exist.", code="USER_NOT_FOUND")
    if Wallet.objects.filter(user=customer).exists():
        raise Conflict("Customer already has a wallet.", code="WALLET_EXISTS")
    return create_wallet_for_user(customer)


def get_wallet(*, wallet_id, actor) -> Wallet:
    """Owner or admin. The returned wallet has a `balance_minor` attribute."""
    wallet = _with_balance(Wallet.objects.select_related(
        "user")).filter(pk=wallet_id).first()
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    authorize_wallet(wallet, actor, allow_admin=True)
    return wallet


def get_wallet_for_user(*, user) -> Wallet:
    """The logged-in customer's own wallet (with balance_minor)."""
    wallet = _with_balance(Wallet.objects.select_related(
        "user")).filter(user=user).first()
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    return wallet


def history(*, wallet_id, actor):
    """Ledger entries of a wallet, newest first (a queryset the view will paginate)."""
    wallet = Wallet.objects.filter(pk=wallet_id).first()
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    authorize_wallet(wallet, actor, allow_admin=True)
    return (
        LedgerEntry.objects.filter(wallet=wallet)
        .select_related("transaction")
        .order_by("-id")
    )
