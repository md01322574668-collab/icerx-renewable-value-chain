"""Conservative claim extraction and same-edition verification."""

from __future__ import annotations

import asyncio
import re
from decimal import Decimal, InvalidOperation
from textwrap import wrap
from typing import Any
from xml.sax.saxutils import escape

METRICS = {
    "solar.generation_twh": "TWh",
    "wind.generation_twh": "TWh",
    "solar.net_summer_capacity_gw": "GW",
    "wind.net_summer_capacity_gw": "GW",
    "solar.capacity_gw": "GW",
    "wind.capacity_gw": "GW",
    "solar.generation_share_pct": "%",
    "wind.generation_share_pct": "%",
    "wind_and_solar_generation_share_pct": "%",
    "total_generation_twh": "TWh",
    "wind_and_solar_generation_twh": "TWh",
    "solar.generation_yoy_change_pct": "%",
    "wind.generation_yoy_change_pct": "%",
    "solar.generation_change_twh": "TWh",
    "wind.generation_change_twh": "TWh",
}
UNITS = {
    "gw": ("power", "GW", Decimal(1)),
    "mw": ("power", "GW", Decimal("0.001")),
    "tw": ("power", "GW", Decimal(1000)),
    "twh": ("energy", "TWh", Decimal(1)),
    "gwh": ("energy", "TWh", Decimal("0.001")),
    "mwh": ("energy", "TWh", Decimal("0.000001")),
    "%": ("share", "%", Decimal(1)),
}
SCOPE = "utility scale"
_SCOPE_ALIASES = {"utility scale", "utility-scale", "utility_scale", "公用事业级", "公用事业规模"}
_MAX_TEXT = 2000
_NUMBER = r"[+\-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
# Boundary permits Chinese adjacent text while excluding alphanumeric suffixes.
_QUANTITY = re.compile(rf"(?<![A-Za-z0-9.,])({_NUMBER})\s*(TWh|GWh|MWh|GW|MW|TW|%)(?![A-Za-z0-9])", re.I)
_YEAR = re.compile(r"(?<!\d)(19\d{2}|20\d{2}|2100)(?!\d)")
_US = re.compile(r"\b(?:united states|u\.?s\.?a?\.?|america)\b|美国", re.I)
_OTHER_REGION = re.compile(
    r"\b(?:global|worldwide|china|india|europe|germany|texas|california|uk|state of)\b|全球|中国|印度|德国|欧洲|英国|加州|得州",
    re.I,
)
_WIDE_SCOPE = re.compile(
    r"\b(?:all[- ]scale|all sectors|all generators|rooftop|distributed|residential|nameplate|installed nameplate|including small[- ]scale)\b|全口径|户用|屋顶|分布式|铭牌|含小规模",
    re.I,
)
_UTILITY = re.compile(r"\butility[- ]scale\b|公用事业级|公用事业规模", re.I)
_UNSUPPORTED = re.compile(
    r"\b(?:not|never|between|forecast|projected|estimated|target|capacity factor|renewables total|renewable total)\b|预测|目标|容量因子|总可再生",
    re.I,
)
_COMPARATORS = (
    ("at_most", re.compile(r"\b(?:at most|less than|under|no more than)\b|不超过|至多|低于", re.I)),
    ("at_least", re.compile(r"\b(?:at least|more than|over|exceeded|exceeds)\b|至少|超过|高于", re.I)),
    ("approx", re.compile(r"\b(?:about|approximately|around|roughly)\b|约|大约", re.I)),
)
_GROWTH = re.compile(r"\b(?:growth|grew|increase[ds]?|year-on-year|yoy)\b|增长|增速|同比", re.I)
_DECLINE = re.compile(r"\b(?:decrease[ds]?|decline[ds]?|fell)\b|下降|减少", re.I)
_ALL_SCOPE = re.compile(r"\b(?:all[- ]sectors?|all[- ]scale)\b|全口径|全行业", re.I)
_LABELS = {
    "solar": re.compile(r"\b(?:solar|photovoltaic|pv)\b|光伏|太阳能", re.I),
    "wind": re.compile(r"\bwind\b|风电|风能", re.I),
}
_SHARE = re.compile(r"\b(?:share|percentage of generation|proportion)\b|占比|发电份额|份额", re.I)
_GENERATION = re.compile(
    r"\b(?:generation|generated|generation output|electricity output)\b|发电量|发电", re.I
)
_CAPACITY = re.compile(r"\b(?:capacity|net summer capacity)\b|装机|容量", re.I)
_TOTAL = re.compile(
    r"\b(?:total electricity generation|total generation|total power generation)\b|总发电量|总发电", re.I
)


