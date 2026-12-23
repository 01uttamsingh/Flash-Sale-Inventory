import uuid
import pytest
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APIClient
from apps.users.models import User
from apps.inventory.models import Product, FlashSale


# ── Helpers ──────────────────────────────────────────────────────────────────

def make_user(email=None, password="testpass123", is_staff=False):
    email = email or f"user_{uuid.uuid4().hex[:6]}@test.com"
    username = email.split("@")[0]
    user = User.objects.create_user(username=username, email=email, password=password)
    user.is_staff = is_staff
    user.save()
    return user


def make_product(name="Widget", sku=None, price="99.99", stock=10, is_active=True):
    sku = sku or f"SKU-{uuid.uuid4().hex[:8].upper()}"
    return Product.objects.create(
        name=name, sku=sku, price=price,
        stock_quantity=stock, is_active=is_active,
    )


def make_flash_sale(product, sale_price="49.99", max_qty=1, offset_minutes=(-5, 60)):
    now = timezone.now()
    return FlashSale.objects.create(
        product=product,
        sale_price=sale_price,
        start_time=now + timedelta(minutes=offset_minutes[0]),
        end_time=now + timedelta(minutes=offset_minutes[1]),
        max_quantity_per_user=max_qty,
        is_active=True,
    )


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return make_user()


@pytest.fixture
def admin_user(db):
    return make_user(is_staff=True)


@pytest.fixture
def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def product(db):
    return make_product()


@pytest.fixture
def flash_sale(product):
    return make_flash_sale(product, max_qty=2)


@pytest.fixture
def idempotency_key():
    return str(uuid.uuid4())
