"""Integration tests: auth flow, product endpoints, checkout flow, cache behaviour."""
import uuid
import pytest
from django.core.cache import cache
from django.urls import reverse

from apps.inventory.views import PRODUCT_LIST_CACHE_KEY, PRODUCT_DETAIL_CACHE_KEY
from apps.orders.models import Order
from tests.conftest import make_product, make_flash_sale


# ── Auth flow ─────────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_register(api_client):
    res = api_client.post("/api/v1/auth/register/", {
        "username": "alice",
        "email": "alice@test.com",
        "password": "securepass1",
    })
    assert res.status_code == 201
    assert res.data["email"] == "alice@test.com"


@pytest.mark.django_db
def test_register_duplicate_email(api_client):
    payload = {"username": "bob", "email": "bob@test.com", "password": "securepass1"}
    api_client.post("/api/v1/auth/register/", payload)
    res = api_client.post("/api/v1/auth/register/", payload)
    assert res.status_code == 400


@pytest.mark.django_db
def test_obtain_token(api_client, user):
    res = api_client.post("/api/v1/auth/token/", {
        "username": user.username,
        "password": "testpass123",
    })
    assert res.status_code == 200
    assert "access" in res.data
    assert "refresh" in res.data


@pytest.mark.django_db
def test_refresh_token(api_client, user):
    tokens = api_client.post("/api/v1/auth/token/", {
        "username": user.username, "password": "testpass123",
    }).data
    res = api_client.post("/api/v1/auth/token/refresh/", {"refresh": tokens["refresh"]})
    assert res.status_code == 200
    assert "access" in res.data


# ── Product endpoints ─────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_list_products_public(api_client, product):
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    res = api_client.get("/api/v1/products/")
    assert res.status_code == 200
    assert any(str(product.pk) == p["id"] for p in res.data)


@pytest.mark.django_db
def test_list_products_cached(api_client, product):
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    api_client.get("/api/v1/products/")
    assert cache.get(PRODUCT_LIST_CACHE_KEY) is not None


@pytest.mark.django_db
def test_product_detail_public(api_client, product):
    cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk))
    res = api_client.get(f"/api/v1/products/{product.pk}/")
    assert res.status_code == 200
    assert res.data["sku"] == product.sku


@pytest.mark.django_db
def test_product_detail_cached(api_client, product):
    cache_key = PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk)
    cache.delete(cache_key)
    api_client.get(f"/api/v1/products/{product.pk}/")
    assert cache.get(cache_key) is not None


@pytest.mark.django_db
def test_product_detail_includes_active_flash_sale(api_client, product, flash_sale):
    cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk))
    res = api_client.get(f"/api/v1/products/{product.pk}/")
    assert res.status_code == 200
    assert res.data["active_flash_sale"] is not None
    assert str(res.data["active_flash_sale"]["id"]) == str(flash_sale.pk)


@pytest.mark.django_db
def test_create_product_admin_only(api_client, auth_client, admin_client):
    payload = {"name": "New Item", "sku": "NEW-001", "price": "19.99", "stock_quantity": 5}
    assert api_client.post("/api/v1/products/", payload).status_code in (401, 403)
    assert auth_client.post("/api/v1/products/", payload).status_code == 403
    res = admin_client.post("/api/v1/products/", payload)
    assert res.status_code == 201


@pytest.mark.django_db
def test_create_product_invalidates_cache(admin_client):
    cache.set(PRODUCT_LIST_CACHE_KEY, [{"cached": True}], timeout=60)
    admin_client.post("/api/v1/products/", {
        "name": "Cache Buster", "sku": "CB-001", "price": "9.99", "stock_quantity": 1,
    })
    assert cache.get(PRODUCT_LIST_CACHE_KEY) is None


# ── Checkout flow ─────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_checkout_requires_auth(api_client, product):
    res = api_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )
    assert res.status_code == 401


@pytest.mark.django_db
def test_checkout_requires_idempotency_key(auth_client, product):
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
    )
    assert res.status_code == 400
    assert "Idempotency-Key" in res.data["detail"]


