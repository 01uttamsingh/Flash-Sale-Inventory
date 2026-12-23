from django.contrib import admin
from .models import Product, FlashSale


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "price", "stock_quantity", "is_active")
    search_fields = ("name", "sku")
    list_filter = ("is_active",)


@admin.register(FlashSale)
class FlashSaleAdmin(admin.ModelAdmin):
    list_display = ("product", "sale_price", "start_time", "end_time", "is_active")
    list_filter = ("is_active",)
