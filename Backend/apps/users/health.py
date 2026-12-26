from drf_spectacular.utils import extend_schema
from drf_spectacular.openapi import OpenApiTypes
from django.db import connection
from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@extend_schema(
    summary="Health check",
    description="Verifies DB and Redis connectivity. Returns `503` if either service is unavailable.",
    responses={
        200: OpenApiTypes.OBJECT,
        503: OpenApiTypes.OBJECT,
    },
    tags=["Health"],
)
@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health_check(request):
    result = {"db": "ok", "redis": "ok"}
    http_status = 200

    try:
        connection.ensure_connection()
    except Exception:
        result["db"] = "unavailable"
        http_status = 503

    try:
        cache.set("health_check", "ok", timeout=5)
        assert cache.get("health_check") == "ok"
    except Exception:
        result["redis"] = "unavailable"
        http_status = 503

    return Response(result, status=http_status)
