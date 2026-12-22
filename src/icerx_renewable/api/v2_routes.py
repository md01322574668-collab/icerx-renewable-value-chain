"""V3 typed API surface; legacy v1 remains unchanged."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from icerx_renewable.agents.auditor import audit
from icerx_renewable.agents.workflow import research
from icerx_renewable.domain.scenarios import ScenarioInputs, simulate
from icerx_renewable.domain.sensitivity import SensitivityInputs, sample_sensitivity
from icerx_renewable.services.observatory import compare, value_chain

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


class ResearchRequest(StrictRequest):
    question: str = Field(min_length=1, max_length=2000)
    mode: Literal["deterministic", "model"] = "deterministic"


def invoke(func: Callable[..., dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    try:
        return func(**kwargs)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        # Do not disclose local paths or upstream credential-bearing URLs.
        raise HTTPException(503, "Verified data or configured service unavailable.") from exc


@router.get("/value-chain")
def observation_route(
    region: Region = "US", from_year: Year = None, to_year: Year = None, source: Source = "reference"
) -> dict[str, Any]:
    return invoke(value_chain, region=region.upper(), from_year=from_year, to_year=to_year, source=source)


@router.get("/compare")
def comparison_route(
    region: Region = "US",
    from_year: int = Query(2020, ge=1900, le=2100),
    to_year: int = Query(2025, ge=1900, le=2100),
    compare_region: str | None = Query(None, min_length=2, max_length=6),
    source: Source = "reference",
) -> dict[str, Any]:
    return invoke(
        compare,
        region=region.upper(),
        from_year=from_year,
        to_year=to_year,
        compare_region=compare_region.upper() if compare_region else None,
        source=source,
    )


@router.get("/planned-capacity")
def planned_capacity_route() -> dict[str, Any]:
    from icerx_renewable.services.observatory import planned_capacity

    return invoke(planned_capacity)


@router.get("/cost-benchmarks")
def costs_route(
    year: int = Query(2025, ge=2025, le=2050),
    scenario: Literal["Conservative", "Moderate", "Advanced"] = "Moderate",
) -> dict[str, Any]:
    from icerx_renewable.services.observatory import cost_benchmarks

    return invoke(cost_benchmarks, year=year, scenario=scenario)


@router.post("/simulate/ai-datacenter")
def scenario_route(inputs: ScenarioRequest) -> dict[str, Any]:
    return invoke(simulate, **inputs.model_dump())


@router.post("/simulate/sensitivity")
def sensitivity_route(inputs: SensitivityInputs) -> dict[str, Any]:
    return invoke(sample_sensitivity, inputs=inputs)


@router.post("/audit")
def audit_route(inputs: AuditRequest) -> dict[str, Any]:
    return invoke(audit, **inputs.model_dump(exclude_none=True))


@router.post("/research")
def research_route(inputs: ResearchRequest) -> dict[str, Any]:
    return invoke(research, question=inputs.question, mode=inputs.mode)


@router.get("/value-chain.csv")
def observation_csv(
    region: Region = "US", from_year: Year = None, to_year: Year = None, source: Source = "reference"
) -> Response:
    doc = observation_route(region, from_year, to_year, source)
    observations = doc["data"]["observations"]
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["region", "scope", "year", "observed_json", "sources_json"])
    for row in observations:
        writer.writerow(
            [
                doc["region"],
                doc["scope"],
                row["year"],
                json.dumps(row, ensure_ascii=False),
                json.dumps(doc["sources"], ensure_ascii=False),
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="verified-renewables.csv"'},
    )


@router.get("/compare.csv")
def comparison_csv_route(
    region: Region = "US",
    from_year: int = Query(2020, ge=1900, le=2100),
    to_year: int = Query(2025, ge=1900, le=2100),
    compare_region: str | None = Query(None, min_length=2, max_length=6),
    source: Source = "reference",
) -> Response:
    doc = comparison_route(region, from_year, to_year, compare_region, source)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["region", "scope", "from_year", "to_year", "comparison_json", "sources_json"])
    writer.writerow(
        [
            doc["region"],
            doc["scope"],
            from_year,
            to_year,
            json.dumps(doc["data"], ensure_ascii=False),
            json.dumps(doc["sources"], ensure_ascii=False),
        ]
    )
    return Response(
        output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="renewables-comparison.csv"'},
    )
