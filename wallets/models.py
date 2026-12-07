from django.conf import settings
from django.db import models


class Wallet(models.Model):
    """
    One wallet per customer.

    NOTE: there is deliberately NO balance column (same rule as the desktop app).
    The balance is always SUM(ledger_entries.amount_minor) for the wallet.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="wallet"
    )
    currency = models.CharField(
        max_length=3, choices=[("EGP", "Egyptian Pound")], default="EGP"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(currency="EGP"), name="wallet_currency_is_egp"
            )
        ]

    def __str__(self):
        return f"Wallet #{self.pk} ({self.user_id})"
