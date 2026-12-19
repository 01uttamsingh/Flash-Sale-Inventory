from drf_spectacular.utils import extend_schema, OpenApiParameter
from drf_spectacular.openapi import OpenApiTypes
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .serializers import CheckoutSerializer, OrderSerializer
from .services import checkout, OutOfStockError, FlashSaleInactiveError, QuantityLimitError
from .throttles import CheckoutRateThrottle


@extend_schema(
    summary="Checkout — purchase an item",
    description=(
        "Atomically deducts stock and creates an order. "
        "Requires an `Idempotency-Key` UUID header to prevent duplicate charges on retries. "
        "Returns `201` on new order, `200` on idempotent replay."
    ),
    request=CheckoutSerializer,
    responses={
        201: OrderSerializer,
        200: OrderSerializer,
        400: OpenApiTypes.OBJECT,
        409: OpenApiTypes.OBJECT,
        429: OpenApiTypes.OBJECT,
    },
    parameters=[
        OpenApiParameter(
            name="Idempotency-Key",
            location=OpenApiParameter.HEADER,
            required=True,
            type=OpenApiTypes.UUID,
            description="Unique UUID per checkout attempt to ensure idempotency.",
        )
    ],
    tags=["Orders"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([CheckoutRateThrottle])
def checkout_view(request):
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        return Response(
            {"detail": "Idempotency-Key header is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = CheckoutSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        order, created = checkout(
            user=request.user,
            product_id=serializer.validated_data["product_id"],
            quantity=serializer.validated_data["quantity"],
            idempotency_key=idempotency_key,
        )
    except OutOfStockError as e:
        return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
    except QuantityLimitError as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except FlashSaleInactiveError as e:
        return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)

    http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return Response(OrderSerializer(order).data, status=http_status)


@extend_schema(
    summary="List my orders",
    description="Returns all orders placed by the authenticated user, newest first.",
    responses={200: OrderSerializer(many=True)},
    tags=["Orders"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_list(request):
    orders = request.user.orders.select_related("product", "flash_sale").order_by("-created_at")
    return Response(OrderSerializer(orders, many=True).data)
