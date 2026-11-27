"""Per-IP scoped throttles (BA-11, BIA-19). Rates come from REST_FRAMEWORK settings."""
from rest_framework.throttling import SimpleRateThrottle


class _ScopeThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PlanThrottle(_ScopeThrottle):
    scope = "plan"


class HeatmapThrottle(_ScopeThrottle):
    scope = "heatmap"


class GeocodeThrottle(_ScopeThrottle):
    scope = "geocode"
