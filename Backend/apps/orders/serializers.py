from rest_framework import serializers
from .models import Order


class OrderSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    idempotency_key = serializers.CharField(read_only=True)
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id", "product", "product_name", "product_sku", "flash_sale", "quantity",
            "unit_price", "total_price", "status", "idempotency_key", "created_at",
            "can_cancel",
        )

    def get_can_cancel(self, obj):
        return obj.status in (Order.Status.PENDING, Order.Status.CONFIRMED)


class CheckoutSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)
