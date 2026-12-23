from django.urls import path
from .views import products, product_detail

urlpatterns = [
    path("", products, name="product-list-create"),
    path("<uuid:pk>/", product_detail, name="product-detail"),
]
