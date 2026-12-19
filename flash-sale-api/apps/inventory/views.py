from drf_spectacular.utils import extend_schema
from drf_spectacular.openapi import OpenApiTypes
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response

from .models import Product, FlashSale
from .serializers import ProductSerializer, FlashSaleCreateSerializer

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
    serializer.save()
    cache.delete(PRODUCT_LIST_CACHE_KEY)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Get product detail",
    description="Returns a single active product including its current flash sale if active. Redis cached for 60s.",
    responses={200: ProductSerializer, 404: OpenApiTypes.OBJECT},
    tags=["Products"],
)
@api_view(["GET"])
@permission_classes([AllowAny])
def product_detail(request, pk):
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
    return Response(FlashSaleCreateSerializer(flash_sale).data, status=status.HTTP_201_CREATED)
