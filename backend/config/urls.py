from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("trips.api.urls")),
]