def _normalize_region(region: str) -> str:
    return (
        "US"
        if re.fullmatch(r"(?:US|USA|U\.S\.|United States|美国)", region.strip(), re.I)
        else region.strip().upper()
    )


def _number(value: object, *, signed: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError("Claim quantity must be a finite nonnegative number.")
    raw = str(value)
    if len(raw) > 48 or not re.fullmatch(r"[+\-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+\-]?\d{1,3})?", raw):
        raise ValueError("Claim quantity must be a finite nonnegative number.")
    try:
        number = Decimal(raw)
        if not number.is_finite() or not (Decimal("-1e12") if signed else Decimal(0)) <= number <= Decimal(
            "1e12"
        ):
            raise ValueError("Claim quantity outside the supported nonnegative range.")
    except InvalidOperation:
        raise ValueError("Invalid claim quantity.") from None
    return number


def _extract(text: str) -> dict[str, Any]:
    """Recognize one explicit point claim, not arbitrary narrative inference."""
    if not isinstance(text, str) or not text.strip() or len(text) > _MAX_TEXT:
        raise ValueError("Provide one explicit claim of at most 2000 characters.")
    if _UNSUPPORTED.search(text):
        raise ValueError(
            "Comparative, negative, hypothetical or non-point statements need a structured claim."
        )
    quantities = list(_QUANTITY.finditer(text))
    years = set(_YEAR.findall(_QUANTITY.sub("", text)))
    if len(years) != 1 or len(quantities) != 1:
        raise ValueError("Text requires exactly one distinct year and one point quantity with explicit unit.")
    from .workflow import identify_regions

    regions = identify_regions(text)
    if len(regions) != 1:
        raise ValueError("Text requires one explicit supported region.")
    region = regions[0]
    comparators = [name for name, pattern in _COMPARATORS if pattern.search(text)]
    # "不超过" includes "超过"; the longer negative form has precedence.
    if "不超过" in text:
        comparators = [name for name in comparators if name != "at_least"]
    if len(comparators) > 1:
        raise ValueError("Ambiguous comparison operators.")
    comparator = comparators[0] if comparators else "exact"
    growth = bool(_GROWTH.search(text))
    decline = bool(_DECLINE.search(text))
    if decline and comparator in {"at_least", "at_most"}:
        comparator = {"at_least": "at_most", "at_most": "at_least"}[comparator]
    tech = [name for name, pattern in _LABELS.items() if pattern.search(text)]
    share, generation, capacity = (
        bool(_SHARE.search(text)),
        bool(_GENERATION.search(text)),
        bool(_CAPACITY.search(text)),
    )
    if capacity and (share or generation):
        raise ValueError("Multiple competing claim metrics; submit one structured metric.")
    if (growth or decline) and len(tech) == 1 and not (capacity or share):
        metric = (
            f"{tech[0]}.generation_yoy_change_pct"
            if quantities[0].group(2) == "%"
            else f"{tech[0]}.generation_change_twh"
        )
    elif len(tech) == 2 and generation and not share:
        metric = "wind_and_solar_generation_twh"
    elif len(tech) == 2 and share and generation:
        metric = "wind_and_solar_generation_share_pct"
    elif len(tech) == 1 and share:
        metric = f"{tech[0]}.generation_share_pct"
    elif len(tech) == 1 and generation and not share:
        metric = f"{tech[0]}.generation_twh"
    elif len(tech) == 1 and capacity:
        metric = f"{tech[0]}.net_summer_capacity_gw" if region == "US" else f"{tech[0]}.capacity_gw"
    elif not tech and _TOTAL.search(text):
        metric = "total_generation_twh"
    else:
        raise ValueError(
            "Claim does not identify one supported generation, share or net-summer capacity metric."
        )
    scope = (
        SCOPE
        if _UTILITY.search(text)
        else "all-sectors"
        if _ALL_SCOPE.search(text)
        else "wider or incompatible scope"
        if _WIDE_SCOPE.search(text)
        else None
    )
    if region != "US" and scope is None:
        scope = "all-sectors"  # explicitly stated reference interpretation in output
    quantity = quantities[0]
    return {
        "region": region,
        "year": int(next(iter(years))),
        "metric": metric,
        "value": ("-" if decline and not quantity.group(1).startswith("-") else "")
        + quantity.group(1).replace(",", "").lstrip("+" if decline else " "),
        "comparator": comparator,
        "unit": quantity.group(2),
        "scope": scope,
        "raw_quote": text[:_MAX_TEXT],
    }


def _claim(
    region: object,
    year: object,
    metric: object,
    value: object,
    unit: object,
    scope: object = None,
    raw_quote: object = None,
    comparator: object = "exact",
) -> dict[str, Any]:
    if not isinstance(region, str) or not region.strip() or len(region) > 40:
        raise ValueError("Claim requires a bounded region.")
    if isinstance(year, bool) or not isinstance(year, int) or not 1949 <= year <= 2100:
        raise ValueError("Claim requires an integer year from 1949 to 2100.")
    if not isinstance(metric, str) or metric not in METRICS:
        raise ValueError("Claim requires an exact supported metric identifier.")
    if not isinstance(unit, str) or len(unit) > 12 or unit.casefold() not in UNITS:
        raise ValueError("Claim requires a supported power, energy or percentage unit.")
    if scope is not None and (not isinstance(scope, str) or len(scope) > 100):
        raise ValueError("Supply a bounded scope or leave it absent.")
    normalized_scope = (
        SCOPE if isinstance(scope, str) and scope.strip().casefold() in _SCOPE_ALIASES else scope
    )
    if isinstance(scope, str) and scope.strip().casefold() in {
        "all-sectors",
        "all sectors",
        "all_sectors",
        "全行业",
        "全口径",
    }:
        normalized_scope = "all-sectors"
    if comparator not in ("exact", "approx", "at_least", "at_most"):
        raise ValueError("Unknown comparison operator.")
    return {
        "region": _normalize_region(region),
        "comparator": comparator,
        "year": year,
        "metric": metric,
        "value": str(_number(value, signed="change" in metric)),
        "unit": unit,
        "scope": normalized_scope,
        "raw_quote": raw_quote if isinstance(raw_quote, str) else None,
    }


def _result(
    verdict: str,
    reason: str,
    *,
    claim: dict[str, Any] | None = None,
    actual: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
    comparison: dict[str, Any] | None = None,
    years: list[int] | None = None,
) -> dict[str, Any]:
    # Markdown intentionally excludes raw user prose, preventing injection or misleading quotations.
    markdown = f"## Renewable claim audit\n\n**{verdict}** — {reason}"
    if actual:
        markdown += f"\n\nReference: {actual['region']} · {actual['year']} · {actual['metric']} = {actual['value']} {actual['unit']} ({actual['scope']})."
    if evidence:
        markdown += "\n\nSource: same verified reference edition; inspect the attached provenance."
    markdown += "\n\nScope-limited descriptive check, not an assessment of intent or a substitute for the original publisher."
    lines = wrap(reason, width=72, break_long_words=True)
    if actual:
        lines.extend(
            wrap(
                f"{actual['region']} / {actual['year']} / {actual['metric']}: {actual['value']} {actual['unit']} ({actual['scope']})",
                width=72,
            )
        )
    lines.append("Scope-limited check; see source evidence in the result.")
    fingerprint = ""
    if evidence and evidence.get("sources"):
        fingerprint = "; ".join(str(v.get("sha256") or "")[:12] for v in evidence["sources"])
    if fingerprint:
        lines.append("SHA-256: " + fingerprint)
    if claim and actual and comparison:
        lines.append(
            f"Claim {comparison['normalized_value']} vs reference {actual['value']} {actual['unit']}"
        )
    bars = ""
    if comparison and actual and claim:
        left, right = abs(Decimal(comparison["normalized_value"])), abs(Decimal(actual["value"]))
        scale = max(left, right, Decimal("0.0001"))
        y = 116 + 26 * len(lines)
        bars = (
            f'<text x="32" y="{y + 11}" font-size="12" fill="#715824">Claim</text>'
            f'<rect x="116" y="{y + 1}" width="{float(left / scale) * 652:.2f}" height="10" fill="#c1a66d" rx="3"/>'
            f'<text x="32" y="{y + 30}" font-size="12" fill="#17674f">Reference</text>'
            f'<rect x="116" y="{y + 20}" width="{float(right / scale) * 652:.2f}" height="10" fill="#1c9474" rx="3"/>'
        )
    height = 170 + 26 * len(lines)
    texts = "".join(
        f'<text x="32" y="{110 + i * 26}" fill="#24454b" font-size="15">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}" role="img">'
        '<title>Renewable reference audit</title><rect width="100%" height="100%" rx="12" fill="#ffffff" stroke="#d6e7e4"/>'
        '<g font-family="system-ui,sans-serif"><text x="32" y="39" font-size="17" fill="#227969">ICERX / CLAIM AUDIT</text>'
        f'<text x="32" y="75" font-size="24" fill="#1c5149">{escape(verdict)}</text>{texts}{bars}</g></svg>'
    )
    return {
        "verdict": verdict,
        "status": "SUPPORTED" if verdict == "VERIFIED" else verdict,
        "claim": claim,
        "reason": reason,
        "actual": actual,
        "evidence": evidence,
        "comparison": comparison,
        "possible_matching_years": years or [],
        "markdown": markdown,
        "svg": svg,
    }


def _metric(row: dict[str, Any], metric: str) -> Decimal:
    if metric == "wind_and_solar_generation_twh":
        return _number(row["wind"]["generation_twh"]) + _number(row["solar"]["generation_twh"])
    value: Any = row
    for key in metric.split("."):
        value = value[key]
    return _number(value, signed="change" in metric)


def _tolerance(value: Decimal) -> Decimal:
    return max(Decimal("0.05"), abs(value) * Decimal("0.005"))


def audit(
    claim_text: str | None = None,
    *,
    extraction_mode: str = "deterministic",
    extraction_model: Any = None,
    **structured: Any,
) -> dict[str, Any]:
    """Check one claim against a fixed source edition. No model or web lookup is used."""
    try:
        if extraction_mode not in {"deterministic", "model"}:
            raise ValueError("Unsupported extraction mode.")
        if claim_text is not None:
            if any(value is not None for value in structured.values()):
                raise ValueError("Use text or structured fields, not both.")
            try:
                extracted = _extract(claim_text)
            except ValueError:
                if extraction_mode != "model":
                    raise
                from .runtime import extract_claim

                extracted = extract_claim(claim_text, model=extraction_model)
        else:
            extracted = structured
        claim = _claim(**extracted)
    except (ValueError, TypeError) as exc:
        # Do not return arbitrary exception prose for TypeError (e.g. malformed keys).
        message = (
            str(exc)
            if isinstance(exc, ValueError)
            else "Structured claim requires region, year, metric, value, unit, and optional scope."
        )
        return _result("UNVERIFIABLE", message)
    metric, canonical = claim["metric"], METRICS[claim["metric"]]
    src_dimension, _, multiplier = UNITS[claim["unit"].casefold()]
    if src_dimension != UNITS[canonical.casefold()][0]:
        return _result(
            "MISLEADING_UNIT",
            f"The named metric requires {canonical}; the claimed unit measures a different dimension.",
            claim=claim,
        )
    region = claim["region"]
    expected_scope = SCOPE if region == "US" else "all-sectors"
    if claim["scope"] not in (None, "", expected_scope):
        return _result(
            "UNVERIFIABLE",
            "Claim scope differs from the selected reference. It cannot be adjudicated from that source alone.",
            claim=claim,
        )
    if (region != "US" and "net_summer_capacity_gw" in metric) or (
        region == "US" and metric.endswith(".capacity_gw")
    ):
        return _result(
            "UNVERIFIABLE",
            "Capacity definition differs from the selected reference. Net-summer capacity and reported aggregate capacity are separate quantities.",
            claim=claim,
        )
    raw = claim.get("raw_quote")
    ambiguous_capacity = bool(
        raw
        and "net_summer_capacity_gw" in metric
        and not re.search(r"\bnet summer\b|净夏季|夏季净", raw, re.I)
    )
    try:
        from ..services.observatory import value_chain

        envelope = value_chain(region=region, from_year=None, to_year=None, source="reference")
        actual_scope = envelope["scope"]
        if actual_scope not in (
            {SCOPE, "utility-scale"} if region == "US" else {"all-sectors", "all sectors"}
        ):
            raise ValueError("Reference scope mismatch.")
        evidence = {
            "sources": envelope["sources"],
            "scope": actual_scope,
            "methodology_note": envelope.get("methodology_note"),
            "kind": envelope.get("kind"),
        }
        rows = envelope["data"]["observations"]
        matches = [row for row in rows if row["year"] == claim["year"]]
        if len(matches) != 1:
            return _result(
                "UNVERIFIABLE",
                "The requested observation year is absent from this reference edition.",
                claim=claim,
                evidence=evidence,
            )
        try:
            reference = _metric(matches[0], metric)
        except (ValueError, KeyError, TypeError):
            return _result(
                "UNVERIFIABLE",
                "The requested metric is missing in the selected exact-date reference observation.",
                claim=claim,
                evidence=evidence,
            )
        actual = {
            "value": str(reference),
            "unit": canonical,
            "scope": actual_scope,
            "region": region,
            "year": claim["year"],
            "metric": metric,
        }
        normalized = _number(claim["value"], signed="change" in metric) * multiplier
        tolerance = _tolerance(reference)
        difference = abs(normalized - reference)
        comparison = {
            "normalized_value": str(normalized),
            "tolerance": str(tolerance),
            "absolute_difference": str(difference),
        }
        operator = claim["comparator"]
        matches_comparator = (
            reference >= normalized
            if operator == "at_least"
            else reference <= normalized
            if operator == "at_most"
            else difference <= tolerance
        )
        comparison["comparator"] = operator
        if (
            claim.get("raw_quote")
            and difference == 0
            and re.search(
                r"\b(?:more than|less than|over|under|exceeded|exceeds)\b|(?<!不)超过|低于|高于",
                claim["raw_quote"],
                re.I,
            )
        ):
            matches_comparator = False
        if matches_comparator:
            complete = claim["scope"] == expected_scope and not ambiguous_capacity
            return _result(
                "VERIFIED" if complete else "PARTIALLY_TRUE",
                "Quantity satisfies the stated comparison against the selected reference."
                if complete
                else "Quantity matches the reference within rounding tolerance, but the claim omits the precise scope or capacity definition.",
                claim=claim,
                actual=actual,
                evidence=evidence,
                comparison=comparison,
            )
        possible_years = []
        for row in rows:
            if row["year"] == claim["year"]:
                continue
            try:
                candidate = _metric(row, metric)
            except (ValueError, KeyError, TypeError):
                continue
            if abs(normalized - candidate) <= _tolerance(candidate):
                possible_years.append(row["year"])
        reason = "Quantity does not satisfy the stated comparison against the selected reference."
        if possible_years:
            reason += " It is numerically compatible with one or more other dates in this edition; that does not prove which year the author intended."
        if not claim["scope"] or ambiguous_capacity:
            return _result(
                "UNVERIFIABLE",
                reason
                + " Precise scope or capacity definition is absent, so the reference cannot alone contradict a potentially different population.",
                claim=claim,
                actual=actual,
                evidence=evidence,
                comparison=comparison,
                years=possible_years,
            )
        return _result(
            "CONTRADICTED",
            reason,
            claim=claim,
            actual=actual,
            evidence=evidence,
            comparison=comparison,
            years=possible_years,
        )
    except (KeyError, TypeError, ValueError, OSError, ImportError):
        return _result("UNVERIFIABLE", "An eligible exact source observation could not be read.", claim=claim)


async def async_audit(
    claim_text: str | None = None,
    *,
    extraction_mode: str = "deterministic",
    extraction_model: Any = None,
    **structured: Any,
) -> dict[str, Any]:
    """Native async model extraction, with deterministic reference work in a worker."""
    if (
        extraction_mode == "model"
        and claim_text is not None
        and not any(v is not None for v in structured.values())
    ):
        try:
            _extract(claim_text)
        except ValueError:
            from .runtime import async_extract_claim

            try:
                extracted = await async_extract_claim(claim_text, model=extraction_model)
            except ValueError as exc:
                return _result("UNVERIFIABLE", str(exc))
            return await asyncio.to_thread(audit, **extracted)
    return await asyncio.to_thread(
        audit, claim_text, extraction_mode=extraction_mode, extraction_model=extraction_model, **structured
    )
