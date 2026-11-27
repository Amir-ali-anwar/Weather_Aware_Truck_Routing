from django.apps import AppConfig as DjangoAppConfig


class TripsConfig(DjangoAppConfig):
    name = "trips"
    # Nothing is created here (BIA §12.2): providers are built lazily in wiring.py.
