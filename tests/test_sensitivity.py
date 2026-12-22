from decimal import Decimal

import pytest

from icerx_renewable.domain.sensitivity import SensitivityInputs, sample_sensitivity


def test_seeded_bands_reproducible_and_missing_costs_preserved():
    inputs = SensitivityInputs(trials=20)
    a = sample_sensitivity(inputs)
    assert a == sample_sensitivity(inputs)
    assert a["kind"] == "scenario"
    assert a["data"]["bands"]["capex_low_usd"] is None
    for metric in ("solar_capacity_gw", "wind_capacity_gw"):
        band = a["data"]["bands"][metric]
        assert Decimal(band["p5"]) <= Decimal(band["p50"]) <= Decimal(band["p95"])


def test_fixed_range_collapses_and_reversed_rejected():
    a = sample_sensitivity(
        SensitivityInputs(
            solar_cf_low_pct=Decimal(24),
            solar_cf_high_pct=Decimal(24),
            wind_cf_low_pct=Decimal(36),
            wind_cf_high_pct=Decimal(36),
            trials=10,
        )
    )
    band = a["data"]["bands"]["solar_capacity_gw"]
    assert band["p5"] == band["p95"]
    with pytest.raises(ValueError):
        SensitivityInputs(solar_cf_low_pct=Decimal(30), solar_cf_high_pct=Decimal(20))
