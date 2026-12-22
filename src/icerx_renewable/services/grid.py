"""Optional, synthetic single-bus representative-day dispatch using PyPSA.

No actual transmission lines, facilities, dispatch schedules, or geographic data
are loaded. This is an illustrative energy-balance exercise, not a forecast or
an operational grid model.
"""

from __future__ import annotations

import math
from decimal import Decimal
from importlib import import_module
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

SOLAR_PROFILE = (
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
    0.05,
    0.15,
    0.35,
    0.60,
    0.80,
    0.95,
    1.0,
    0.95,
    0.80,
    0.60,
    0.35,
    0.15,
    0.05,
    0.0,
    0.0,
    0.0,
    0.0,
    0.0,
)
WIND_PROFILE = (
    0.55,
    0.60,
    0.65,
    0.70,
    0.65,
    0.60,
    0.50,
    0.45,
    0.40,
    0.35,
    0.30,
    0.30,
    0.30,
    0.35,
    0.40,
    0.45,
    0.50,
    0.55,
    0.60,
    0.65,
    0.70,
    0.65,
    0.60,
    0.55,
)


class SyntheticGridInputs(BaseModel):
    """Bounded, hypothetical fixed capacities; no external profiles accepted."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    load_mw: Decimal = Field(default=Decimal("100"), gt=0, le=10_000)
    solar_capacity_mw: Decimal = Field(default=Decimal("120"), ge=0, le=30_000)
    wind_capacity_mw: Decimal = Field(default=Decimal("80"), ge=0, le=30_000)
    battery_power_mw: Decimal = Field(default=Decimal("30"), ge=0, le=10_000)
    battery_energy_mwh: Decimal = Field(default=Decimal("120"), ge=0, le=240_000)
    roundtrip_efficiency_pct: Decimal = Field(default=Decimal("85"), gt=0, le=100)

    @model_validator(mode="after")
    def storage_consistency(self) -> SyntheticGridInputs:
        if bool(self.battery_power_mw) != bool(self.battery_energy_mwh):
            raise ValueError("Battery power and energy must both be positive, or both zero.")
        if self.battery_power_mw and self.battery_energy_mwh / self.battery_power_mw > 168:
            raise ValueError("Battery duration must not exceed 168 hypothetical hours.")
        return self


def _number(value: float) -> str:
    """Stable display precision; remove numerical negative zero."""
    rounded = round(value, 6)
    return f"{0.0 if rounded == 0 else rounded:.6f}"


def run_synthetic_dispatch(inputs: SyntheticGridInputs | None = None) -> dict[str, Any]:
    """Solve a fixed-capacity 24 × one-hour abstract model using PyPSA + HiGHS.

    The model minimizes abstract backup-energy usage, then penalizes discharge
    slightly to avoid gratuitous cycling. The backup resource is an explicit
    hypothetical balancing supply; its usage is not a reliability prediction.
    A cyclic battery finishes with the same energy with which it started.
    """
    try:
        pd = import_module("pandas")
        pypsa = import_module("pypsa")
    except ImportError as exc:
        raise RuntimeError("Install renewable-value-chain[grid] to use the PyPSA illustration.") from exc

    assumed = inputs or SyntheticGridInputs()
    load = float(assumed.load_mw)
    solar = float(assumed.solar_capacity_mw)
    wind = float(assumed.wind_capacity_mw)
    power = float(assumed.battery_power_mw)
    energy = float(assumed.battery_energy_mwh)
    efficiency = math.sqrt(float(assumed.roundtrip_efficiency_pct) / 100)

    # Fixed 24 synthetic 1-hour periods. Neither real network topology nor real
    # time series is accepted here; this is deliberately a one-bus illustration.
    network = pypsa.Network()
    snapshots = pd.RangeIndex(24, name="hour")
    network.set_snapshots(snapshots)
    for carrier in ("electricity", "synthetic-solar", "synthetic-wind", "abstract-backup", "battery"):
        network.add("Carrier", carrier)
    network.add("Bus", "abstract-single-bus", carrier="electricity")
    network.add("Load", "constant-load", bus="abstract-single-bus", p_set=load)
    network.add(
        "Generator",
        "synthetic-solar",
        bus="abstract-single-bus",
        carrier="synthetic-solar",
        p_nom=solar,
        p_max_pu=pd.Series(SOLAR_PROFILE, index=snapshots),
        marginal_cost=0.0,
    )
    network.add(
        "Generator",
        "synthetic-wind",
        bus="abstract-single-bus",
        carrier="synthetic-wind",
        p_nom=wind,
        p_max_pu=pd.Series(WIND_PROFILE, index=snapshots),
        marginal_cost=0.0,
    )
    network.add(
        "Generator",
        "abstract-backup",
        bus="abstract-single-bus",
        carrier="abstract-backup",
        p_nom=load,
        marginal_cost=1.0,
    )
    if power:
        network.add(
            "StorageUnit",
            "battery",
            bus="abstract-single-bus",
            carrier="battery",
            p_nom=power,
            max_hours=energy / power,
            efficiency_store=efficiency,
            efficiency_dispatch=efficiency,
            cyclic_state_of_charge=True,
            marginal_cost=0.001,
        )

    status, condition = network.optimize(
        solver_name="highs",
        solver_options={"threads": 1, "output_flag": False},
        include_objective_constant=False,
    )
    if status != "ok" or condition != "optimal":
        raise RuntimeError("Synthetic dispatch solver did not reach an optimum.")
    gen = network.generators_t.p
    solar_output = [float(v) for v in gen["synthetic-solar"]]
    wind_output = [float(v) for v in gen["synthetic-wind"]]
    backup = [float(v) for v in gen["abstract-backup"]]
    if power:
        storage = network.storage_units_t
        charged = [float(v) for v in storage.p_store["battery"]]
        discharged = [float(v) for v in storage.p_dispatch["battery"]]
        state = [float(v) for v in storage.state_of_charge["battery"]]
    else:
        charged, discharged, state = [0.0] * 24, [0.0] * 24, [0.0] * 24

    available_solar = [solar * item for item in SOLAR_PROFILE]
    available_wind = [wind * item for item in WIND_PROFILE]
    balance = [
        s + w + b + d - c - load
        for s, w, b, d, c in zip(solar_output, wind_output, backup, discharged, charged, strict=True)
    ]
    error = max(abs(delta) for delta in balance)
    if error > max(1e-5, load * 1e-7):
        raise RuntimeError("Synthetic result violates its one-bus energy balance.")
    potential = math.fsum(available_solar) + math.fsum(available_wind)
    delivered_renewable = math.fsum(solar_output) + math.fsum(wind_output)
    curtailment = max(0.0, potential - delivered_renewable)
    loss = max(0.0, math.fsum(charged) - math.fsum(discharged))
    warnings = [
        "Hypothetical synthetic one-day profiles, not observed data, a market forecast, or operational advice.",
        "Single bus: no network topology, voltage, outages, transmission constraints, or actual grid stability modelling.",
        "Backup is an abstract balancing resource; the objective is illustrative, not a currency cost.",
        "Energy generated is not necessarily clean-load attribution; storage and backup are not source-traced.",
        "These 24 hours cannot be annualized without externally justified sampling and demand profiles.",
    ]
    rows = [
        {
            "hour": i,
            "load_mw": _number(load),
            "solar_dispatch_mw": _number(solar_output[i]),
            "wind_dispatch_mw": _number(wind_output[i]),
            "backup_mw": _number(backup[i]),
            "battery_charge_mw": _number(charged[i]),
            "battery_discharge_mw": _number(discharged[i]),
            "battery_state_mwh": _number(state[i]),
            "available_solar_mw": _number(available_solar[i]),
            "available_wind_mw": _number(available_wind[i]),
        }
        for i in range(24)
    ]
    return {
        "kind": "scenario",
        "region": "SYNTHETIC",
        "scope": "abstract representative day",
        "methodology_note": "PyPSA linear dispatch, 24 one-hour periods, cyclic battery, fixed synthetic profiles.",
        "warnings": warnings,
        "sources": [],
        "data": {
            "assumptions": assumed.model_dump(mode="json"),
            "solver": "HiGHS",
            "status": "optimal",
            "period_hours": 24,
            "demand_mwh": _number(load * 24),
            "renewable_potential_mwh": _number(potential),
            "renewable_generation_mwh": _number(delivered_renewable),
            "renewable_curtailment_mwh": _number(curtailment),
            "backup_generation_mwh": _number(math.fsum(backup)),
            "battery_charge_mwh": _number(math.fsum(charged)),
            "battery_discharge_mwh": _number(math.fsum(discharged)),
            "battery_conversion_loss_mwh": _number(loss),
            "maximum_balance_error_mw": _number(error),
            "hourly": rows,
        },
    }
