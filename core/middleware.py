import re

from .observability import correlation_id_var, new_correlation_id

_VALID = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


class CorrelationIdMiddleware:
    """
    Gives every request a correlation id (taken from the X-Correlation-ID header if the
    client sent a sane one, otherwise generated). It is added to every log line, every
    audit row and every response, so one request can be followed across all of them.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Correlation-ID", "")
        if _VALID.match(incoming):
            correlation_id_var.set(incoming)
        else:
            new_correlation_id()
        response = self.get_response(request)
        response["X-Correlation-ID"] = correlation_id_var.get()
        return response
