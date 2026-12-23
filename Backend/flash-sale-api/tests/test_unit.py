"""Unit tests: model constraints, serializer validation, flash sale time windows."""
import uuid
import pytest
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.db import IntegrityError
from django.db.utils import InternalError

from apps.inventory.models import Product, FlashSale
from apps.inventory.serializers import FlashSaleCreateSerializer
from apps.orders.models import Order
from tests.conftest import make_product, make_user, make_flash_sale


# ── Product model ─────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_product_created_successfully():
    p = make_product(stock=5)
    assert p.pk is not None
    assert p.stock_quantity == 5


@pytest.mark.django_db
def test_product_sku_unique():
    make_product(sku="UNIQUE-SKU")
    with pytest.raises(IntegrityError):
        make_product(sku="UNIQUE-SKU")


@pytest.mark.django_db
def test_product_stock_non_negative_constraint():
    """DB-level CheckConstraint must reject stock < 0."""
    p = make_product(stock=1)
    p.stock_quantity = -1
    with pytest.raises(Exception):  # InternalError or IntegrityError depending on DB
        p.save()


@pytest.mark.django_db
def test_product_str():
    p = make_product(name="Gadget", sku="GAD-001")
    assert "Gadget" in str(p)
    assert "GAD-001" in str(p)


# ── FlashSale model ───────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_flash_sale_created_successfully(product):
    fs = make_flash_sale(product)
    assert fs.pk is not None
    assert fs.product == product


@pytest.mark.django_db
def test_flash_sale_inactive_outside_window(product):
    now = timezone.now()
    fs = FlashSale.objects.create(
        product=product,
        sale_price="10.00",
        start_time=now + timedelta(hours=1),   # future
        end_time=now + timedelta(hours=2),
        is_active=True,
    )
    active = FlashSale.objects.filter(
        product=product,
        is_active=True,
        start_time__lte=now,
        end_time__gte=now,
    )
    assert not active.exists()


@pytest.mark.django_db
def test_flash_sale_active_within_window(product):
    fs = make_flash_sale(product)
    now = timezone.now()
    active = FlashSale.objects.filter(
        product=product,
        is_active=True,
        start_time__lte=now,
        end_time__gte=now,
    )
    assert active.exists()


# ── FlashSale serializer validation ──────────────────────────────────────────

@pytest.mark.django_db
def test_flash_sale_serializer_rejects_invalid_time_window(product):
    now = timezone.now()
    data = {
        "product": str(product.pk),
        "sale_price": "29.99",
        "start_time": now + timedelta(hours=2),
        "end_time": now + timedelta(hours=1),   # end before start
        "max_quantity_per_user": 1,
        "is_active": True,
    }
    serializer = FlashSaleCreateSerializer(data=data)
    assert not serializer.is_valid()
    assert "non_field_errors" in serializer.errors or "__all__" in serializer.errors or serializer.errors


@pytest.mark.django_db
def test_flash_sale_serializer_valid(product):
    now = timezone.now()
    data = {
        "product": str(product.pk),
        "sale_price": "29.99",
        "start_time": now - timedelta(minutes=5),
        "end_time": now + timedelta(hours=1),
        "max_quantity_per_user": 1,
        "is_active": True,
    }
    serializer = FlashSaleCreateSerializer(data=data)
    assert serializer.is_valid(), serializer.errors


# ── Order model ───────────────────────────────────────────────────────────────

@pytest.mark.django_db
def test_order_idempotency_key_unique(product):
    user = make_user()
    key = str(uuid.uuid4())
    Order.objects.create(
        user=user, product=product, quantity=1,
        unit_price=product.price, total_price=product.price,
        idempotency_key=key,
    )
    with pytest.raises(IntegrityError):
        Order.objects.create(
            user=user, product=product, quantity=1,
            unit_price=product.price, total_price=product.price,
            idempotency_key=key,
        )


@pytest.mark.django_db
def test_order_default_status_is_confirmed(product):
    user = make_user()
    order = Order.objects.create(
        user=user, product=product, quantity=1,
        unit_price=product.price, total_price=product.price,
        idempotency_key=str(uuid.uuid4()),
    )
    assert order.status == Order.Status.CONFIRMED
