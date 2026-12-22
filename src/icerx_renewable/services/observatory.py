"""Resolves transparent source editions; no implicit paid/keyed requests."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from icerx_renewable.adapters import eia_v2, ember, nrel_atb, pipeline, reference
from icerx_renewable.domain.models import Observation, SourceArtifact, envelope
from icerx_renewable.domain.value_chain import compare_observations, coverage, exact, window


@dataclass(frozen=True)
class Edition:
    region: str
    area: str
    scope: str
    method: str
    rows: tuple[Observation, ...]
    sources: tuple[SourceArtifact, ...]
    warnings: tuple[str, ...] = ()


def _region(region: str) -> str:
    if not isinstance(region, str):
        raise ValueError("Expected region code")
    code = region.upper()
    if code not in ember.CODES:
        raise ValueError("Region is not in the bundled EIA/Ember edition")
    return code


async def _edition(region: str, source: str, *, start: int | None = None, end: int | None = None) -> Edition:
    code = _region(region)
    if source not in ("reference", "auto", "ember", "eia", "live", "offline", "eia-v2"):
        raise ValueError("Unsupported source selection")
    if source == "ember" or (source in ("reference", "auto") and code != "US"):
        ref = ember.reference()
        if code not in ref.regions:
            raise ValueError("Region not in the bundled Ember reference")
        row = ref.regions[code]
        return Edition(
            code,
            row.area,
            "all-sectors",
            "Ember's published yearly regional/country electricity series as normalized and attributed. Ember reported capacity definition differs from EIA net summer capability. World is provider aggregate, not sum of selected country rows.",
            row.observations,
            (ref.source,),
            (
                "Fixed Ember snapshot, not a live refresh. Data and source-wide coverage may vary by geography, year and metric; blanks are null.",
            ),
        )
    if code != "US":
        raise ValueError("Selected EIA source supports only the United States")
    if source == "eia-v2":
        rows, artifact = await eia_v2.EIAV2Provider().async_load(start=start or 2001, end=end or 2025)
        return Edition(
            code,
            "United States",
            eia_v2.SCOPE,
            "EIA API v2/Form EIA-923 annual all-sector national generation; no capacity data in this adapter.",
            rows,
            (artifact,),
            (
                "Explicit BYOK retrieval; observation definitions and vintage differ from bundled MER. Capacity, storage and costs are unavailable.",
            ),
        )
    if source in ("live", "offline"):
        rows, sources, warnings = await reference.async_current(offline=source == "offline")
        return Edition(
            code,
            "United States",
            "utility-scale",
            "U.S. EIA MER pair T07.02A and T07.07A, validated together by the current service. Legacy normalized values retained to six decimal places.",
            rows,
            sources,
            tuple(warnings),
        )
    rows, sources = reference.reference()
    return Edition(
        code,
        "United States",
        "utility-scale",
        "U.S. EIA MER pair T07.02A and T07.07A fixed annual reference, generation in TWh and net summer capability in GW; small-scale solar excluded.",
        rows,
        sources,
        (
            "Fixed EIA reference, not a live refresh. Net summer capability is not new installation, average capacity, nameplate capacity or dispatch.",
        ),
    )


def cost_benchmarks(year: int = 2025, scenario: str = "Moderate") -> dict[str, Any]:
    """Separately modeled ATB technology benchmarks, never observed project costs."""
    ref = nrel_atb.reference()
    if year not in nrel_atb.YEARS or scenario not in ("Advanced", "Moderate", "Conservative"):
        raise ValueError(
            "ATB benchmark years: 2025, 2030, 2040, 2050; scenarios: Advanced, Moderate, Conservative"
        )
    rows = [
        row.model_dump(mode="python") for row in ref.records if row.year == year and row.scenario == scenario
    ]
    if not rows:
        raise ValueError("No selected ATB benchmark")
    return envelope(
        "scenario",
        region="US",
        scope="representative-technology-benchmark",
        methodology_note=ref.transformation,
        sources=[ref.source],
        warnings=[
            "Modeled ATB estimates and projections, not observations, vendor quotations, project-specific estimates or investment advice.",
            "Source units retained: BESS CAPEX per kW, not per kWh. Monetary values in constant 2023 USD. Absent parameters are not zero.",
        ],
        data={"year": year, "scenario": scenario, "records": rows},
    )


def planned_capacity() -> dict[str, Any]:
    """Reported national plans, not actual new capacity, construction or queue data."""
    ref = pipeline.reference()
    totals = [r for r in ref.records if r.period == "2026-2030"]
    return envelope(
        "scenario",
        region="US",
        scope="reported-planned-capacity",
        methodology_note=ref.transformation,
        sources=[ref.source],
        warnings=[
            "Plans as of 2025-12-31 from EIA Form 860, published 2026-10-21. Not realized additions, commitments, interconnection queues, equipment orders or projections of actual supply.",
            "Generator counts represent reported generator records, not necessarily individual physical units. BESS is not separately identified in this table; queue duration and construction status remain unavailable.",
        ],
        data={
            "plans_as_of": ref.plans_as_of,
            "publication_date": ref.publication_date,
            "period": "2026-2030",
            "records": [r.model_dump(mode="python") for r in ref.records],
            "planned_wind_solar_additions_gw": sum(r.planned_additions_net_summer_gw for r in totals),
            "interconnection_queue_duration_years": None,
            "under_construction_capacity_gw": None,
        },
    )


async def async_value_chain(
    region: str = "US", from_year: int | None = None, to_year: int | None = None, source: str = "reference"
) -> dict[str, Any]:
    ed = await _edition(region, source, start=from_year, end=to_year)
    rows = window(ed.rows, from_year, to_year)
    warnings = list(ed.warnings)
    if (from_year is not None and from_year < rows[0].year) or (
        to_year is not None and to_year > rows[-1].year
    ):
        warnings.append(
            "Requested dates extend beyond returned observations; the actual window is stated. Missing years are not interpolated."
        )
    benchmark = cost_benchmarks() if ed.region == "US" else None
    planned = planned_capacity() if ed.region == "US" else None
    return envelope(
        "observed",
        region=ed.region,
        scope=ed.scope,
        methodology_note=ed.method,
        sources=ed.sources,
        warnings=warnings,
        data={
            "area": ed.area,
            "observations": [row.model_dump(mode="python") for row in rows],
            "from_year": rows[0].year,
            "to_year": rows[-1].year,
            "available_regions": sorted(ember.CODES),
            "layers": coverage(rows, benchmark=benchmark, planned=planned),
            "units": {
                "net_summer_capacity_gw": "GW",
                "capacity_gw": "GW",
                "generation_twh": "TWh",
                "generation_share_pct": "%",
                "bess_power_gw": "GW",
                "bess_energy_gwh": "GWh",
                "total_emissions_mtco2e": "MtCO2e",
                "emissions_intensity_gco2e_per_kwh": "gCO2e/kWh",
            },
        },
    )


async def async_compare(
    region: str = "US",
    from_year: int = 2020,
    to_year: int = 2025,
    compare_region: str | None = None,
    source: str = "reference",
) -> dict[str, Any]:
    a = _region(region)
    b = _region(compare_region) if compare_region is not None else a
    cross = a != b
    if (
        isinstance(from_year, bool)
        or isinstance(to_year, bool)
        or not isinstance(from_year, int)
        or not isinstance(to_year, int)
        or not 1900 <= from_year <= to_year <= 2100
        or (not cross and from_year == to_year)
    ):
        raise ValueError("Ordered exact years required; equal years only in cross-region comparison")
    if cross and source not in ("auto", "reference", "ember"):
        raise ValueError("Cross-region comparison requires same-scope Ember reference, not EIA/live/cache")
    selected = "ember" if cross else source
    first = await _edition(a, selected, start=from_year, end=to_year)
    second = await _edition(b, selected, start=from_year, end=to_year) if cross else first
    if first.scope != second.scope or first.sources != second.sources:
        raise ValueError("Comparison requires one physical source edition and matching scope")
    row_a, row_b = exact(first.rows, from_year), exact(second.rows, to_year)
    data = compare_observations(row_a, row_b)
    data.update(
        {
            "from_region": a,
            "to_region": b,
            "from_area": first.area,
            "to_area": second.area,
            "comparison_type": "cross-region" if cross else "time-series",
        }
    )
    warnings = list(first.warnings)
    if cross:
        warnings.append(
            "Both endpoints drawn from the same Ember edition; selected US observations intentionally use Ember rather than the separate EIA MER utility-scale reference. Country/economy coverage caveats remain."
        )
    if cross:
        warnings.append(
            "Cross-region difference is endpoint arithmetic, not national growth or causal attribution. Percentage-point shifts compare matching reported shares."
        )
    return envelope(
        "comparison",
        region=a,
        scope=first.scope,
        methodology_note=first.method,
        warnings=warnings,
        sources=first.sources,
        data=data,
    )


def value_chain(
    region: str = "US", from_year: int | None = None, to_year: int | None = None, source: str = "reference"
) -> dict[str, Any]:
    return asyncio.run(async_value_chain(region, from_year, to_year, source))


def compare(
    region: str = "US",
    from_year: int = 2020,
    to_year: int = 2025,
    compare_region: str | None = None,
    source: str = "reference",
) -> dict[str, Any]:
    return asyncio.run(async_compare(region, from_year, to_year, compare_region, source))
