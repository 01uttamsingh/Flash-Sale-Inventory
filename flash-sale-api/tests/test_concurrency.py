"""
Concurrency test: 20 threads attempt to buy a product with stock_quantity=5.
Expected: exactly 5 succeed (201), 15 fail (409), final stock == 0.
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
def test_concurrent_checkout_no_oversell():
    """20 threads, 5 stock — exactly 5 succeed, 15 fail, stock ends at 0."""
    THREADS = 20
    STOCK = 5

    product = make_product(stock=STOCK)
    users = [make_user() for _ in range(THREADS)]
    keys = [str(uuid.uuid4()) for _ in range(THREADS)]

    with ThreadPoolExecutor(max_workers=THREADS) as executor:
        futures = [
            executor.submit(_checkout, users[i], product.pk, keys[i])
            for i in range(THREADS)
        ]
        results = [f.result() for f in as_completed(futures)]

    successes = results.count(201)
    failures = results.count(409)

    product.refresh_from_db()

    assert successes == STOCK, f"Expected {STOCK} successes, got {successes}"
    assert failures == THREADS - STOCK, f"Expected {THREADS - STOCK} failures, got {failures}"
    assert product.stock_quantity == 0, f"Expected stock=0, got {product.stock_quantity}"
    assert Order.objects.filter(product=product).count() == STOCK
