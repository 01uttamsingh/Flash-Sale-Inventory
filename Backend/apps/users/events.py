import json
import logging
import os
import time
from django.http import StreamingHttpResponse
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger(__name__)

EVENTS_CHANNEL = "flash_sale_events"

BENCHMARK_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "load_tests", "latest_benchmark.json"
)


def _sse_event(event_type, data):
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def publish_event(event_type, data):
    """Publish a structured event to Redis pub/sub without failing callers."""
    try:
        from django_redis import get_redis_connection
        redis_client = get_redis_connection("default")
        payload = json.dumps({"event": event_type, "data": data})
        redis_client.publish(EVENTS_CHANNEL, payload)
    except Exception:
        logger.debug("SSE pub/sub unavailable; skipping publish for %s", event_type)


def _stream_events(request):
    """Generator: tries Redis pub/sub, falls back to DB snapshot polling."""
    redis_client = None
    pubsub = None

    try:
        from django_redis import get_redis_connection
        redis_client = get_redis_connection("default")
        pubsub = redis_client.pubsub()
        pubsub.subscribe(EVENTS_CHANNEL)
        use_pubsub = True
    except Exception:
        use_pubsub = False

    yield _sse_event("connected", {"status": "ok", "mode": "pubsub" if use_pubsub else "poll"})

    last_stock_snapshot = {}
    deadline = time.time() + 55  # keep-alive < typical 60s proxy timeout

    while time.time() < deadline:
        if use_pubsub:
            try:
                msg = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg["type"] == "message":
                    raw = msg["data"].decode() if isinstance(msg["data"], bytes) else str(msg["data"])
                    try:
                        envelope = json.loads(raw)
                        event_type = envelope.get("event", "message")
                        event_data = envelope.get("data", envelope)
                        yield _sse_event(event_type, event_data)
                    except (json.JSONDecodeError, TypeError):
                        yield _sse_event("message", {"raw": raw})
                else:
                    yield ": keepalive\n\n"
            except Exception:
                use_pubsub = False
        else:
            # Polling fallback: emit stock_updated if active product stock changed
            try:
                from apps.inventory.models import Product
                products = Product.objects.filter(is_active=True).values("id", "stock_quantity")
                snapshot = {str(p["id"]): p["stock_quantity"] for p in products}
                changed = {k: v for k, v in snapshot.items() if last_stock_snapshot.get(k) != v}
                if changed:
                    yield _sse_event("stock_updated", {"products": changed})
                    last_stock_snapshot = snapshot
                else:
                    yield ": keepalive\n\n"
            except Exception:
                yield ": keepalive\n\n"
            time.sleep(2)

    if pubsub:
        try:
            pubsub.unsubscribe()
            pubsub.close()
        except Exception:
            pass


def sse_stream(request):
    response = StreamingHttpResponse(
        _stream_events(request),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def benchmark_view(request):
    path = os.path.normpath(BENCHMARK_PATH)
    if not os.path.exists(path):
        return Response(
            {
                "code": "no_benchmark",
                "message": "No benchmark run found. Run Locust and export results.",
                "detail": "No benchmark run found. Run Locust and export results.",
            },
            status=status.HTTP_404_NOT_FOUND,
        )
    with open(path) as f:
        return Response(json.load(f))
