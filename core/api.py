from decimal import Decimal

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema_field
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from accounts.models import UserRole

from .exceptions import ServiceError
from .observability import get_correlation_id


# ---------------------------------------------------------------- errors
def _error_body(code, message, data=None):
    return {"error": {"code": code, "message": message, "data": data,
                      "correlation_id": get_correlation_id()}}


def exception_handler(exc, context):
    """
    One JSON error format for the whole API:
        {"error": {"code": "INSUFFICIENT_FUNDS", "message": "...", "data": {...}, "correlation_id": "..."}}
    ServiceError (our business errors) keeps its own HTTP status and code.
    """
    if isinstance(exc, ServiceError):
        return Response(_error_body(exc.code, exc.message, exc.data), status=exc.status_code)

    response = drf_exception_handler(exc, context)
    if response is None:      # a real bug: let Django log it and answer 500
        return None

    if isinstance(exc, ValidationError):
        body = _error_body("VALIDATION_ERROR",
                           "The request data is invalid.", response.data)
    else:
        detail = response.data.get("detail", "Request failed.") if isinstance(
            response.data, dict) else "Request failed."
        code = {"permission_denied": "FORBIDDEN"}.get(
            exc.default_code, str(exc.default_code).upper())
        body = _error_body(code, str(detail))
    response.data = body
    return response


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField(
        help_text="Stable machine-readable code, e.g. INSUFFICIENT_FUNDS")
    message = serializers.CharField(help_text="Human-readable explanation")
    data = serializers.JSONField(
        allow_null=True, help_text="Extra details (field errors, balances...)")
    correlation_id = serializers.CharField(
        allow_null=True, help_text="Quote this when reporting a problem")


class ErrorResponseSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


def errors(*status_codes):
    """Documents error responses in Swagger: responses={200: X, **errors(400, 403)}"""
    return {code: ErrorResponseSerializer for code in status_codes}


# ---------------------------------------------------------------- permissions
class IsAdminRole(BasePermission):
    message = "Administrator access required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == UserRole.ADMIN)


class IsCustomerRole(BasePermission):
    message = "Customer access required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == UserRole.CUSTOMER)


# ---------------------------------------------------------------- pagination
class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


# ---------------------------------------------------------------- idempotency header
IDEMPOTENCY_KEY_PARAM = OpenApiParameter(
    name="Idempotency-Key", type=OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True,
    description=(
        "A unique value (e.g. a UUID) that the client creates ONCE per operation and re-sends "
        "unchanged when retrying. Same key + same request = the original result is returned "
        "and nothing is posted twice. Same key + a different request = 409."
    ),
)


def get_idempotency_key(request) -> str:
    return request.headers.get("Idempotency-Key", "")


# ---------------------------------------------------------------- money in responses
@extend_schema_field(OpenApiTypes.STR)
class MoneyField(serializers.Field):
    """Read-only. Shows an amount stored in piastres as EGP with 2 decimals (15050 -> "150.50")."""

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, value):
        return f"{Decimal(int(value)) / 100:.2f}"
