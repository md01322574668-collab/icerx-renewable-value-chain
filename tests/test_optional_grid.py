"""Test a real optimized but entirely synthetic single-bus exercise."""

from decimal import Decimal

import pytest

from icerx_renewable.services.grid import SyntheticGridInputs, run_synthetic_dispatch


def test_input_validation_without_optional_solver() -> None:
    with pytest.raises(ValueError, match="Battery power"):
        SyntheticGridInputs(battery_power_mw=Decimal(0))
    with pytest.raises(ValueError, match="duration"):
        SyntheticGridInputs(battery_power_mw=Decimal("0.1"), battery_energy_mwh=Decimal("100"))
    with pytest.raises(ValueError):
        SyntheticGridInputs(roundtrip_efficiency_pct=Decimal(0))


def test_real_synthetic_solver_balance_and_loss() -> None:
    pytest.importorskip("pypsa")
    out = run_synthetic_dispatch()
    assert out["kind"] == "scenario"
    assert out["sources"] == []
    assert out["region"] == "SYNTHETIC"
    data = out["data"]
    assert data["status"] == "optimal"
    assert data["solver"] == "HiGHS"
    assert len(data["hourly"]) == 24
    assert Decimal(data["demand_mwh"]) == 2400
    assert Decimal(data["renewable_curtailment_mwh"]) >= 0
    assert Decimal(data["maximum_balance_error_mw"]) <= Decimal("0.00001")
    for hour in data["hourly"]:
        signed = sum(
            Decimal(hour[k])
            for k in ("solar_dispatch_mw", "wind_dispatch_mw", "backup_mw", "battery_discharge_mw")
        )
        signed -= Decimal(hour["load_mw"]) + Decimal(hour["battery_charge_mw"])
        assert abs(signed) <= Decimal("0.00001")
        assert Decimal(0) <= Decimal(hour["battery_state_mwh"]) <= Decimal(120)
    charge = Decimal(data["battery_charge_mwh"])
    discharge = Decimal(data["battery_discharge_mwh"])
    loss = Decimal(data["battery_conversion_loss_mwh"])
    assert discharge <= charge
    assert abs(charge - discharge - loss) < Decimal("0.00001")
    assert abs(discharge - charge * Decimal("0.85")) < Decimal("0.00001")


def test_zero_storage_and_renewables() -> None:
    pytest.importorskip("pypsa")
    inputs = SyntheticGridInputs(
        solar_capacity_mw=Decimal(0),
        wind_capacity_mw=Decimal(0),
        battery_power_mw=Decimal(0),
        battery_energy_mwh=Decimal(0),
    )
    data = run_synthetic_dispatch(inputs)["data"]
    assert Decimal(data["renewable_generation_mwh"]) == 0
    assert Decimal(data["battery_discharge_mwh"]) == 0
    assert Decimal(data["backup_generation_mwh"]) == Decimal(data["demand_mwh"]) == 2400
