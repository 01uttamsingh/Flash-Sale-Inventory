from django.urls import path
from .views import checkout_view, order_list, cancel_order_view

urlpatterns = [
    path("", order_list, name="order-list"),
    path("checkout/", checkout_view, name="checkout"),
    path("<uuid:order_id>/cancel/", cancel_order_view, name="order-cancel"),
]
