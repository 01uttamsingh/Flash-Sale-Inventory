from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.inventory.models import FlashSale, Product
from apps.inventory.views import PRODUCT_DETAIL_CACHE_KEY, PRODUCT_LIST_CACHE_KEY
from apps.users.events import publish_event
from .models import Order
from .reservations import release_slot


class OutOfStockError(Exception):
    pass


class FlashSaleInactiveError(Exception):
    pass


class QuantityLimitError(Exception):
    pass


class CancelError(Exception):
    pass


def _invalidate_product_cache(product_id):
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product_id))


def checkout(*, user, product_id, quantity, idempotency_key):
    # --- Fast-path idempotency check outside transaction ---
    try:
        existing = Order.objects.get(idempotency_key=idempotency_key, user=user)
        return existing, False
    except Order.DoesNotExist:
        pass

    try:
        with transaction.atomic():
            try:
                product = Product.objects.select_for_update().get(pk=product_id, is_active=True)
            except Product.DoesNotExist:
                raise ValidationError("Product not found or inactive.")

            # Re-check idempotency after acquiring the row lock so concurrent
            # duplicate requests never double-deduct stock.
            existing = Order.objects.filter(idempotency_key=idempotency_key, user=user).first()
            if existing:
                return existing, False

            now = timezone.now()
            flash_sale = FlashSale.objects.filter(
                product=product,
                is_active=True,
                start_time__lte=now,
                end_time__gte=now,
            ).first()

            if flash_sale:
                if quantity > flash_sale.max_quantity_per_user:
                    raise QuantityLimitError(
                        f"Max {flash_sale.max_quantity_per_user} unit(s) allowed per user in this flash sale."
                    )
                user_bought = (
                    Order.objects.filter(
                        user=user,
                        flash_sale=flash_sale,
                        status__in=(Order.Status.CONFIRMED, Order.Status.PENDING),
                    ).aggregate(total=Sum("quantity"))["total"]
                    or 0
                )
                if user_bought + quantity > flash_sale.max_quantity_per_user:
                    raise QuantityLimitError(
                        f"You have reached the purchase limit for this flash sale. "
                        f"Remaining: {max(0, flash_sale.max_quantity_per_user - user_bought)}"
                    )

            if product.stock_quantity < quantity:
                raise OutOfStockError("Insufficient stock.")

            unit_price = flash_sale.sale_price if flash_sale else product.price
            total_price = unit_price * quantity

            product.stock_quantity -= quantity
            product.save(update_fields=["stock_quantity", "updated_at"])

            order = Order.objects.create(
                user=user,
                product=product,
                flash_sale=flash_sale,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                status=Order.Status.CONFIRMED,
                idempotency_key=idempotency_key,
            )

            _invalidate_product_cache(product.id)
            release_slot(product_id=product.id, user_id=user.id)

            new_stock = product.stock_quantity
            pid = str(product.id)
            transaction.on_commit(
                lambda: publish_event("stock_updated", {"product_id": pid, "stock_quantity": new_stock})
            )
    except IntegrityError:
        # Outer transaction rolled back cleanly (including any stock deduction).
        existing = Order.objects.filter(idempotency_key=idempotency_key, user=user).first()
        if existing:
            return existing, False
        raise ValidationError("Idempotency-Key has already been used.")

    return order, True


def cancel_order(*, order_id, user):
    """Atomically cancel an eligible order and restock the product."""
    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=order_id)
        except Order.DoesNotExist:
            raise CancelError("Order not found.")

        if order.user_id != user.id and not user.is_staff:
            raise CancelError("Not authorised to cancel this order.")

        if order.status not in (Order.Status.PENDING, Order.Status.CONFIRMED):
            raise CancelError(f"Cannot cancel an order with status '{order.status}'.")

        product = Product.objects.select_for_update().get(pk=order.product_id)
        product.stock_quantity += order.quantity
        product.save(update_fields=["stock_quantity", "updated_at"])

        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status"])

        _invalidate_product_cache(product.id)

        new_stock = product.stock_quantity
        pid = str(product.id)
        oid = str(order.id)
        transaction.on_commit(
            lambda: (
                publish_event("order_cancelled", {"order_id": oid, "product_id": pid, "stock_quantity": new_stock}),
                publish_event("stock_updated", {"product_id": pid, "stock_quantity": new_stock}),
            )
        )

    return order
