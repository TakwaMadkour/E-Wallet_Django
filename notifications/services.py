from core.access import require_authenticated
from core.exceptions import NotFound

from .models import Notification


def enqueue(*, user_id, notification_type, title, message, transaction=None) -> Notification:
    """Create a notification. Call it inside the DB transaction of the event it announces."""
    return Notification.objects.create(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        transaction=transaction,
    )


def list_for_user(*, actor, unread_only=False):
    require_authenticated(actor)
    notifications = Notification.objects.filter(user=actor)
    return notifications.filter(is_read=False) if unread_only else notifications


def unread_count(*, actor) -> int:
    """How many notifications the user has not read yet (for the bell badge)."""
    require_authenticated(actor)
    return Notification.objects.filter(user=actor, is_read=False).count()


def mark_read(*, actor, notification_id) -> Notification:
    require_authenticated(actor)
    updated = Notification.objects.filter(
        pk=notification_id, user=actor).update(is_read=True)
    if not updated:
        raise NotFound("Notification not found.",
                       code="NOTIFICATION_NOT_FOUND")
    return Notification.objects.get(pk=notification_id)
