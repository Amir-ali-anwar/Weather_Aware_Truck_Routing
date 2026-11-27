import pytest

from trips.config import ConfigError, Secret, load_app_config


def test_defaults_in_debug():
    cfg = load_app_config({"DJANGO_DEBUG": "true"})
    assert cfg.vehicle.max_cargo_lb == 45000  # A-10, D-015
    assert cfg.heatmap.cell_deg_steps == (0.25, 0.5)  # S-6
    assert cfg.mapbox.http.retry_max == 0


def test_secret_never_printed():
    cfg = load_app_config({"DJANGO_DEBUG": "true", "HERE_API_KEY": "abc-very-secret"})
    assert "abc-very-secret" not in repr(cfg)
    assert "abc-very-secret" not in str(cfg.here.api_key)
    assert cfg.here.api_key.value == "abc-very-secret"


def test_legacy_here_key_alias():
    cfg = load_app_config({"DJANGO_DEBUG": "true", "Api_key": "legacy"})
    assert cfg.here.api_key == Secret("legacy")


def test_production_requires_secrets():
    with pytest.raises(ConfigError, match="HERE_API_KEY"):
        load_app_config({"DJANGO_DEBUG": "false"})


def test_gross_must_exceed_empty():
    with pytest.raises(ConfigError):
        load_app_config({"DJANGO_DEBUG": "true", "EMPTY_TRUCK_WEIGHT_LB": "90000"})


def test_cell_steps_must_ascend():
    with pytest.raises(ConfigError):
        load_app_config({"DJANGO_DEBUG": "true", "HEATMAP_CELL_DEG_STEPS": "0.5,0.25"})
