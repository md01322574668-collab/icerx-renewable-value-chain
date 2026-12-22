"""V3 typed API surface; legacy v1 remains unchanged."""

from __future__ import annotations

import asyncio
import csv
import io
from collections.abc import Callable
from decimal import Decimal
from inspect import iscoroutinefunction
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from icerx_renewable.agents.auditor import audit
from icerx_renewable.agents.workflow import research
from icerx_renewable.domain.scenarios import ScenarioInputs, simulate
from icerx_renewable.domain.sensitivity import SensitivityInputs, sample_sensitivity
from icerx_renewable.services.grid import SyntheticGridInputs, run_synthetic_dispatch
from icerx_renewable.services.observatory import async_compare, async_value_chain

router = APIRouter(prefix="/api/v2", tags=["V3 research"])
Region = Annotated[str, Query(min_length=2, max_length=6)]
Year = Annotated[int | None, Query(ge=1900, le=2100)]
Source = Literal["reference", "auto", "live", "offline", "ember", "eia", "eia-v2"]


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


ScenarioRequest = ScenarioInputs


class AuditRequest(StrictRequest):
    claim_text: str | None = Field(default=None, max_length=3000)
    region: str | None = Field(default=None, min_length=2, max_length=6)
    year: int | None = Field(default=None, ge=1900, le=2100)
    metric: str | None = Field(default=None, max_length=100)
    value: Decimal | None = None
    unit: str | None = Field(default=None, max_length=40)
    scope: str | None = Field(default=None, max_length=100)
    comparator: Literal["exact", "at_least", "at_most", "approx"] | None = None
    extraction_mode: Literal["deterministic", "model"] = "deterministic"


class ResearchRequest(StrictRequest):
    question: str = Field(min_length=1, max_length=2000)
    mode: Literal["deterministic", "model"] = "deterministic"


async def invoke(func: Callable[..., Any], **kwargs: Any) -> dict[str, Any]:
    try:
        if iscoroutinefunction(func):
            return cast(dict[str, Any], await func(**kwargs))
        return cast(dict[str, Any], await asyncio.to_thread(func, **kwargs))
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        # Do not disclose local paths or upstream credential-bearing URLs.
        raise HTTPException(503, "Verified data or configured service unavailable.") from exc


@router.get("/value-chain")
async def observation_route(
    region: Region = "US", from_year: Year = None, to_year: Year = None, source: Source = "reference"
) -> dict[str, Any]:
    return await invoke(
        async_value_chain, region=region.upper(), from_year=from_year, to_year=to_year, source=source
    )


@router.get("/compare")
async def comparison_route(
    region: Region = "US",
    from_year: int = Query(2020, ge=1900, le=2100),
    to_year: int = Query(2025, ge=1900, le=2100),
    compare_region: str | None = Query(None, min_length=2, max_length=6),
    source: Source = "reference",
) -> dict[str, Any]:
    return await invoke(
        async_compare,
        region=region.upper(),
        from_year=from_year,
        to_year=to_year,
        compare_region=compare_region.upper() if compare_region else None,
        source=source,
    )


@router.get("/planned-capacity")
async def planned_capacity_route() -> dict[str, Any]:
    from icerx_renewable.services.observatory import planned_capacity

    return await invoke(planned_capacity)


@router.get("/cost-benchmarks")
async def costs_route(
    year: int = Query(2025, ge=2025, le=2050),
    scenario: Literal["Conservative", "Moderate", "Advanced"] = "Moderate",
) -> dict[str, Any]:
    from icerx_renewable.services.observatory import cost_benchmarks

    return await invoke(cost_benchmarks, year=year, scenario=scenario)


@router.post("/simulate/ai-datacenter")
async def scenario_route(inputs: ScenarioRequest) -> dict[str, Any]:
    return await invoke(simulate, **inputs.model_dump())


@router.post("/simulate/sensitivity")
async def sensitivity_route(inputs: SensitivityInputs) -> dict[str, Any]:
    return await invoke(sample_sensitivity, inputs=inputs)


@router.post("/audit")
async def audit_route(inputs: AuditRequest) -> dict[str, Any]:
    return await invoke(audit, **inputs.model_dump(exclude_none=True))


@router.post("/research")
async def research_route(inputs: ResearchRequest) -> dict[str, Any]:
    return await invoke(research, question=inputs.question, mode=inputs.mode)


