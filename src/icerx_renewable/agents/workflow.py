"""Sequential planner, analyst, modeler and auditor; deterministic by default."""

from __future__ import annotations

import asyncio
import re
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .analyst import CitedBrief, CitedClaim, observation_evidence, verify_brief
from .runtime import async_model_brief

_REGIONS = {
    "US": r"\b(?:US|USA|United States|U\.S\.)\b|美国",
    "CN": r"\bchina\b|中国",
    "IN": r"\bindia\b|印度(?!尼西亚)",
    "DE": r"\bgermany\b|德国",
    "GB": r"\b(?:UK|United Kingdom|Britain)\b|英国",
    "FR": r"\bfrance\b|法国",
    "JP": r"\bjapan\b|日本",
    "BR": r"\bbrazil\b|巴西",
    "CA": r"\bcanada\b|加拿大",
    "AU": r"\baustralia\b|澳大利亚",
    "GLOBAL": r"\b(?:global|world)\b|全球",
    "RU": r"\brussia\b|俄罗斯",
    "KR": r"\b(?:south korea|korea)\b|韩国",
    "SA": r"\bsaudi arabia\b|沙特",
    "MX": r"\bmexico\b|墨西哥",
    "ID": r"\bindonesia\b|印度尼西亚|印尼",
    "IR": r"\biran\b|伊朗",
    "TR": r"\b(?:turkey|türkiye)\b|土耳其",
    "IT": r"\bitaly\b|意大利",
    "ES": r"\bspain\b|西班牙",
    "PL": r"\bpoland\b|波兰",
    "VN": r"\bvietnam\b|越南",
    "TW": r"\btaiwan\b|台湾",
}
_SCENARIO = re.compile(
    r"\b(?:scenario|simulate|simulation|datacenter|data center|data centre|BESS|storage)\b|情景|仿真|数据中心|储能",
    re.I,
)
_DOMAIN = re.compile(
    r"\b(?:renewable|renewables|wind|solar|capacity|generation|electricity|energy|power|share|buildout|grid|datacenter|data center|BESS|storage)\b|新能源|风电|风能|光伏|发电|装机|电力|能源|储能|情景|数据中心",
    re.I,
)


def identify_regions(text: str) -> list[str]:
    from ..adapters.ember import ISO3

    result = [region for region, pattern in _REGIONS.items() if re.search(pattern, text, re.I)]
    aliases = {**ISO3, **{code: code for code in _REGIONS}}
    for alias, code in aliases.items():
        # ISO codes must be uppercase to avoid interpreting the English word "in" as India.
        if re.search(r"(?<![A-Za-z])" + re.escape(alias) + r"(?![A-Za-z])", text) and code not in result:
            result.append(code)
    return result


class ResearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regions: list[str] = Field(max_length=4)
    years: list[int] = Field(max_length=11)
    layers: list[str]
    needs_scenario: bool
    notes: list[str]


def plan_question(question: str) -> ResearchPlan:
    """Small vocabulary and at most one region/two years; ambiguity is not guessed."""
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        raise ValueError("Research requires a nonempty question of at most 2000 characters.")
    if not _DOMAIN.search(question) and not _SCENARIO.search(question):
        raise ValueError("Question does not identify the supported renewable research domain.")
    regions = identify_regions(question)
    years = sorted({int(x) for x in re.findall(r"(?<!\d)(19\d{2}|20\d{2}|2100)(?!\d)", question)})
    if len(regions) > 4 or len(years) > 11 or (years and years[-1] - years[0] > 10):
        raise ValueError("Select up to four supported regions across at most ten years.")
    if len(years) == 2 and re.search(r"\d{4}\s*[-–—至]\s*\d{4}", question):
        years = list(range(years[0], years[-1] + 1))
    scenario = bool(_SCENARIO.search(question))
    notes = []
    if not regions:
        notes.append(
            "No supported region identified by this bounded planner; default US reference selected. Supply an exact supported region if another was intended."
        )
    if not years:
        notes.append("No explicit year supplied; latest available reference year selected.")
    if scenario:
        notes.append(
            "Scenario uses the published default assumptions, not extraction of arbitrary parameters from prose."
        )
    return ResearchPlan(
        regions=regions or ["US"],
        years=years,
        layers=["generation", "capacity", "share"],
        needs_scenario=scenario,
        notes=notes,
    )


