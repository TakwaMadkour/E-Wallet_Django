from django.db import models
from django.db.models import Q

from core.models import ImmutableModel


class AccountCode(models.TextChoices):
    CASH = "cash", "Cash"
    WALLET_LIABILITY = "wallet_liability", "Wallet liability"
    FEE_REVENUE = "fee_revenue", "Fee revenue"


class ReconciliationStatus(models.TextChoices):
    PASSED = "passed", "Passed"
    FAILED = "failed", "Failed"


class JournalLine(ImmutableModel):
    """
    General ledger (double-entry). Every transaction posts lines whose
    total debits == total credits. A line is EITHER a debit OR a credit.
    """

    transaction = models.ForeignKey(
        "transactions.Transaction", on_delete=models.PROTECT, related_name="journal_lines"
    )
    account_code = models.CharField(max_length=30, choices=AccountCode.choices)
    # Replaces the desktop app's loose integer `account_id`: the wallet this line belongs to.
    wallet = models.ForeignKey(
        "wallets.Wallet", null=True, blank=True, on_delete=models.PROTECT,
        related_name="journal_lines",
    )
    debit_minor = models.PositiveBigIntegerField(default=0)
    credit_minor = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["account_code", "wallet"])]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(debit_minor=0, credit_minor__gt=0)
                    | Q(credit_minor=0, debit_minor__gt=0)
                ),
                name="journal_line_debit_xor_credit",
            )
        ]


class ReconciliationRun(models.Model):
    """Result of one automated integrity check (sub-ledger vs general ledger)."""

    status = models.CharField(
        max_length=10, choices=ReconciliationStatus.choices)
    # list of issue dicts; empty when passed
    discrepancies = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
