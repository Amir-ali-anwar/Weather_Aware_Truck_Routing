from django.urls import path

from trips.api import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    path("trips/plan", views.PlanTripView.as_view(), name="trip-plan"),
    path("trips/heatmap", views.HeatmapView.as_view(), name="trip-heatmap"),
    path("geocode", views.GeocodeView.as_view(), name="geocode"),
]
