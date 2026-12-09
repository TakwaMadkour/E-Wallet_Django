from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import ImmutableModel


# enum(value, label)
class TransactionType(models.TextChoices):
    DEPOSIT = "deposit", "Deposit"
    WITHDRAWAL = "withdrawal", "Withdrawal"
    TRANSFER = "transfer", "Transfer"
    REVERSAL = "reversal", "Reversal"

# enum(value, label)
class TransactionStatus(models.TextChoices):
    COMPLETED = "completed", "Completed"

# enum(value, label)
class WorkflowState(models.TextChoices):
    PENDING = "pending", "Pending"
    PROCESSING = "processing", "Processing"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"
    REVERSED = "reversed", "Reversed"

# enum(value, label)
class IntentOperation(models.TextChoices):
    DEPOSIT = "deposit", "Deposit"
    WITHDRAWAL = "withdrawal", "Withdrawal"
    TRANSFER = "transfer", "Transfer"

# enum(value, label)
class IntentState(models.TextChoices):
    PENDING = "pending", "Pending"
    PROCESSING = "processing", "Processing"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


# posted money movements (immutable) 
class Transaction(ImmutableModel):
    """An immutable record of a financial event (deposit, withdrawal, transfer, reversal)."""

    idempotency_key = models.CharField(max_length=100, unique=True)
    # SHA-256 fingerprint of the request
    request_hash = models.CharField(max_length=64)
    transaction_type = models.CharField(
        max_length=10, choices=TransactionType.choices)
    amount_minor = models.PositiveBigIntegerField()  # integer piastres (100 = 1 EGP)
    status = models.CharField(
        max_length=10, choices=TransactionStatus.choices, default=TransactionStatus.COMPLETED
    )
    description = models.TextField(blank=True)
    # Set only on reversal transactions. OneToOne = a transaction can be reversed at most once.
    reversal_of = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_minor__gt=0), name="transaction_amount_positive"
            )
        ]

    def __str__(self):
        return f"TX#{self.pk} {self.transaction_type} {self.amount_minor}"


class LedgerEntry(ImmutableModel):
    """Wallet sub-ledger. Positive = money in, negative = money out."""

    transaction = models.ForeignKey(
        Transaction, on_delete=models.PROTECT, related_name="ledger_entries"
    )
    wallet = models.ForeignKey(
        "wallets.Wallet", on_delete=models.PROTECT, related_name="ledger_entries"
    )
    amount_minor = models.BigIntegerField()  # signed to indicate money in(+) or out(-)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["wallet", "id"])]
        constraints = [
            models.CheckConstraint(
                condition=~Q(amount_minor=0), name="ledger_amount_not_zero"
            )
        ]


# workflow of posted transactions 
class TransactionWorkflow(models.Model):
    """Current state of a posted transaction (mutable: completed -> reversed)."""

    transaction = models.OneToOneField(
        Transaction, primary_key=True, on_delete=models.PROTECT, related_name="workflow"
    )
    state = models.CharField(max_length=12, choices=WorkflowState.choices)
    updated_at = models.DateTimeField(auto_now=True)


class TransactionStateEvent(ImmutableModel):
    """History of every state change of a transaction."""

    transaction = models.ForeignKey(
        Transaction, on_delete=models.PROTECT, related_name="state_events"
    )
    old_state = models.CharField(
        max_length=12, null=True, blank=True)  # null = first event
    new_state = models.CharField(max_length=12)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


# async "intents" (requests that do NOT move money yet) 
class TransactionIntent(models.Model):
    """A request waiting for processing. Creating one never changes any balance."""

    idempotency_key = models.CharField(max_length=100, unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transaction_intents"
    )
    wallet = models.ForeignKey(
        "wallets.Wallet", on_delete=models.PROTECT, related_name="intents"
    )
    counterparty_wallet = models.ForeignKey(
        "wallets.Wallet", null=True, blank=True, on_delete=models.PROTECT,
        related_name="counterparty_intents",
    )
    operation = models.CharField(
        max_length=10, choices=IntentOperation.choices)
    amount_minor = models.PositiveBigIntegerField()
    state = models.CharField(
        max_length=12, choices=IntentState.choices, default=IntentState.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_minor__gt=0), name="intent_amount_positive"
            )
        ]


class TransactionIntentEvent(ImmutableModel):
    """History of every state change of an intent."""

    intent = models.ForeignKey(
        TransactionIntent, on_delete=models.PROTECT, related_name="events"
    )
    old_state = models.CharField(max_length=12, null=True, blank=True)
    new_state = models.CharField(max_length=12)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