@pytest.mark.django_db
def test_checkout_success(auth_client, product, idempotency_key):
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 201
    assert res.data["status"] == "CONFIRMED"
    product.refresh_from_db()
    assert product.stock_quantity == 9


@pytest.mark.django_db
def test_checkout_deducts_correct_stock(auth_client, product, idempotency_key):
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 3},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    product.refresh_from_db()
    assert product.stock_quantity == 7


@pytest.mark.django_db
def test_checkout_out_of_stock(auth_client, idempotency_key):
    product = make_product(stock=0)
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 409


@pytest.mark.django_db
def test_checkout_uses_flash_sale_price(auth_client, product, flash_sale, idempotency_key):
    res = auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert res.status_code == 201
    assert str(res.data["unit_price"]) == str(flash_sale.sale_price)


@pytest.mark.django_db
def test_checkout_invalidates_product_cache(auth_client, product, idempotency_key):
    cache.set(PRODUCT_LIST_CACHE_KEY, [{"cached": True}], timeout=60)
    cache.set(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk), {"cached": True}, timeout=60)
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert cache.get(PRODUCT_LIST_CACHE_KEY) is None
    assert cache.get(PRODUCT_DETAIL_CACHE_KEY.format(id=product.pk)) is None


@pytest.mark.django_db
def test_order_list_returns_user_orders(auth_client, product, idempotency_key):
    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    res = auth_client.get("/api/v1/orders/")
    assert res.status_code == 200
    assert len(res.data) == 1


@pytest.mark.django_db
def test_order_list_isolated_per_user(auth_client, api_client, product):
    from tests.conftest import make_user
    other = make_user()
    other_client = type(auth_client)()
    other_client.force_authenticate(user=other)

    auth_client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product.pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )
    res = other_client.get("/api/v1/orders/")
    assert res.status_code == 200
    assert len(res.data) == 0


# ── Health check ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_health_check(api_client):
    res = api_client.get("/api/v1/health/")
    assert res.status_code == 200
    assert res.data["db"] == "ok"
    assert res.data["redis"] == "ok"


# ── /auth/me/ ─────────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_me_requires_auth(api_client):
    res = api_client.get("/api/v1/auth/me/")
    assert res.status_code == 401


@pytest.mark.django_db
def test_me_returns_current_user(auth_client, user):
    res = auth_client.get("/api/v1/auth/me/")
    assert res.status_code == 200
    assert res.data["username"] == user.username
    assert res.data["email"] == user.email
    assert "date_joined" in res.data
    assert "is_staff" in res.data


@pytest.mark.django_db
def test_me_is_staff_flag(admin_client):
    res = admin_client.get("/api/v1/auth/me/")
    assert res.status_code == 200
    assert res.data["is_staff"] is True


# ── /benchmarks/ ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_benchmarks_returns_404_when_no_file(api_client, tmp_path, monkeypatch):
    import apps.users.events as events_module
    monkeypatch.setattr(events_module, "BENCHMARK_PATH", str(tmp_path / "missing.json"))
    res = api_client.get("/api/v1/benchmarks/")
    assert res.status_code == 404
    assert res.data["code"] == "no_benchmark"


@pytest.mark.django_db
def test_benchmarks_returns_json_when_file_exists(api_client, tmp_path, monkeypatch):
    import json
    import apps.users.events as events_module
    benchmark_file = tmp_path / "latest_benchmark.json"
    payload = {"summary": {"rps": 100, "oversell_count": 0}}
    benchmark_file.write_text(json.dumps(payload))
    monkeypatch.setattr(events_module, "BENCHMARK_PATH", str(benchmark_file))
    res = api_client.get("/api/v1/benchmarks/")
    assert res.status_code == 200
    assert res.data["summary"]["oversell_count"] == 0


# ── SSE stream ────────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_sse_stream_returns_event_stream_content_type(api_client):
    """SSE endpoint must respond with text/event-stream and not consume the stream."""
    res = api_client.get("/api/v1/events/stream/")
    assert res.status_code == 200
    assert "text/event-stream" in res["Content-Type"]