def _scenario_evidence(envelope: dict[str, Any], start: int) -> list[dict[str, Any]]:
    units = {
        "demand_twh": "TWh",
        "clean_target_twh": "TWh",
        "gross_generation_twh": "TWh",
        "solar_capacity_gw": "GW",
        "wind_capacity_gw": "GW",
        "bess_power_gw": "GW",
        "bess_energy_gwh": "GWh",
    }
    data = envelope["data"]
    output: list[dict[str, Any]] = []
    for metric, unit in units.items():
        value = data.get(metric)
        if value is not None:
            quantity = Decimal(str(value))
            if not quantity.is_finite():
                raise ValueError("Scenario result contains non-finite quantities.")
            output.append(
                {
                    "source_id": f"E{start + len(output) + 1}",
                    "mode": "ASSUMPTION / NOT OBSERVED",
                    "region": "hypothetical",
                    "scope": envelope["scope"],
                    "year": None,
                    "metric": metric,
                    "value": str(quantity),
                    "unit": unit,
                    "sources": envelope.get("sources", []),
                }
            )
    return output


async def async_research(question: str, *, mode: str = "deterministic", model: Any = None) -> dict[str, Any]:
    """Review actual source evidence through explicit bounded roles.

    Model mode is an optional, operator-configured BYOK path. No model is called
    by default, and model-produced numbers are never used without exact validation.
    """
    if mode not in ("deterministic", "model"):
        raise ValueError("Choose deterministic or explicit model mode.")
    if model is not None and mode != "model":
        raise ValueError("Model argument is only accepted for explicit model mode.")
    plan = plan_question(question)
    from ..domain import scenarios
    from ..services.observatory import async_value_chain

    evidence: list[dict[str, Any]] = []
    unavailable_by_region: dict[str, list[int]] = {}
    for region in plan.regions:
        observation = await async_value_chain(
            region=region, source="ember" if len(plan.regions) > 1 else "reference"
        )
        selected = observation_evidence(observation, plan.years)
        if len(plan.regions) > 1:
            # A bounded same-edition panel of key observed metrics.
            selected = [
                e
                for e in selected
                if e["metric"]
                in {"solar.generation_twh", "wind.generation_twh", "wind_and_solar_generation_share_pct"}
            ]
        unavailable_by_region[region] = sorted(set(plan.years) - {e["year"] for e in selected})
        for row in selected:
            row["source_id"] = f"E{len(evidence) + 1}"
            evidence.append(row)
    unavailable = sorted({y for years in unavailable_by_region.values() for y in years})
    simulation = scenarios.simulate() if plan.needs_scenario else None
    if simulation:
        evidence.extend(_scenario_evidence(simulation, len(evidence)))
    # Bound optional selection even if underlying schema grows.
    if len(evidence) > 250:
        raise ValueError("Research evidence exceeds the bounded selection contract.")
    narrative = ""
    if evidence:
        brief = (
            await async_model_brief(evidence, model=model)
            if mode == "model"
            else CitedBrief(
                claims=[
                    CitedClaim(source_id=e["source_id"], value=e["value"], unit=e["unit"]) for e in evidence
                ]
            )
        )
        checked = verify_brief(brief, evidence)
        chosen = checked.model_dump()["claims"]
        narrative = checked.narrative_summary
    else:
        chosen = []
    by_id = {e["source_id"]: e for e in evidence}
    report = [
        "Deterministic source-grounded renewable research."
        if mode == "deterministic"
        else "Configured model selected claims; all numeric values and identifiers passed exact post-check."
    ]
    for item in chosen:
        row = by_id[item["source_id"]]
        report.append(
            f"[{row['source_id']}] {row['mode']} | {row['region']} | {row['year'] or 'scenario'} | {row['metric']}: {row['value']} {row['unit']}."
        )
    if unavailable:
        report.append(
            "Explicit requested years unavailable in this edition: " + ", ".join(map(str, unavailable)) + "."
        )
    report.extend(plan.notes)
    report.append(
        "Reference scope and source metadata accompany every observation; scenario values are hypothetical and not observed supply or reliability forecasts."
    )
    return {
        "mode": mode,
        "plan": plan.model_dump(),
        "stages": [
            {"role": "planner", "status": "complete"},
            {
                "role": "analyst",
                "status": "complete",
                "observation_count": len([e for e in evidence if e["mode"] == "observed_reference"]),
            },
            {"role": "modeler", "status": "complete" if simulation else "not_requested"},
            {
                "role": "auditor",
                "status": "verified" if chosen else "no_evidence",
                "claim_count": len(chosen),
            },
        ],
        "claims": chosen,
        "narrative_summary": narrative,
        "evidence": evidence,
        "scenario": simulation,
        "unavailable_years": unavailable,
        "unavailable_by_region": unavailable_by_region,
        "report": "\n\n".join(report),
    }


def research(question: str, *, mode: str = "deterministic", model: Any = None) -> dict[str, Any]:
    """Synchronous CLI compatibility; async clients should await async_research."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(async_research(question, mode=mode, model=model))
    raise ValueError("A running event loop requires await async_research(...).")
