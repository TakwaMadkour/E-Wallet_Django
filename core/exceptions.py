class ServiceError(Exception):
    """
    Base class for every EXPECTED business/validation error raised by the service layer.

    The API layer (views) will turn these into HTTP responses:
      status_code -> HTTP status, code -> stable machine-readable string, message -> human text.
    """

    status_code = 400
    default_code = "ERROR"

    def __init__(self, message, code=None, data=None):
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.data = data


class InvalidInput(ServiceError):
    status_code = 400
    default_code = "INVALID_INPUT"


class AuthenticationFailed(ServiceError):
    status_code = 401
    default_code = "INVALID_CREDENTIALS"


class Forbidden(ServiceError):
    status_code = 403
    default_code = "FORBIDDEN"


class NotFound(ServiceError):
    status_code = 404
    default_code = "NOT_FOUND"


class Conflict(ServiceError):
    status_code = 409
    default_code = "CONFLICT"


class BusinessRuleViolation(ServiceError):
    status_code = 422
    default_code = "RULE_VIOLATION"
