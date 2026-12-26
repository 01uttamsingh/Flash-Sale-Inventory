from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .serializers import CheckoutSerializer, OrderSerializer
from .services import (
    CancelError,
    FlashSaleInactiveError,
    OutOfStockError,
    QuantityLimitError,
    cancel_order,
    checkout,
)
from .throttles import CheckoutRateThrottle


def _error(code, message, **extra):
    return {"code": code, "message": message, "detail": message, **extra}


@extend_schema(
    summary="Checkout — purchase an item",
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
            _error("missing_idempotency_key", "Idempotency-Key header is required."),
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
        return Response(_error("out_of_stock", str(e)), status=status.HTTP_409_CONFLICT)
    except QuantityLimitError as e:
        return Response(_error("quota_exceeded", str(e)), status=status.HTTP_400_BAD_REQUEST)
    except FlashSaleInactiveError as e:
        return Response(_error("flash_sale_inactive", str(e)), status=status.HTTP_409_CONFLICT)

    http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return Response(OrderSerializer(order).data, status=http_status)


@extend_schema(
    summary="List my orders",
    responses={200: OrderSerializer(many=True)},
    tags=["Orders"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_list(request):
    orders = request.user.orders.select_related("product", "flash_sale").order_by("-created_at")
    return Response(OrderSerializer(orders, many=True).data)


@extend_schema(
    summary="Cancel an order",
    responses={200: OrderSerializer, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    tags=["Orders"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_order_view(request, order_id):
    try:
        order = cancel_order(order_id=order_id, user=request.user)
    except CancelError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return Response(_error("not_found", msg), status=status.HTTP_404_NOT_FOUND)
        if "authorised" in msg.lower():
            return Response(_error("forbidden", msg), status=status.HTTP_403_FORBIDDEN)
        return Response(_error("cancel_failed", msg), status=status.HTTP_400_BAD_REQUEST)
    return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)
