"""Source-bound quantitative evidence and post-comparison validation."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .auditor import METRICS


class CitedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(pattern=r"^E[1-9][0-9]{0,2}$")
    value: str = Field(min_length=1, max_length=64)
    unit: str = Field(min_length=1, max_length=20)


class CitedBrief(BaseModel):
    """A selection of numerical claims only; unconstrained prose is deliberately absent."""

    model_config = ConfigDict(extra="forbid")
    claims: list[CitedClaim] = Field(min_length=1, max_length=24)


def observation_evidence(envelope: dict[str, Any], years: list[int]) -> list[dict[str, Any]]:
    rows = envelope["data"]["observations"]
    if not rows:
        return []
    wanted = set(years) if years else {rows[-1]["year"]}
    output: list[dict[str, Any]] = []
    for row in rows:
        if row["year"] not in wanted:
            continue
        for metric, unit in METRICS.items():
            if envelope["scope"] in {"utility-scale", "utility scale"} and metric.endswith(".capacity_gw"):
                continue
            if envelope["scope"] in {"all-sectors", "all sectors"} and "net_summer_capacity_gw" in metric:
                continue
            value: Any = row
            for part in metric.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            if value is None:
                continue
            number = Decimal(str(value))
            if not number.is_finite():
                raise ValueError("Non-finite observation cannot be cited.")
            output.append(
                {
                    "source_id": f"E{len(output) + 1}",
                    "mode": "observed_reference",
                    "region": envelope["region"],
                    "scope": envelope["scope"],
                    "year": row["year"],
                    "metric": metric,
                    "value": str(number),
                    "unit": unit,
                    "sources": envelope["sources"],
                }
            )
    return output


def verify_brief(brief: CitedBrief | dict[str, Any], evidence: list[dict[str, Any]]) -> CitedBrief:
    """Every selected source ID, number and unit must exactly match the current evidence."""
    validated = CitedBrief.model_validate(brief)
    index = {record["source_id"]: record for record in evidence}
    seen: set[str] = set()
    for claim in validated.claims:
        record = index.get(claim.source_id)
        try:
            exact = (
                record is not None
                and Decimal(claim.value).is_finite()
                and Decimal(claim.value) == Decimal(record["value"])
            )
        except (InvalidOperation, TypeError, KeyError):
            exact = False
        if record is None or claim.source_id in seen or not exact or claim.unit != record["unit"]:
            raise ValueError("Evidence citation, numeric value, or unit failed the deterministic post-check.")
        seen.add(claim.source_id)
    return CitedBrief(
        claims=[
            CitedClaim(
                source_id=c.source_id, value=index[c.source_id]["value"], unit=index[c.source_id]["unit"]
            )
            for c in validated.claims
        ]
    )
