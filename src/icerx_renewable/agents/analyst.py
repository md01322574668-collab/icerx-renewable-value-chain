"""Source-bound quantitative evidence and post-comparison validation."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .auditor import METRICS

EVIDENCE_METRICS = {**METRICS, "emissions_intensity_gco2e_per_kwh": "gCO2e/kWh"}


class CitedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(pattern=r"^E[1-9][0-9]{0,2}$")
    value: str = Field(min_length=1, max_length=64)
    unit: str = Field(min_length=1, max_length=20)


class CitedBrief(BaseModel):
    """A selection of numerical claims only; unconstrained prose is deliberately absent."""

    model_config = ConfigDict(extra="forbid")
    claims: list[CitedClaim] = Field(min_length=1, max_length=250)
    narrative_summary: str = Field(default="", max_length=4000)


def observation_evidence(envelope: dict[str, Any], years: list[int]) -> list[dict[str, Any]]:
    rows = envelope["data"]["observations"]
    if not rows:
        return []
    wanted = set(years) if years else {rows[-1]["year"]}
    output: list[dict[str, Any]] = []
    for row in rows:
        if row["year"] not in wanted:
            continue
        for metric, unit in EVIDENCE_METRICS.items():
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


def _unit_matches(tail: str, unit: str) -> bool:
    aliases = ("%", "percent", "percentage") if unit.casefold() in {"%", "percent"} else (unit,)
    return any(re.match(re.escape(alias) + r"(?![A-Za-z0-9/])", tail.lstrip(), re.I) for alias in aliases)


def _has_known_unit(tail: str) -> bool:
    return any(_unit_matches(tail, unit) for unit in set(EVIDENCE_METRICS.values()) | {"GWh", "MW", "MWh"})


def _matches_display(value: Decimal, actual: Decimal) -> bool:
    if not value.is_finite() or not actual.is_finite():
        return False
    if value == actual:
        return True
    if actual == 0 or abs(value - actual) / abs(actual) > Decimal("0.001"):
        return False
    try:
        digits = min(2, max(0, -int(value.as_tuple().exponent)))
        return value == actual.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return False


def _metric_matches(content: str, record: dict[str, Any]) -> bool:
    metric = record.get("metric")
    if not metric:
        return True  # compatibility for callers supplying a minimal catalogue
    solar = bool(re.search(r"\b(?:solar|photovoltaic|pv)\b|光伏|太阳能", content, re.I))
    wind = bool(re.search(r"\bwind\b|风电|风能", content, re.I))
    if re.search(r"\bemissions intensity\b|排放强度", content, re.I):
        return str(metric) == "emissions_intensity_gco2e_per_kwh"
    if solar and wind:
        return str(metric).startswith("wind_and_solar_")
    if solar:
        return str(metric).startswith(("solar.", "solar_"))
    if wind:
        return str(metric).startswith(("wind.", "wind_"))
    return True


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
    # Prose keeps each sentence tied to its own references; structured claims remain exact.
    # Matching a rounded presentation cannot license a different unit or source.
    narrative = validated.narrative_summary
    for sentence in re.split(r"(?<=[!?。！？])\s*|(?<=\.)\s+|\n+", narrative):
        citations = re.findall(r"\[(E[0-9]+)\]", sentence)
        if any(key not in index for key in citations):
            raise ValueError("Narrative citation failed deterministic post-check.")
        content = re.sub(r"\[E[0-9]+\]", "", sentence)
        nums = list(re.finditer(r"(?<![A-Za-z0-9])[-+]?\d+(?:[.,]\d+)*", content))
        if nums and not citations:
            raise ValueError("Numeric narrative lacks source citation.")
        if not nums:
            continue
        from .workflow import identify_regions

        regions = identify_regions(content)
        # Require separate numeric sentences for distinct countries: a citation
        # set cannot establish which quantity belongs to which country.
        if len(regions) > 1:
            raise ValueError("Use separate cited numeric sentences for distinct regions.")
        candidates = [index[c] for c in citations if not regions or index[c].get("region") == regions[0]]
        if not candidates:
            raise ValueError("Narrative region failed deterministic post-check.")
        candidates = [r for r in candidates if _metric_matches(content, r)]
        explicit_years = {
            int(m.group())
            for m in nums
            if re.fullmatch(r"(?:19|20)\d{2}|2100", m.group()) and not _has_known_unit(content[m.end() :])
        }
        if len(explicit_years) > 1:
            raise ValueError("Use separate cited numeric sentences for distinct years.")
        if explicit_years:
            candidates = [r for r in candidates if r.get("year") in explicit_years]
        for match in nums:
            raw = match.group()
            if not re.fullmatch(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", raw):
                raise ValueError("Narrative number is not a valid decimal representation.")
            number = Decimal(raw.replace(",", ""))
            tail = content[match.end() :]
            if not any(
                (_matches_display(number, Decimal(str(row["value"]))) and _unit_matches(tail, row["unit"]))
                or (
                    row.get("year") is not None
                    and number == Decimal(row["year"])
                    and number == number.to_integral_value()
                    and not _has_known_unit(tail)
                )
                for row in candidates
            ):
                raise ValueError("Narrative number or unit failed deterministic post-check.")
    return CitedBrief(
        narrative_summary=narrative,
        claims=[
            CitedClaim(
                source_id=c.source_id, value=index[c.source_id]["value"], unit=index[c.source_id]["unit"]
            )
            for c in validated.claims
        ],
    )
