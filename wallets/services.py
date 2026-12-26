from django.db.models import BigIntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from accounts.models import User, UserRole, UserStatus
from core.access import authorize_wallet, require_admin, require_customer
from core.exceptions import Conflict, NotFound
from core.validators import normalize_phone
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


def history(*, wallet_id, actor, filters=None):
    """Ledger entries of a wallet, newest first (a queryset the view will paginate)."""
    wallet = Wallet.objects.filter(pk=wallet_id).first()
    if wallet is None:
        raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
    authorize_wallet(wallet, actor, allow_admin=True)
    entries = (
        LedgerEntry.objects.filter(wallet=wallet)
        .select_related("transaction")
        .order_by("-id")
    )
    return _filter_history(entries, filters or {})


def _filter_history(entries, filters):
    search = filters.get("search")
    if search:
        match = Q(transaction__description__icontains=search)
        if search.isascii() and search.isdigit() and len(search) <= 18:
            match |= Q(transaction_id=int(search))
        entries = entries.filter(match)
    if "type" in filters:
        entries = entries.filter(transaction__transaction_type=filters["type"])
    if filters.get("direction") == "in":
        entries = entries.filter(amount_minor__gt=0)
    elif filters.get("direction") == "out":
        entries = entries.filter(amount_minor__lt=0)
    if "start_date" in filters:
        entries = entries.filter(created_at__date__gte=filters["start_date"])
    if "end_date" in filters:
        entries = entries.filter(created_at__date__lte=filters["end_date"])
    # Amounts arrive in EGP and are stored in piastres; money out is negative.
    if "min_amount" in filters:
        low = int(filters["min_amount"] * 100)
        entries = entries.filter(
            Q(amount_minor__gte=low) | Q(amount_minor__lte=-low))
    if "max_amount" in filters:
        high = int(filters["max_amount"] * 100)
        entries = entries.filter(amount_minor__range=(-high, high))
    return entries


# receiver lookup and balances for lists
def mask_name(name) -> str:
    """'Sara Samir Hassan' -> 'Sara S. H.'  (the first name stays, the other names become initials)."""
    parts = str(name).split()
    if not parts:
        return ""
    return " ".join([parts[0]] + [f"{part[0]}." for part in parts[1:]])


def lookup_recipient(*, actor, phone) -> dict:
    """
    For the transfer screen: find the wallet that belongs to a phone number.
    Only an ACTIVE CUSTOMER's wallet is found, and only a MASKED name is returned. An unknown number,
    an inactive customer and an admin all give the same 404, so nothing else is revealed.
    """
    require_customer(actor)
    phone = normalize_phone(phone)
    wallet = (
        Wallet.objects.select_related("user")
        .filter(user__phone=phone, user__role=UserRole.CUSTOMER, user__status=UserStatus.ACTIVE)
        .first()
    )
    if wallet is None:
        raise NotFound("No wallet was found for this phone number.",
                       code="RECIPIENT_NOT_FOUND")
    return {"wallet_id": wallet.pk, "display_name": mask_name(wallet.user.name)}


def with_user_balance(users):
    """
    Adds `balance_minor` to a queryset of users: the SUM of the ledger entries of their wallet.
    It is calculated when the list is read. It is never stored in a column.
    """
    ledger_total = (
        LedgerEntry.objects.filter(wallet__user=OuterRef("pk"))
        .values("wallet__user")
        .annotate(total=Sum("amount_minor"))
        .values("total")
    )
    return users.annotate(
        balance_minor=Coalesce(
            Subquery(ledger_total, output_field=BigIntegerField()), Value(0), output_field=BigIntegerField()
        )
    )
