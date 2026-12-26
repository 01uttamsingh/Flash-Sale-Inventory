from django.core.cache import cache
from django.db import transaction
from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response

from apps.users.events import publish_event
from .models import FlashSale, Product
from .serializers import FlashSaleCreateSerializer, ProductSerializer

PRODUCT_LIST_CACHE_KEY = "product_list"
PRODUCT_DETAIL_CACHE_KEY = "product_{id}"
CACHE_TTL = 60


@extend_schema(
    summary="List or create products",
    description="GET returns all active products (Redis cached, 60s TTL). POST is admin-only and creates a new product.",
    responses={200: ProductSerializer(many=True), 201: ProductSerializer},
    tags=["Products"],
)
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([])
def products(request):
    if request.method == "GET":
        return _list_products(request)
    if not request.user or not request.user.is_staff:
        return Response({"detail": "Admin only."}, status=status.HTTP_403_FORBIDDEN)
    return _create_product(request)


def _list_products(request):
    cached = cache.get(PRODUCT_LIST_CACHE_KEY)
    if cached:
        return Response(cached)
    queryset = Product.objects.filter(is_active=True).prefetch_related("flash_sales")
    data = ProductSerializer(queryset, many=True).data
    cache.set(PRODUCT_LIST_CACHE_KEY, data, timeout=CACHE_TTL)
    return Response(data)


def _create_product(request):
    serializer = ProductSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    product = serializer.save()
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    publish_event("stock_updated", {"product_id": str(product.id), "stock_quantity": product.stock_quantity})
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Get or update product detail",
    description=(
        "GET returns a single active product including its current flash sale if active (Redis cached, 60s TTL). "
        "PATCH is admin-only and supports `stock_quantity_delta` for atomic restocking."
    ),
    responses={200: ProductSerializer, 404: OpenApiTypes.OBJECT},
    tags=["Products"],
)
@api_view(["GET", "PATCH"])
@permission_classes([AllowAny])
@throttle_classes([])
def product_detail(request, pk):
    if request.method == "PATCH":
        if not request.user or not request.user.is_staff:
            return Response({"detail": "Admin only."}, status=status.HTTP_403_FORBIDDEN)
        return _update_product(request, pk)

    cache_key = PRODUCT_DETAIL_CACHE_KEY.format(id=pk)
    cached = cache.get(cache_key)
    if cached:
        return Response(cached)
    try:
        product = Product.objects.prefetch_related("flash_sales").get(pk=pk, is_active=True)
    except Product.DoesNotExist:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    data = ProductSerializer(product).data
    cache.set(cache_key, data, timeout=CACHE_TTL)
    return Response(data)


def _update_product(request, pk):
    delta = request.data.get("stock_quantity_delta")
    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(pk=pk, is_active=True)
        except Product.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        if delta is not None:
            try:
                delta_int = int(delta)
            except (TypeError, ValueError):
                return Response(
                    {"code": "invalid_delta", "message": "stock_quantity_delta must be an integer.", "detail": "stock_quantity_delta must be an integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            new_qty = product.stock_quantity + delta_int
            if new_qty < 0:
                return Response(
                    {"code": "invalid_stock", "message": "Stock quantity cannot be negative.", "detail": "Stock quantity cannot be negative."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            product.stock_quantity = new_qty
            product.save(update_fields=["stock_quantity", "updated_at"])
        else:
            serializer = ProductSerializer(product, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            product = serializer.save()

        cache.delete(PRODUCT_LIST_CACHE_KEY)
        cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=product.id))
        pid = str(product.id)
        new_stock = product.stock_quantity
        transaction.on_commit(
            lambda: publish_event("stock_updated", {"product_id": pid, "stock_quantity": new_stock})
        )

    return Response(ProductSerializer(product).data, status=status.HTTP_200_OK)


@extend_schema(
    summary="Schedule a flash sale",
    description="Admin-only. Creates a flash sale for a product with a discounted price and time window.",
    request=FlashSaleCreateSerializer,
    responses={201: FlashSaleCreateSerializer, 400: OpenApiTypes.OBJECT},
    tags=["Flash Sales"],
)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def create_flash_sale(request):
    serializer = FlashSaleCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    flash_sale = serializer.save()
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    cache.delete(PRODUCT_DETAIL_CACHE_KEY.format(id=flash_sale.product_id))
    publish_event("flash_sale_changed", {"product_id": str(flash_sale.product_id), "flash_sale_id": str(flash_sale.id)})
    return Response(FlashSaleCreateSerializer(flash_sale).data, status=status.HTTP_201_CREATED)
