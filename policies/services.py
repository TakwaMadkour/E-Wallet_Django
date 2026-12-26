from django.db import transaction
from django.db.models import Exists, OuterRef, Sum
from django.utils import timezone

from audit import services as audit_services
from core.access import require_admin
from core.exceptions import BusinessRuleViolation, InvalidInput
from core.money import MAX_MINOR
from transactions.models import LedgerEntry, Transaction, TransactionType

from .models import DEFAULT_POLICY_VALUES, CustomPolicy, PolicyKey, TransactionPolicy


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
    _check_custom_policies(kind, amount_minor, wallet)
    if kind in (TransactionType.TRANSFER, TransactionType.WITHDRAWAL):
        limit_key = (
            PolicyKey.DAILY_TRANSFER if kind == TransactionType.TRANSFER
            else PolicyKey.DAILY_WITHDRAWAL
        )
        if _spent_today(kind, wallet) + amount_minor > get_policy(limit_key):
            raise BusinessRuleViolation(
                "Daily transaction limit would be exceeded.", code="DAILY_LIMIT_EXCEEDED"
            )


def _check_custom_policies(kind, amount_minor, wallet) -> None:
    """Apply every active admin-created rule for this kind of operation."""
    Rule = CustomPolicy.Rule
    for policy in CustomPolicy.objects.filter(operation=kind, is_active=True):
        today = timezone.localdate()
        # This wallet's earlier operations of this kind (reversed ones don't count).
        side = "amount_minor__gt" if kind == TransactionType.DEPOSIT else "amount_minor__lt"
        moved = LedgerEntry.objects.filter(
            transaction=OuterRef("pk"), wallet=wallet, **{side: 0})
        past = Transaction.objects.filter(
            Exists(moved), transaction_type=kind, reversed_by__isnull=True)

        if policy.rule == Rule.MIN_AMOUNT:
            broken = amount_minor < policy.value
        elif policy.rule == Rule.MAX_AMOUNT:
            broken = amount_minor > policy.value
        elif policy.rule == Rule.DAILY_COUNT:
            broken = past.filter(
                created_at__date=today).count() >= policy.value
        else:
            if policy.rule == Rule.DAILY_TOTAL:
                past = past.filter(created_at__date=today)
            else:
                past = past.filter(created_at__year=today.year,
                                   created_at__month=today.month)
            spent = past.aggregate(total=Sum("amount_minor"))["total"] or 0
            broken = spent + amount_minor > policy.value

        if broken:
            raise BusinessRuleViolation(
                f"Not allowed by the policy: {policy.name}.",
                code="CUSTOM_POLICY_VIOLATION",
            )


def list_custom_policies(*, actor):
    require_admin(actor)
    return CustomPolicy.objects.all()


@transaction.atomic
def create_custom_policy(*, actor, reason, **fields) -> CustomPolicy:
    require_admin(actor)
    policy = CustomPolicy.objects.create(**fields)
    audit_services.record(
        actor=actor, action="CUSTOM_POLICY_CREATED", entity_type="custom_policy",
        entity_id=policy.pk, old_value=None,
        new_value=f"{policy.name}: {policy.operation} {policy.rule} {policy.value}",
        reason=reason,
    )
    return policy


@transaction.atomic
def update_custom_policy(*, actor, policy_id, reason, **changes) -> CustomPolicy:
    require_admin(actor)
    policy = CustomPolicy.objects.select_for_update().filter(pk=policy_id).first()
    if policy is None:
        raise InvalidInput("Unknown policy.", code="INVALID_POLICY")
    old = f"value={policy.value}, active={policy.is_active}"
    for field, value in changes.items():
        setattr(policy, field, value)
    policy.save()
    audit_services.record(
        actor=actor, action="CUSTOM_POLICY_UPDATED", entity_type="custom_policy",
        entity_id=policy.pk, old_value=old,
        new_value=f"value={policy.value}, active={policy.is_active}", reason=reason,
    )
    return policy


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
