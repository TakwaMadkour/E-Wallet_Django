from django.db import IntegrityError, transaction
from django.db.models import Q

from audit import services as audit_services
from core.access import require_admin, require_authenticated, require_customer
from core.exceptions import AuthenticationFailed, Conflict, Forbidden, InvalidInput, NotFound
from core.observability import log_event
from core.validators import normalize_email, normalize_phone, validate_new_password
from notifications import services as notification_services
from notifications.models import NotificationType
from wallets import services as wallet_services

from .models import User, UserRole, UserStatus


# ---------------------------------------------------------------- registration & login
def register_customer(*, name, email, phone, password) -> User:
    """Create a customer AND their wallet in one atomic step."""
    if not all(isinstance(x, str) and x.strip() for x in (name, email, phone, password)):
        raise InvalidInput("All registration fields are required.")
    email = normalize_email(email)
    phone = normalize_phone(phone)
    name = name.strip()
    validate_new_password(password, User(email=email, name=name))
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=email, name=name, phone=phone, password=password)
            wallet_services.create_wallet_for_user(user)
    except IntegrityError:
        raise Conflict(
            "Email or phone number is already registered.", code="DUPLICATE_USER")
    return user


def _find_by_identifier(identifier) -> User | None:
    if "@" in identifier:
        return User.objects.filter(email__iexact=identifier).first()
    try:
        identifier = normalize_phone(identifier)
    except InvalidInput:
        pass  # not a valid phone number: it simply won't match anyone
    return User.objects.filter(phone=identifier).first()


def authenticate(*, identifier, password) -> User:
    """Check email-or-phone + password. The login endpoint will call this, then issue a token."""
    if (
        not isinstance(identifier, str) or not isinstance(password, str)
        or not identifier.strip() or len(password) > 128
    ):
        raise AuthenticationFailed("Incorrect login details.")
    user = _find_by_identifier(identifier.strip())
    if user is None:
        User().set_password(password)  # spend the same time as a real check (timing attacks)
    if user is None or not user.check_password(password):
        log_event("authentication_failed", operation="login",
                  result_code="INVALID_CREDENTIALS")
        raise AuthenticationFailed(
            "Incorrect login details.", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise Forbidden("This account is inactive.", code="ACCOUNT_INACTIVE")
    log_event("authentication_succeeded", user_id=user.pk,
              operation="login", result_code="LOGIN_SUCCESS")
    return user


# ---------------------------------------------------------------- own profile
def update_profile(*, user, current_password, name, email, phone) -> User:
    require_customer(user)
    if not all(isinstance(x, str) and x.strip() for x in (name, email, phone)):
        raise InvalidInput("All profile fields are required.")
    email = normalize_email(email)
    phone = normalize_phone(phone)
    name = name.strip()
    if not isinstance(current_password, str) or not user.check_password(current_password):
        raise InvalidInput("Current password is incorrect.",
                           code="INVALID_CREDENTIALS")

    old_values = {"name": user.name, "email": user.email, "phone": user.phone}
    try:
        with transaction.atomic():
            user.name, user.email, user.phone = name, email, phone
            user.save(update_fields=["name", "email", "phone"])
            audit_services.record(
                actor=user, action="PROFILE_UPDATED", entity_type="user", entity_id=user.pk,
                old_value=old_values,
                new_value={"name": user.name,
                           "email": user.email, "phone": user.phone},
            )
    except IntegrityError:
        user.refresh_from_db()  # undo the in-memory changes
        raise Conflict("Email or phone number is already in use.",
                       code="DUPLICATE_USER")
    return user


def change_password(*, user, current_password, new_password) -> None:
    require_authenticated(user)
    if not isinstance(current_password, str) or not user.check_password(current_password):
        raise InvalidInput("Current password is incorrect.",
                           code="INVALID_CREDENTIALS")
    validate_new_password(new_password, user)
    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password"])
        audit_services.record(
            actor=user, action="PASSWORD_CHANGED", entity_type="user", entity_id=user.pk
        )


# ---------------------------------------------------------------- admin: customer management
def list_customers(*, actor):
    require_admin(actor)
    return User.objects.filter(role=UserRole.CUSTOMER).select_related("wallet")


def search_customers(*, actor, term):
    require_admin(actor)
    term = (term or "").strip()
    return list_customers(actor=actor).filter(
        Q(name__icontains=term) | Q(
            email__icontains=term) | Q(phone__icontains=term)
    )


def set_customer_status(*, actor, user_id, active, reason="Administrative status change") -> User:
    require_admin(actor)
    with transaction.atomic():
        customer = (
            User.objects.select_for_update()
            .filter(pk=user_id, role=UserRole.CUSTOMER).first()
        )
        if customer is None:
            raise NotFound("Customer not found.", code="CUSTOMER_NOT_FOUND")
        old_status = customer.status
        customer.status = UserStatus.ACTIVE if active else UserStatus.INACTIVE
        customer.save(update_fields=["status"])
        notification_services.enqueue(
            user_id=customer.pk,
            notification_type=NotificationType.ACCOUNT_STATUS_CHANGED,
            title="Account status updated",
            message=f"Your account is now {customer.status}.",
        )
        audit_services.record(
            actor=actor, action="CUSTOMER_STATUS_CHANGED", entity_type="user",
            entity_id=customer.pk, old_value=old_status, new_value=customer.status, reason=reason,
        )
    return customer
