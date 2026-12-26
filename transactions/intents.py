from django.db import IntegrityError, transaction

from accounts.models import UserStatus
from audit import services as audit_services
from core.access import authorize_wallet, require_admin, require_customer
from core.exceptions import BusinessRuleViolation, Conflict, Forbidden, InvalidInput, NotFound
from core.money import to_minor_units
from notifications import services as notification_services
from notifications.models import NotificationType
from wallets.models import Wallet

from . import services
from .models import IntentOperation, IntentState, TransactionIntent, TransactionIntentEvent

# Allowed moves of the state machine. completed / failed / cancelled are final.
TRANSITIONS = {
    IntentState.PENDING: {IntentState.PROCESSING, IntentState.FAILED, IntentState.CANCELLED},
    IntentState.PROCESSING: {IntentState.COMPLETED, IntentState.FAILED},
    IntentState.COMPLETED: set(),
    IntentState.FAILED: set(),
    IntentState.CANCELLED: set(),
}


def create_intent(*, actor, wallet_id, operation, amount, idempotency_key,
                  counterparty_wallet_id=None):
    """
    A customer asks for an operation that will be processed later (e.g. by a payment
    gateway worker). NO money moves and no balance changes.
    Returns (intent, created). created=False means the same request was already received.
    """
    require_customer(actor)
    if operation not in IntentOperation.values:
        raise InvalidInput(
            "Operation must be deposit, withdrawal or transfer.", code="INVALID_INTENT")
    minor = to_minor_units(amount)
    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 100:
        raise InvalidInput("A valid idempotency key is required.",
                           code="IDEMPOTENCY_KEY_REQUIRED")
    key = idempotency_key.strip()

    with transaction.atomic():
        wallet = Wallet.objects.select_related(
            "user").filter(pk=wallet_id).first()
        if wallet is None:
            raise NotFound("Wallet does not exist.", code="WALLET_NOT_FOUND")
        authorize_wallet(wallet, actor)
        if wallet.user.status != UserStatus.ACTIVE:
            raise Forbidden("Wallet owner must be active.",
                            code="ACCOUNT_INACTIVE")

        counterparty = None
        if operation == IntentOperation.TRANSFER:
            if counterparty_wallet_id is None or counterparty_wallet_id == wallet.pk:
                raise InvalidInput("A different counterparty wallet is required.",
                                   code="INVALID_COUNTERPARTY")
            counterparty = Wallet.objects.select_related(
                "user").filter(pk=counterparty_wallet_id).first()
            if counterparty is None or counterparty.user.status != UserStatus.ACTIVE:
                raise InvalidInput(
                    "Counterparty wallet is unavailable.", code="INVALID_COUNTERPARTY")

        existing = TransactionIntent.objects.filter(
            idempotency_key=key).first()
        if existing:
            same = (
                existing.user_id == actor.pk and existing.wallet_id == wallet.pk
                and existing.counterparty_wallet_id == (counterparty.pk if counterparty else None)
                and existing.operation == operation and existing.amount_minor == minor
            )
            if not same:
                raise Conflict("This key was already used for a different request.",
                               code="IDEMPOTENCY_CONFLICT")
            return existing, False

        try:
            intent = TransactionIntent.objects.create(
                idempotency_key=key, user=actor, wallet=wallet, counterparty_wallet=counterparty,
                operation=operation, amount_minor=minor, state=IntentState.PENDING)
        except IntegrityError:
            raise Conflict("Intent key is already in use.",
                           code="IDEMPOTENCY_CONFLICT")
        TransactionIntentEvent.objects.create(
            intent=intent, old_state=None, new_state=IntentState.PENDING,
            actor=actor, reason="Intent created")
        audit_services.record(actor=actor, action="TRANSACTION_INTENT_CREATED",
                              entity_type="transaction_intent", entity_id=intent.pk,
                              new_value="pending", reason=operation)
    return intent, True


