import phonenumbers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from email_validator import EmailNotValidError, validate_email
from phonenumbers import PhoneNumberFormat

from .exceptions import InvalidInput


def normalize_email(email) -> str:
    if not isinstance(email, str):
        raise InvalidInput("Email must be text.", code="INVALID_EMAIL")
    try:
        result = validate_email(email.strip(), check_deliverability=False)
    except EmailNotValidError:
        raise InvalidInput("Enter a valid email address.",
                           code="INVALID_EMAIL")
    return result.normalized.lower()


def normalize_phone(phone) -> str:
    """Return the Egyptian phone number in E.164 format (+201012345678)."""
    if not isinstance(phone, str):
        raise InvalidInput("Phone number must be text.", code="INVALID_PHONE")
    try:
        parsed = phonenumbers.parse(phone.strip(), "EG")
    except phonenumbers.NumberParseException:
        raise InvalidInput(
            "Enter a valid Egyptian phone number.", code="INVALID_PHONE")
    if not phonenumbers.is_valid_number(parsed):
        raise InvalidInput(
            "Enter a valid Egyptian phone number.", code="INVALID_PHONE")
    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)


def validate_new_password(password, user=None) -> None:
    """Uses the rules in settings.AUTH_PASSWORD_VALIDATORS (we set min length = 12)."""
    if not isinstance(password, str):
        raise InvalidInput("Password must be text.", code="INVALID_PASSWORD")
    if len(password) > 128:
        raise InvalidInput(
            "Password cannot exceed 128 characters.", code="INVALID_PASSWORD")
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise InvalidInput(" ".join(exc.messages), code="INVALID_PASSWORD")
