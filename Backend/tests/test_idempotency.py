"""
Idempotency test: same Idempotency-Key sent 5 times concurrently.
Expected: exactly 1 order created, stock deducted only once.
"""
import uuid
import pytest
from concurrent.futures import ThreadPoolExecutor, as_completed
from rest_framework.test import APIClient

from apps.inventory.models import Product
from apps.orders.models import Order
from tests.conftest import make_user, make_product


def _checkout(user, product_pk, key):
    client = APIClient()
    client.force_authenticate(user=user)
    res = client.post(
        "/api/v1/orders/checkout/",
        {"product_id": str(product_pk), "quantity": 1},
        HTTP_IDEMPOTENCY_KEY=key,
    )
    return res.status_code


@pytest.mark.django_db(transaction=True)
def test_idempotency_single_order_created():
    """Same key sent 5 times concurrently — only 1 order, stock deducted once."""
    THREADS = 5
    STOCK = 10

    product = make_product(stock=STOCK)
    user = make_user()
    shared_key = str(uuid.uuid4())   # all threads use the SAME key

    with ThreadPoolExecutor(max_workers=THREADS) as executor:
        futures = [
            executor.submit(_checkout, user, product.pk, shared_key)
            for _ in range(THREADS)
        ]
        results = [f.result() for f in as_completed(futures)]

    product.refresh_from_db()
    order_count = Order.objects.filter(product=product, user=user).count()

    assert order_count == 1, f"Expected 1 order, got {order_count}"
    assert product.stock_quantity == STOCK - 1, (
        f"Expected stock={STOCK - 1}, got {product.stock_quantity}"
    )
    # All responses must be 200 or 201 (no errors)
    assert all(s in (200, 201) for s in results), f"Unexpected statuses: {results}"
    # Exactly one 201, rest are 200 replays
    assert results.count(201) == 1, f"Expected exactly one 201, got: {results}"


@pytest.mark.django_db(transaction=True)
def test_idempotency_different_keys_create_separate_orders():
    """Different keys from the same user each create their own order."""
    THREADS = 3
    product = make_product(stock=10)
    user = make_user()
    keys = [str(uuid.uuid4()) for _ in range(THREADS)]

    with ThreadPoolExecutor(max_workers=THREADS) as executor:
        futures = [
            executor.submit(_checkout, user, product.pk, keys[i])
            for i in range(THREADS)
        ]
        results = [f.result() for f in as_completed(futures)]

    product.refresh_from_db()
    assert Order.objects.filter(product=product, user=user).count() == THREADS
    assert product.stock_quantity == 10 - THREADS
    assert all(s == 201 for s in results)
