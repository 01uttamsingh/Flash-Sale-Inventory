from django.utils import timezone
from rest_framework import serializers
from .models import Product, FlashSale


class FlashSaleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlashSale
        fields = ("id", "sale_price", "start_time", "end_time", "max_quantity_per_user", "is_active")


class ProductSerializer(serializers.ModelSerializer):
    active_flash_sale = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id", "name", "sku", "description", "price",
            "stock_quantity", "is_active", "created_at", "updated_at",
            "active_flash_sale",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_active_flash_sale(self, obj):
        now = timezone.now()
        flash_sale = obj.flash_sales.filter(
            is_active=True,
            start_time__lte=now,
            end_time__gte=now,
        ).first()
        return FlashSaleSerializer(flash_sale).data if flash_sale else None


class FlashSaleCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlashSale
        fields = ("id", "product", "sale_price", "start_time", "end_time", "max_quantity_per_user", "is_active")
        read_only_fields = ("id",)

    def validate(self, attrs):
        if attrs["start_time"] >= attrs["end_time"]:
            raise serializers.ValidationError("end_time must be after start_time.")
        return attrs
