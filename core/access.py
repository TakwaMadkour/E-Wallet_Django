from accounts.models import UserRole

from .exceptions import Forbidden


def _is_authenticated(user) -> bool:
    return user is not None and getattr(user, "is_authenticated", False)


def require_authenticated(user):
    if not _is_authenticated(user):
        raise Forbidden("Authentication required.")


def require_admin(user):
    if not _is_authenticated(user) or user.role != UserRole.ADMIN:
        raise Forbidden("Administrator access required.")


def require_customer(user):
    if not _is_authenticated(user) or user.role != UserRole.CUSTOMER:
        raise Forbidden("Customer authentication required.")


def authorize_wallet(wallet, user, *, allow_admin=False):
    """A customer may only touch their own wallet. Admins only where allow_admin=True."""
    require_authenticated(user)
    if allow_admin and user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.CUSTOMER and wallet.user_id == user.id:
        return
    raise Forbidden("You are not authorized to access this wallet.")