def transition_intent(*, actor, intent_id, new_state, reason=None) -> TransactionIntent:
    """Admin moves an intent along the state machine."""
    require_admin(actor)
    if new_state not in IntentState.values:
        raise InvalidInput("Unknown intent state.", code="INVALID_STATE")
    with transaction.atomic():
        intent = TransactionIntent.objects.select_for_update().filter(pk=intent_id).first()
        if intent is None:
            raise NotFound("Transaction intent not found.",
                           code="INTENT_NOT_FOUND")
        old_state = intent.state
        if IntentState(new_state) not in TRANSITIONS[IntentState(old_state)]:
            raise BusinessRuleViolation(f"Cannot transition from {old_state} to {new_state}.",
                                        code="INVALID_STATE_TRANSITION")
        if new_state == IntentState.COMPLETED:
            raise Forbidden("Only the customer can turn a request into a real transaction.",
                            code="CUSTOMER_ONLY")
        intent.state = new_state
        intent.save(update_fields=["state", "updated_at"])
        TransactionIntentEvent.objects.create(
            intent=intent, old_state=old_state, new_state=new_state, actor=actor, reason=reason or "")
        audit_services.record(actor=actor, action="INTENT_STATE_CHANGED",
                              entity_type="transaction_intent", entity_id=intent.pk,
                              old_value=old_state, new_value=new_state, reason=reason)
        notification_services.enqueue(
            user_id=intent.user_id, notification_type=NotificationType.INTENT_STATE_CHANGED,
            title="Transaction request updated",
            message=f"Your request changed from {old_state} to {new_state}.")
    return intent


def _lock_own_pending_intent(actor, intent_id) -> TransactionIntent:
    require_customer(actor)
    intent = TransactionIntent.objects.select_for_update().filter(
        pk=intent_id, user=actor).first()
    if intent is None:
        raise NotFound("Transaction intent not found.",
                       code="INTENT_NOT_FOUND")
    if intent.state != IntentState.PENDING:
        raise BusinessRuleViolation(f"This request is already {intent.state}.",
                                    code="INVALID_STATE_TRANSITION")
    return intent


def _finish(intent, actor, new_state, reason):
    old_state = intent.state
    intent.state = new_state
    intent.save(update_fields=["state", "updated_at"])
    TransactionIntentEvent.objects.create(
        intent=intent, old_state=old_state, new_state=new_state, actor=actor, reason=reason)
    audit_services.record(actor=actor, action="INTENT_STATE_CHANGED",
                          entity_type="transaction_intent", entity_id=intent.pk,
                          old_value=old_state, new_value=new_state, reason=reason)


def execute_intent(*, actor, intent_id):
    """
    The customer turns their pending request into a real transaction. All limits,
    fees and balance checks apply now. If they fail, the request stays pending.
    """
    with transaction.atomic():
        intent = _lock_own_pending_intent(actor, intent_id)
        amount = f"{intent.amount_minor // 100}.{intent.amount_minor % 100:02d}"
        key = f"intent-{intent.pk}-{intent.idempotency_key}"[:100]
        if intent.operation == IntentOperation.TRANSFER:
            result = services.transfer(
                actor=actor, sender_wallet_id=intent.wallet_id,
                receiver_wallet_id=intent.counterparty_wallet_id,
                amount=amount, idempotency_key=key)
        else:
            post = (services.deposit if intent.operation == IntentOperation.DEPOSIT
                    else services.withdraw)
            result = post(actor=actor, wallet_id=intent.wallet_id,
                          amount=amount, idempotency_key=key)
        _finish(intent, actor, IntentState.COMPLETED,
                "Executed by the customer")
    return intent, result


def cancel_intent(*, actor, intent_id) -> TransactionIntent:
    with transaction.atomic():
        intent = _lock_own_pending_intent(actor, intent_id)
        _finish(intent, actor, IntentState.CANCELLED,
                "Cancelled by the customer")
    return intent


def list_intents(*, actor):
    require_admin(actor)
    return TransactionIntent.objects.select_related("user", "wallet")


def list_my_intents(*, actor):
    """A customer's own requests, newest first."""
    require_customer(actor)
    return TransactionIntent.objects.filter(user=actor).select_related("wallet")
