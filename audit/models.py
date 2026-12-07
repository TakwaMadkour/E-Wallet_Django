from django.conf import settings
from django.db import models

from core.models import ImmutableModel


class AuditLog(ImmutableModel):
    """Immutable trail of who did what (state changes, admin actions, profile updates)."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=60)        # e.g. TRANSFER_POSTED
    entity_type = models.CharField(max_length=60)   # e.g. transaction, user
    entity_id = models.CharField(max_length=64, blank=True)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]
