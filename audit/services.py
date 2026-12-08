from core.access import require_admin
from core.observability import get_correlation_id

from .models import AuditLog


def record(
    *, actor, action, entity_type, entity_id=None,
    old_value=None, new_value=None, reason=None,
) -> AuditLog:
    """Append one row to the immutable audit trail. Call it INSIDE the same DB transaction
    as the change it describes, so both are saved or both are rolled back."""
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        entity_type=entity_type,
        entity_id="" if entity_id is None else str(entity_id),
        old_value="" if old_value is None else str(old_value),
        new_value="" if new_value is None else str(new_value),
        reason=reason or "",
        correlation_id=get_correlation_id() or "",
    )


def list_logs(*, actor):
    """Admin only. Returns a queryset (the view will paginate it)."""
    require_admin(actor)
    return AuditLog.objects.select_related("actor")
