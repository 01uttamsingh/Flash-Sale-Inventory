import math
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import exception_handler


class CheckoutRateThrottle(UserRateThrottle):
    """10 requests/minute per authenticated user on the checkout endpoint."""
    scope = "checkout"


class PublicBurstRateThrottle(AnonRateThrottle):
    """30 requests/minute for anonymous users on public endpoints."""
    scope = "anon"


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if isinstance(exc, Throttled):
        wait = max(1, math.ceil(exc.wait)) if exc.wait else 60
        msg = "Too many requests."
        response = Response(
            {
                "code": "rate_limited",
                "message": msg,
                "detail": msg,
                "retry_after": wait,
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        response["Retry-After"] = str(wait)
    return response
