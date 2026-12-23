from rest_framework.throttling import UserRateThrottle, AnonRateThrottle


class CheckoutRateThrottle(UserRateThrottle):
    """10 requests/minute per authenticated user on the checkout endpoint."""
    scope = "checkout"


class PublicBurstRateThrottle(AnonRateThrottle):
    """30 requests/minute for anonymous users on public endpoints."""
    scope = "anon"
