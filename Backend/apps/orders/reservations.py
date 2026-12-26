"""Optional Redis TTL-based soft slot reservations behind ENABLE_SLOT_RESERVATIONS."""
import logging
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

RESERVATION_KEY_PREFIX = "slot_res"


def _reservation_key(product_id, user_id):
    return f"{RESERVATION_KEY_PREFIX}:{product_id}:{user_id}"


def _enabled():
    return getattr(settings, "ENABLE_SLOT_RESERVATIONS", False)


def _ttl():
    return getattr(settings, "SLOT_RESERVATION_TTL_SECONDS", 120)


def reserve_slot(*, product_id, user_id, quantity):
    """Store a soft reservation with TTL when the feature flag is enabled."""
    if not _enabled():
        return False
    try:
        cache.set(_reservation_key(product_id, user_id), int(quantity), timeout=_ttl())
        return True
    except Exception:
        logger.warning("Failed to set soft slot reservation for product=%s user=%s", product_id, user_id)
        return False


def get_reserved_slot(*, product_id, user_id):
    """Return the user's currently held reservation quantity, or 0."""
    if not _enabled():
        return 0
    try:
        return int(cache.get(_reservation_key(product_id, user_id)) or 0)
    except Exception:
        return 0


def release_slot(*, product_id, user_id):
    """Release a user's soft reservation key."""
    if not _enabled():
        return False
    try:
        cache.delete(_reservation_key(product_id, user_id))
        return True
    except Exception:
        logger.warning("Failed to release soft slot reservation for product=%s user=%s", product_id, user_id)
        return False
