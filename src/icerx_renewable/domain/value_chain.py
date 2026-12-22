"""Unit-safe observed comparisons and five-layer coverage representation."""

from __future__ import annotations

from decimal import Decimal, localcontext
from typing import Any

from .models import Observation, Technology


def window(
    rows: tuple[Observation, ...], from_year: int | None, to_year: int | None
) -> tuple[Observation, ...]:
    if any(
        y is not None and (isinstance(y, bool) or not isinstance(y, int) or not 1900 <= y <= 2100)
        for y in (from_year, to_year)
    ):
        raise ValueError("Year bounds must be integers from 1900 through 2100")
    if from_year is not None and to_year is not None and from_year > to_year:
        raise ValueError("from_year cannot follow to_year")
    selected = tuple(
        row
        for row in rows
        if (from_year is None or row.year >= from_year) and (to_year is None or row.year <= to_year)
    )
    if not selected:
        raise ValueError("No verified observations in requested window")
    return selected


def exact(rows: tuple[Observation, ...], year: int) -> Observation:
    match = [row for row in rows if row.year == year]
    if len(match) != 1:
        raise ValueError(f"No exact verified observation for {year}")
    return match[0]


def difference(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return b - a if a is not None and b is not None else None


def growth(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return (b / a - 1) * 100 if a is not None and a > 0 and b is not None else None


def compare_technology(first: Technology, second: Technology) -> dict[str, Decimal | None]:
    return {
        "generation_change_twh": difference(first.generation_twh, second.generation_twh),
        "generation_change_pct": growth(first.generation_twh, second.generation_twh),
        "generation_share_change_pp": difference(first.generation_share_pct, second.generation_share_pct),
        "net_summer_capacity_change_gw": difference(
            first.net_summer_capacity_gw, second.net_summer_capacity_gw
        ),
        "capacity_change_gw": difference(first.capacity_gw, second.capacity_gw),
    }


def compare_observations(first: Observation, second: Observation) -> dict[str, Any]:
    with localcontext() as ctx:
        ctx.prec = 28
        return {
            "from": first.model_dump(mode="python"),
            "to": second.model_dump(mode="python"),
            "from_year": first.year,
            "to_year": second.year,
            "solar": compare_technology(first.solar, second.solar),
            "wind": compare_technology(first.wind, second.wind),
            "wind_and_solar_share_change_pp": difference(
                first.wind_and_solar_generation_share_pct, second.wind_and_solar_generation_share_pct
            ),
            "total_generation_change_twh": difference(
                first.total_generation_twh, second.total_generation_twh
            ),
            "bess_power_change_gw": difference(first.bess_power_gw, second.bess_power_gw),
            "bess_energy_change_gwh": difference(first.bess_energy_gwh, second.bess_energy_gwh),
            "emissions_change_mtco2e": difference(
                first.total_emissions_mtco2e, second.total_emissions_mtco2e
            ),
            "electricity_demand_change_twh": difference(
                first.electricity_demand_twh, second.electricity_demand_twh
            ),
            "units": {
                "generation_change_twh": "TWh",
                "generation_change_pct": "%",
                "generation_share_change_pp": "percentage points",
                "capacity_changes": "GW",
            },
        }


def coverage(
    rows: tuple[Observation, ...],
    *,
    benchmark: dict[str, Any] | None = None,
    planned: dict[str, Any] | None = None,
) -> dict[str, Any]:
    has_cap = any(
        r.solar.capacity_gw is not None
        or r.wind.capacity_gw is not None
        or r.solar.net_summer_capacity_gw is not None
        or r.wind.net_summer_capacity_gw is not None
        for r in rows
    )
    has_bess = any(r.bess_energy_gwh is not None or r.bess_power_gw is not None for r in rows)
    has_generation = any(
        r.solar.generation_twh is not None or r.wind.generation_twh is not None for r in rows
    )
    has_downstream = any(
        r.electricity_demand_twh is not None or r.total_emissions_mtco2e is not None for r in rows
    )
    return {
        "L1": {
            "name": "upstream-cost-and-supply",
            "status": "modeled" if benchmark else "unavailable",
            "benchmark": benchmark,
            "note": "ATB model estimates/projections are separate from historical observations. Not procurement quotes or observed costs."
            if benchmark
            else "No cost benchmark for this region in bundled sources.",
        },
        "L2": {
            "name": "interconnection-and-construction",
            "status": "planned" if planned else "unavailable",
            "pipeline_capacity_gw": planned["data"]["planned_wind_solar_additions_gw"] if planned else None,
            "interconnection_queue_duration_years": None,
            "under_construction_capacity_gw": None,
            "planned": planned,
            "note": "EIA survey-reported planned wind and solar additions (GW) for 2026–2030. Neither actual construction nor queue duration is observed; plans can change."
            if planned
            else "No verified pipeline/queue aggregate for this region. Changes in installed capability cannot be relabeled as construction or queue records.",
        },
        "L3": {
            "name": "capacity-and-storage",
            "status": "partial" if has_cap or has_bess else "unavailable",
            "capacity_fields": [
                "solar.capacity_gw",
                "wind.capacity_gw",
                "solar.net_summer_capacity_gw",
                "wind.net_summer_capacity_gw",
            ],
            "bess_power_gw_available": any(r.bess_power_gw is not None for r in rows),
            "bess_energy_gwh_available": any(r.bess_energy_gwh is not None for r in rows),
            "note": "Power (GW) is distinct from stored energy (GWh). EIA net summer capacity and Ember reported capacity are not interchangeable.",
        },
        "L4": {
            "name": "generation-and-share",
            "status": "observed" if has_generation else "unavailable",
            "fields": [
                "solar.generation_twh",
                "wind.generation_twh",
                "total_generation_twh",
                "wind_and_solar_generation_share_pct",
            ],
            "note": "Measured annual electricity supply. No inferred utilization hours from year-end power, causal attribution or dispatch.",
        },
        "L5": {
            "name": "end-use-and-emissions",
            "status": "partial" if has_downstream else "unavailable",
            "fields": [
                "electricity_demand_twh",
                "total_emissions_mtco2e",
                "emissions_intensity_gco2e_per_kwh",
            ],
            "scenario": "Separate deterministic AI-datacenter annual energy/BESS scenario; not observed history.",
            "note": "Where supplied, Ember emissions/demand are published regional aggregates. No data-center-specific observations or measured avoided emissions are bundled.",
        },
    }
