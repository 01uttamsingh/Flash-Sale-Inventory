"""
Locust load test — Flash Sale Inventory API
============================================
Simulates 200 concurrent users hitting:
  - GET  /api/v1/products/              (read-heavy, Redis cached)
  - GET  /api/v1/products/<id>/         (product detail)
  - POST /api/v1/orders/checkout/       (write-heavy, concurrency-critical)

Run locally via Docker:
    docker compose --profile load-test up locust
    # then open http://localhost:8089

Run headless (CI):
    locust -f load_tests/locustfile.py \
           --host=http://localhost:8000 \
           --users=200 --spawn-rate=20 \
           --run-time=60s --headless \
           --csv=load_tests/results/report
"""
import uuid
import random
from locust import HttpUser, task, between, events


# ── Shared state populated during setup ──────────────────────────────────────

_product_ids: list[str] = []


@events.test_start.add_listener
def seed_data(environment, **kwargs):
    """
    Register one admin + one regular user, create 3 products and 1 flash sale
    so the load test has real data to work with.
    Called once before any users spawn.
    """
    client = environment.runner.environment.parsed_options
    base = getattr(environment, "host", "http://web:8000")

    import requests

    session = requests.Session()

    # Register admin (we'll use Django admin credentials set via env instead)
    # Register a regular test user
    session.post(f"{base}/api/v1/auth/register/", json={
        "username": "loadtest_user",
        "email": "loadtest@example.com",
        "password": "LoadTest123!",
    })

    # Obtain admin token — assumes superuser created via manage.py createsuperuser
    # or seeded separately. Fall back gracefully if not available.
    admin_token_res = session.post(f"{base}/api/v1/auth/token/", json={
        "email": "admin@example.com",
        "password": "AdminPass123!",
    })
    if admin_token_res.status_code != 200:
        return

    admin_token = admin_token_res.json().get("access", "")
    headers = {"Authorization": f"Bearer {admin_token}"}

    for i in range(3):
        res = session.post(f"{base}/api/v1/products/", json={
            "name": f"Load Test Product {i}",
            "sku": f"LT-{uuid.uuid4().hex[:6].upper()}",
            "price": f"{random.uniform(10, 200):.2f}",
            "stock_quantity": 10000,
        }, headers=headers)
        if res.status_code == 201:
            _product_ids.append(res.json()["id"])

    if _product_ids:
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        session.post(f"{base}/api/v1/flash-sales/", json={
            "product": _product_ids[0],
            "sale_price": "9.99",
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(hours=2)).isoformat(),
            "max_quantity_per_user": 9999,
            "is_active": True,
        }, headers=headers)


# ── User behaviours ───────────────────────────────────────────────────────────

class BrowseUser(HttpUser):
    """
    Read-only user — simulates shoppers browsing the product catalogue.
    Weight 3: 3× more browse traffic than checkout traffic.
    """
    weight = 3
    wait_time = between(0.5, 2)

    @task(3)
    def list_products(self):
        self.client.get("/api/v1/products/", name="/api/v1/products/")

    @task(2)
    def product_detail(self):
        if not _product_ids:
            return
        pid = random.choice(_product_ids)
        self.client.get(f"/api/v1/products/{pid}/", name="/api/v1/products/<id>/")

    @task(1)
    def health_check(self):
        self.client.get("/api/v1/health/", name="/api/v1/health/")


class CheckoutUser(HttpUser):
    """
    Authenticated user — registers, obtains JWT, then hammers the checkout endpoint.
    Weight 1: minority of traffic but most critical path.
    """
    weight = 1
    wait_time = between(1, 3)

    def on_start(self):
        """Register + login once per simulated user."""
        self._token = None
        email = f"user_{uuid.uuid4().hex[:8]}@loadtest.com"
        username = email.split("@")[0]

        self.client.post("/api/v1/auth/register/", json={
            "username": username,
            "email": email,
            "password": "LoadTest123!",
        }, name="/api/v1/auth/register/")

        res = self.client.post("/api/v1/auth/token/", json={
            "email": email,
            "password": "LoadTest123!",
        }, name="/api/v1/auth/token/")

        if res.status_code == 200:
            self._token = res.json().get("access")

    @task(4)
    def checkout(self):
        if not self._token or not _product_ids:
            return
        pid = random.choice(_product_ids)
        self.client.post(
            "/api/v1/orders/checkout/",
            json={"product_id": pid, "quantity": 1},
            headers={
                "Authorization": f"Bearer {self._token}",
                "Idempotency-Key": str(uuid.uuid4()),
            },
            name="/api/v1/orders/checkout/",
        )

    @task(1)
    def list_orders(self):
        if not self._token:
            return
        self.client.get(
            "/api/v1/orders/",
            headers={"Authorization": f"Bearer {self._token}"},
            name="/api/v1/orders/",
        )
