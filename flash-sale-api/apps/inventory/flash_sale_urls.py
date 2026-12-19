from django.urls import path
from .views import create_flash_sale

urlpatterns = [
    path("", create_flash_sale, name="flash-sale-create"),
]
