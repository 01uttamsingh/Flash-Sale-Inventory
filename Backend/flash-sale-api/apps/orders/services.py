from django.core.cache import cache
from django.db import transaction, IntegrityError
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework import status as http_status

from apps.inventory.models import Product, FlashSale
from apps.inventory.views import PRODUCT_LIST_CACHE_KEY, PRODUCT_DETAIL_CACHE_KEY
from .models import Order


class OutOfStockError(Exception):
    pass


class FlashSaleInactiveError(Exception):
    pass


class QuantityLimitError(Exception):
    pass


def checkout(*, user, product_id, quantity, idempotency_key):
    # --- Idempotency check (outside transaction for speed) ---
    try:
        existing = Order.objects.get(idempotency_key=idempotency_key, user=user)
        return existing, False  # (order, created)
    except Order.DoesNotExist:
        pass

    with transaction.atomic():
        # Lock the product row to prevent concurrent stock deduction
        try:
            product = Product.objects.select_for_update().get(pk=product_id, is_active=True)
        except Product.DoesNotExist:
            raise ValidationError("Product not found or inactive.")

        # Resolve active flash sale if any
        now = timezone.now()
        flash_sale = FlashSale.objects.filter(
            product=product,
            is_active=True,
            start_time__lte=now,
            end_time__gte=now,
        ).first()

        # Enforce max_quantity_per_user for flash sales
        if flash_sale:
            if quantity > flash_sale.max_quantity_per_user:
                raise QuantityLimitError(
                    f"Max {flash_sale.max_quantity_per_user} unit(s) allowed per user in this flash sale."
                )
            user_bought = Order.objects.filter(
                user=user, flash_sale=flash_sale, status=Order.Status.CONFIRMED
            ).count()
            if user_bought + quantity > flash_sale.max_quantity_per_user:
                raise QuantityLimitError("You have reached the purchase limit for this flash sale.")

        # Stock check
        if product.stock_quantity < quantity:
            raise OutOfStockError("Insufficient stock.")

        unit_price = flash_sale.sale_price if flash_sale else product.price
        total_price = unit_price * quantity

        # Deduct stock
        product.stock_quantity -= quantity
        product.save(update_fields=["stock_quantity", "updated_at"])

        # Invalidate caches
        cache.delete(PRODUCT_LIST_CACHE_KEY)
        cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product.id))

        try:
            order = Order.objects.create(
                user=user,
                product=product,
                flash_sale=flash_sale,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                idempotency_key=idempotency_key,
            )
        except IntegrityError:
            # Race condition: another request with same idempotency_key committed first
            order = Order.objects.get(idempotency_key=idempotency_key, user=user)
            return order, False

    return order, True
