"""
URL configuration for Fuel Route API project.
"""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from routing.views import home_ui

urlpatterns = [
    path("", home_ui, name="home"),
    path("admin/", admin.site.urls),
    # Core API endpoints
    path("api/", include("routing.urls")),
    # OpenAPI / Interactive Swagger Documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