@router.get("/value-chain.csv")
async def observation_csv(
    region: Region = "US", from_year: Year = None, to_year: Year = None, source: Source = "reference"
) -> Response:
    doc = await observation_route(region, from_year, to_year, source)
    observations = doc["data"]["observations"]
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    fields = [
        "total_generation_twh",
        "wind.generation_twh",
        "solar.generation_twh",
        "wind.generation_share_pct",
        "solar.generation_share_pct",
        "wind_and_solar_generation_share_pct",
        "wind.capacity_gw",
        "solar.capacity_gw",
        "wind.net_summer_capacity_gw",
        "solar.net_summer_capacity_gw",
        "emissions_intensity_gco2e_per_kwh",
    ]
    writer.writerow(
        [
            "region",
            "scope",
            "year",
            "source_provider",
            "source_sha256",
            *(f.replace(".", "_") for f in fields),
        ]
    )
    for row in observations:

        def get(field: str) -> Any:
            value: Any = row
            for part in field.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            return value

        writer.writerow(
            [
                doc["region"],
                doc["scope"],
                row["year"],
                ";".join(str(o.get("provider", "")) for o in doc["sources"]),
                ";".join(str(o.get("sha256") or "") for o in doc["sources"]),
                *(get(f) for f in fields),
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="verified-renewables.csv"'},
    )


@router.get("/compare.csv")
async def comparison_csv_route(
    region: Region = "US",
    from_year: int = Query(2020, ge=1900, le=2100),
    to_year: int = Query(2025, ge=1900, le=2100),
    compare_region: str | None = Query(None, min_length=2, max_length=6),
    source: Source = "reference",
) -> Response:
    doc = await comparison_route(region, from_year, to_year, compare_region, source)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["region", "scope", "from_year", "to_year", "metric", "value", "source_sha256"])

    def flatten(value: Any, key: str = "") -> list[tuple[str, Any]]:
        if isinstance(value, dict):
            return [pair for k, v in value.items() for pair in flatten(v, f"{key}.{k}" if key else k)]
        if isinstance(value, list):
            return [pair for i, v in enumerate(value) for pair in flatten(v, f"{key}.{i}")]
        return [(key, value)]

    for metric, value in flatten(doc["data"]):
        writer.writerow(
            [
                doc["region"],
                doc["scope"],
                from_year,
                to_year,
                metric,
                value,
                ";".join(str(o.get("sha256") or "") for o in doc["sources"]),
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="renewables-comparison.csv"'},
    )


@router.post("/grid/dispatch")
async def grid_route(inputs: SyntheticGridInputs) -> dict[str, Any]:
    return await invoke(run_synthetic_dispatch, inputs=inputs)


@router.post("/sensitivity")
async def sensitivity_v4_route(inputs: SensitivityInputs) -> dict[str, Any]:
    return await invoke(sample_sensitivity, inputs=inputs)


@router.post("/audit/card.svg")
async def audit_card(inputs: AuditRequest) -> Response:
    doc = await audit_route(inputs)
    return Response(
        doc["svg"],
        media_type="image/svg+xml",
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


class AnalyticsRequest(StrictRequest):
    regions: list[str] = Field(default_factory=lambda: ["US"], min_length=1, max_length=4)
    from_year: int = Field(default=2020, ge=1900, le=2100)
    to_year: int = Field(default=2025, ge=1900, le=2100)


@router.post("/analytics/summary")
async def analytics_route(inputs: AnalyticsRequest) -> dict[str, Any]:
    """Aggregate fixed observed reference records with coverage and scope preserved."""
    from icerx_renewable.storage.duckdb_store import summarize_observations

    if inputs.from_year > inputs.to_year or inputs.to_year - inputs.from_year > 10:
        raise HTTPException(422, "Choose a window of at most ten years.")
    if len(set(v.upper() for v in inputs.regions)) != len(inputs.regions):
        raise HTTPException(422, "Duplicate regions are not permitted.")
    documents = await asyncio.gather(
        *[
            invoke(
                async_value_chain,
                region=region,
                from_year=inputs.from_year,
                to_year=inputs.to_year,
                source="ember" if len(inputs.regions) > 1 else "reference",
            )
            for region in inputs.regions
        ]
    )
    return await invoke(
        summarize_observations, envelopes=documents, from_year=inputs.from_year, to_year=inputs.to_year
    )
