from django.conf import settings
from django.db import models

# enum(value, label)
class NotificationType(models.TextChoices):
    DEPOSIT = "DEPOSIT", "Deposit completed"
    WITHDRAWAL = "WITHDRAWAL", "Withdrawal completed"
    TRANSFER_SENT = "TRANSFER_SENT", "Transfer sent"
    TRANSFER_RECEIVED = "TRANSFER_RECEIVED", "Money received"
    TRANSACTION_REVERSED = "TRANSACTION_REVERSED", "Transaction reversed"
    ACCOUNT_STATUS_CHANGED = "ACCOUNT_STATUS_CHANGED", "Account status changed"
    INTENT_STATE_CHANGED = "INTENT_STATE_CHANGED", "Transaction request updated"


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    notification_type = models.CharField(
        max_length=30, choices=NotificationType.choices)
    title = models.CharField(max_length=200)
    message = models.TextField()
    transaction = models.ForeignKey(
        "transactions.Transaction", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["user", "is_read", "created_at"])]
