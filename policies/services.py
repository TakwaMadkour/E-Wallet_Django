from django.db import transaction
from django.db.models import Exists, OuterRef, Sum
from django.utils import timezone

from audit import services as audit_services
from core.access import require_admin
from core.exceptions import BusinessRuleViolation, InvalidInput
from core.money import MAX_MINOR
from transactions.models import LedgerEntry, Transaction, TransactionType

from .models import DEFAULT_POLICY_VALUES, PolicyKey, TransactionPolicy


def get_policy(key) -> int:
    """Current value of a policy; falls back to the default if no row exists yet."""
    key = PolicyKey(key)
    value = TransactionPolicy.objects.filter(
        key=key).values_list("value", flat=True).first()
    return int(value) if value is not None else DEFAULT_POLICY_VALUES[key]


def list_policies(*, actor) -> list[dict]:
    require_admin(actor)
    return [{"key": key.value, "label": key.label, "value": get_policy(key)} for key in PolicyKey]


def _spent_today(kind, wallet) -> int:
    """Money this wallet already sent out today (kind = 'transfer' or 'withdrawal'),
    ignoring transactions that were reversed. 'Today' follows settings.TIME_ZONE (Cairo)."""
    debited = LedgerEntry.objects.filter(
        transaction=OuterRef("pk"), wallet=wallet, amount_minor__lt=0
    )
    total = (
        Transaction.objects.filter(
            transaction_type=kind, created_at__date=timezone.localdate()
        )
        .filter(Exists(debited))
        .filter(reversed_by__isnull=True)
        .aggregate(total=Sum("amount_minor"))["total"]
    )
    return int(total or 0)


def validate_transaction(*, kind, amount_minor, wallet) -> None:
    """Raise BusinessRuleViolation if the amount breaks a limit policy."""
    if amount_minor > get_policy(PolicyKey.MAX_SINGLE):
        raise BusinessRuleViolation(
            "Amount exceeds the maximum single-transaction limit.",
            code="TRANSACTION_LIMIT_EXCEEDED",
        )
    if kind in (TransactionType.TRANSFER, TransactionType.WITHDRAWAL):
        limit_key = (
            PolicyKey.DAILY_TRANSFER if kind == TransactionType.TRANSFER
            else PolicyKey.DAILY_WITHDRAWAL
        )
        if _spent_today(kind, wallet) + amount_minor > get_policy(limit_key):
            raise BusinessRuleViolation(
                "Daily transaction limit would be exceeded.", code="DAILY_LIMIT_EXCEEDED"
            )


def calculate_transfer_fee(amount_minor) -> int:
    """Fee = percentage part (basis points, rounded UP) + fixed part."""
    bps = get_policy(PolicyKey.TRANSFER_FEE_BPS)
    fixed = get_policy(PolicyKey.TRANSFER_FEE_FIXED)
    return (amount_minor * bps + 9999) // 10000 + fixed


def set_policy(*, actor, key, value, reason="Policy update") -> TransactionPolicy:
    require_admin(actor)
    try:
        key = PolicyKey(key)
        value = int(value)
    except (ValueError, TypeError):
        raise InvalidInput("Unknown policy or invalid value.",
                           code="INVALID_POLICY")
    if value < 0:
        raise InvalidInput("Unknown policy or invalid value.",
                           code="INVALID_POLICY")
    if key == PolicyKey.TRANSFER_FEE_BPS and value > 10000:
        raise InvalidInput(
            "Transfer fee cannot exceed 100 percent.", code="INVALID_POLICY")
    if value > MAX_MINOR:
        raise InvalidInput(
            "Policy value exceeds the supported integer range.", code="INVALID_POLICY")

    with transaction.atomic():
        old = TransactionPolicy.objects.select_for_update().filter(key=key).first()
        policy, _ = TransactionPolicy.objects.update_or_create(
            key=key, defaults={"value": value})
        audit_services.record(
            actor=actor, action="POLICY_UPDATED", entity_type="transaction_policy",
            entity_id=key.value, old_value=old.value if old else None,
            new_value=value, reason=reason,
        )
    return policy
