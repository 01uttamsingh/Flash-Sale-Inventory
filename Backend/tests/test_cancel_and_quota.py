"""
Tests for: order cancellation + restock, per-user quota under concurrency,
429 Retry-After header, and idempotent race conditions.
"""
import uuid
import pytest
from concurrent.futures import ThreadPoolExecutor, as_completed
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.inventory.models import Product
from apps.inventory.views import PRODUCT_LIST_CACHE_KEY, PRODUCT_DETAIL_CACHE_KEY
from apps.orders.models import Order
from tests.conftest import make_user, make_product, make_flash_sale


# ── Order Cancellation ────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_cancel_order_restores_stock(auth_client, user, product, idempotency_key):
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 2},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 201
    order_id = res.data["id"]
    product.refresh_from_db()
    assert product.stock_quantity == 8

    cancel_res = auth_client.post(f"/api/v1/orders/{order_id}/cancel/")
    assert cancel_res.status_code == 200
    assert cancel_res.data["status"] == "CANCELLED"

    product.refresh_from_db()
    assert product.stock_quantity == 10


@pytest.mark.django_db
def test_cancel_order_invalidates_cache(auth_client, product, idempotency_key):
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    order_id = Order.objects.filter(product=product).first().id
    cache.set(PRODUCT_LIST_CACHE_KEY, [{"cached": True}], timeout=60)
    cache.set(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk), {"cached": True}, timeout=60)

    auth_client.post(f"/api/v1/orders/{order_id}/cancel/")

    assert cache.get(PRODUCT_LIST_CACHE_KEY) is None
    assert cache.get(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk)) is None


@pytest.mark.django_db
def test_cancel_order_forbidden_for_other_user(product, idempotency_key):
    owner = make_user()
    other = make_user()
    owner_client = APIClient()
    owner_client.force_authenticate(user=owner)
    other_client = APIClient()
    other_client.force_authenticate(user=other)

    res = owner_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    order_id = res.data["id"]

    cancel_res = other_client.post(f"/api/v1/orders/{order_id}/cancel/")
    assert cancel_res.status_code == 403


@pytest.mark.django_db
def test_cancel_already_cancelled_order(auth_client, product, idempotency_key):
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    order_id = Order.objects.filter(product=product).first().id
    auth_client.post(f"/api/v1/orders/{order_id}/cancel/")
    res = auth_client.post(f"/api/v1/orders/{order_id}/cancel/")
    assert res.status_code == 400
    assert res.data["code"] == "cancel_failed"


@pytest.mark.django_db
def test_admin_can_cancel_any_order(admin_client, product, idempotency_key):
    user = make_user()
    user_client = APIClient()
    user_client.force_authenticate(user=user)
    res = user_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    order_id = res.data["id"]
    cancel_res = admin_client.post(f"/api/v1/orders/{order_id}/cancel/")
    assert cancel_res.status_code == 200


# ── Per-User Quota Under Concurrency ─────────────────────────────────────────

def _checkout_as(user, product_pk, qty=1):
    client = APIClient()
    client.force_authenticate(user=user)
    res = client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product_pk), "quantity": qty},
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )
    return res.status_code, res.data


@pytest.mark.django_db(transaction=True)
def test_quota_enforced_under_concurrency():
    """5 threads for same user, flash sale max=2, stock=10 — only 2 qty total succeed."""
    product = make_product(stock=10)
    flash_sale = make_flash_sale(product, max_qty=2)
    user = make_user()
    THREADS = 5

    with ThreadPoolExecutor(max_workers=THREADS) as ex:
        futures = [ex.submit(_checkout_as, user, product.pk, 1) for _ in range(THREADS)]
        results = [f.result() for f in as_completed(futures)]

    statuses = [r[0] for r in results]
    successes = statuses.count(201)
    product.refresh_from_db()

    assert successes <= 2, f"Quota exceeded: {successes} orders created"
    assert product.stock_quantity >= 8, f"Stock over-deducted: {product.stock_quantity}"


# ── 429 + Retry-After ─────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_429_includes_retry_after_and_structured_payload():
    from rest_framework.exceptions import Throttled
    from apps.orders.throttles import custom_exception_handler

    exc = Throttled(wait=42.2)
    response = custom_exception_handler(exc, {})
    assert response.status_code == 429
    assert response["Retry-After"] == "43"
    assert response.data["code"] == "rate_limited"
    assert response.data["retry_after"] == 43
    assert "message" in response.data
    assert "detail" in response.data


@pytest.mark.django_db
def test_checkout_structured_error_out_of_stock(auth_client, idempotency_key):
    product = make_product(stock=0)
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 409
    assert res.data["code"] == "out_of_stock"
    assert "message" in res.data
    assert "detail" in res.data


@pytest.mark.django_db
def test_checkout_structured_error_quota(auth_client, product, idempotency_key):
    flash_sale = make_flash_sale(product, max_qty=1)
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 5},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 400
    assert res.data["code"] == "quota_exceeded"
    assert "detail" in res.data


# ── Admin Restock & Upcoming Flash Sale ───────────────────────────────────────

@pytest.mark.django_db
def test_admin_restock_product_delta_and_cache_invalidation(admin_client, auth_client, product):
    # Non-admin denied
    res_forbidden = auth_client.patch(f"/api/v1/products/{product.pk}/", {"stock_quantity_delta": 10})
    assert res_forbidden.status_code == 403

    cache.set(PRODUCT_LIST_CACHE_KEY, [{"cached": True}], timeout=60)
    cache.set(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk), {"cached": True}, timeout=60)

    res = admin_client.patch(f"/api/v1/products/{product.pk}/", {"stock_quantity_delta": 10})
    assert res.status_code == 200
    assert res.data["stock_quantity"] == 20
    assert cache.get(PRODUCT_LIST_CACHE_KEY) is None
    assert cache.get(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk)) is None


@pytest.mark.django_db
def test_product_includes_upcoming_flash_sale(api_client, product):
    cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk))
    make_flash_sale(product, sale_price="39.99", max_qty=2, offset_minutes=(30, 90))
    res = api_client.get(f"/api/v1/products/{product.pk}/")
    assert res.status_code == 200
    assert res.data["active_flash_sale"] is None
    assert res.data["upcoming_flash_sale"] is not None
    assert len(res.data["flash_sales"]) == 1


@pytest.mark.django_db
def test_soft_slot_reservation_feature_flag(settings, product, user):
    from apps.orders.reservations import reserve_slot, get_reserved_slot, release_slot

    settings.ENABLE_SLOT_RESERVATIONS = False
    assert reserve_slot(product_id=product.pk, user_id=user.pk, quantity=2) is False
    assert get_reserved_slot(product_id=product.pk, user_id=user.pk) == 0

    settings.ENABLE_SLOT_RESERVATIONS = True
    settings.SLOT_RESERVATION_TTL_SECONDS = 60
    assert reserve_slot(product_id=product.pk, user_id=user.pk, quantity=2) is True
    assert get_reserved_slot(product_id=product.pk, user_id=user.pk) == 2
    assert release_slot(product_id=product.pk, user_id=user.pk) is True
    assert get_reserved_slot(product_id=product.pk, user_id=user.pk) == 0


# ── can_cancel field ──────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_order_serializer_can_cancel_field(auth_client, product, idempotency_key):
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    res = auth_client.get("/api/v1/orders/")
    assert res.status_code == 200
    assert res.data[0]["can_cancel"] is True
