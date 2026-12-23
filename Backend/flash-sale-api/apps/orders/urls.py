from django.urls import path
from .views import checkout_view, order_list

urlpatterns = [
    path("", order_list, name="order-list"),
    path("checkout/", checkout_view, name="checkout"),
]
