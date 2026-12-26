from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from apps.users.events import sse_stream, benchmark_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", include("apps.users.health_urls")),
    path("api/v1/auth/", include("apps.users.urls")),
    path("api/v1/products/", include("apps.inventory.urls")),
    path("api/v1/flash-sales/", include("apps.inventory.flash_sale_urls")),
    path("api/v1/orders/", include("apps.orders.urls")),
    path("api/v1/events/stream/", sse_stream, name="sse-stream"),
    path("api/v1/benchmarks/", benchmark_view, name="benchmarks"),
    # Schema & Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
