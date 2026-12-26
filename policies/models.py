from django.db import models

# enum (value, label)


class PolicyKey(models.TextChoices):
    MAX_SINGLE = "max_single_minor", "Maximum single transaction (minor units)"
    DAILY_TRANSFER = "daily_transfer_minor", "Daily transfer limit (minor units)"
    DAILY_WITHDRAWAL = "daily_withdrawal_minor", "Daily withdrawal limit (minor units)"
    TRANSFER_FEE_BPS = "transfer_fee_bps", "Transfer fee (basis points, 100 = 1%)"
    TRANSFER_FEE_FIXED = "transfer_fee_fixed_minor", "Fixed transfer fee (minor units)"


# Used when a policy row does not exist yet.
DEFAULT_POLICY_VALUES = {
    PolicyKey.MAX_SINGLE: 100_000_000,
    PolicyKey.DAILY_TRANSFER: 200_000_000,
    PolicyKey.DAILY_WITHDRAWAL: 50_000_000,
    PolicyKey.TRANSFER_FEE_BPS: 0,
    PolicyKey.TRANSFER_FEE_FIXED: 0,
}


class TransactionPolicy(models.Model):
    """Admin-configurable limits and fees (one row per policy key)."""

    key = models.CharField(max_length=40, primary_key=True,
                           choices=PolicyKey.choices)
    value = models.PositiveBigIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "transaction policies"

    def __str__(self):
        return f"{self.key} = {self.value}"


class CustomPolicy(models.Model):
    """A limit created by an admin."""

    class Operation(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        WITHDRAWAL = "withdrawal", "Withdrawal"
        TRANSFER = "transfer", "Transfer"

    class Rule(models.TextChoices):
        MIN_AMOUNT = "min_amount", "Minimum amount"
        MAX_AMOUNT = "max_amount", "Maximum amount"
        DAILY_TOTAL = "daily_total", "Daily total"
        MONTHLY_TOTAL = "monthly_total", "Monthly total"
        DAILY_COUNT = "daily_count", "Operations per day"

    name = models.CharField(max_length=80)
    operation = models.CharField(max_length=20, choices=Operation.choices)
    rule = models.CharField(max_length=20, choices=Rule.choices)
    # Piastres, except for DAILY_COUNT where it is a number of operations.
    value = models.PositiveBigIntegerField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
