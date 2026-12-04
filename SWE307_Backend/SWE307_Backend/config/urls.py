from django.urls import path, include

urlpatterns = [
    path("api/", include("core.urls")),
    path("", include("frontend.urls")),
]