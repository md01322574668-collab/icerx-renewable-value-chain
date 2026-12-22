"""Optional, bounded in-memory aggregation over attributed observation envelopes.

This layer offers fixed analytical queries, not a general SQL interpreter. It
preserves reported units, source scope and missing-value coverage; different
source editions are never silently pooled into a single aggregate. The hash of
source metadata identifies that metadata only, not independent authentication
of upstream records.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from decimal import Decimal, localcontext
from importlib import import_module
from typing import Any
from urllib.parse import parse_qsl, urlparse

from icerx_renewable.domain.models import Observation, ProvenanceEnvelope, SourceArtifact

MAX_ENVELOPES = 64
MAX_ROWS = 16_384
MAX_SOURCES_PER_ENVELOPE = 32
MAX_DECIMAL = Decimal("999999999999999.99999999")
QUANTUM = Decimal("0.00000001")
SourceEnvelope = dict[str, Any]

QUERY = """
SELECT region, scope, edition_id, min(year), max(year), count(*),
       count(wind_twh), sum(wind_twh), count(solar_twh), sum(solar_twh),
       count(total_twh), sum(total_twh),
       count(CASE WHEN wind_twh IS NOT NULL AND solar_twh IS NOT NULL
                        AND total_twh IS NOT NULL THEN 1 END),
       sum(CASE WHEN wind_twh IS NOT NULL AND solar_twh IS NOT NULL
                      AND total_twh IS NOT NULL THEN wind_twh + solar_twh END),
       sum(CASE WHEN wind_twh IS NOT NULL AND solar_twh IS NOT NULL
                      AND total_twh IS NOT NULL THEN total_twh END),
       count(emissions_mtco2e), sum(emissions_mtco2e)
FROM observations
WHERE year BETWEEN ? AND ?
GROUP BY region, scope, edition_id
ORDER BY region, scope, edition_id
"""


def _exact(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if not value.is_finite() or value < 0 or value > MAX_DECIMAL:
        raise ValueError("Analytics quantity outside the supported nonnegative decimal range")
    with localcontext() as ctx:
        ctx.prec = 32
        if value != value.quantize(QUANTUM):
            raise ValueError("Analytics quantity exceeds eight fractional places; no silent rounding")
        return value.quantize(QUANTUM)


def _metadata(sources: Sequence[SourceArtifact]) -> list[dict[str, Any]]:
    if not 1 <= len(sources) <= MAX_SOURCES_PER_ENVELOPE:
        raise ValueError("Analytics requires attributed observations with a bounded source list")
    result: list[dict[str, Any]] = []
    for source in sources:
        url = urlparse(source.source_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Analytics requires credential-free HTTPS provenance")
        if len(source.source_url) > 2048 or any(
            key.lower() in {"key", "api_key", "apikey", "token", "access_token", "signature", "password"}
            for key, _ in parse_qsl(url.query)
        ):
            raise ValueError("Credential-bearing source URLs cannot enter analytics")
        result.append(source.model_dump(mode="json"))
    return sorted(result, key=lambda doc: json.dumps(doc, sort_keys=True, ensure_ascii=True))


def _decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def summarize_observations(
    envelopes: SourceEnvelope | Sequence[SourceEnvelope],
    *,
    from_year: int | None = None,
    to_year: int | None = None,
) -> dict[str, Any]:
    """Compare annual observations by region, declared scope and source edition.

    Only observed envelopes from an explicit provider are accepted. Each year's
    reported wind/solar/total generation and electric-generation emissions is
    aggregated where available. Metric-specific coverage and paired-denominator
    coverage are reported, so missing years cannot become numeric zeros.
    """
    try:
        duckdb = import_module("duckdb")
    except ImportError as exc:
        raise RuntimeError("Install renewable-value-chain[analytics] to use DuckDB.") from exc

    lo, hi = 1900 if from_year is None else from_year, 2100 if to_year is None else to_year
    if type(lo) is not int or type(hi) is not int or not 1900 <= lo <= hi <= 2100:
        raise ValueError("Invalid inclusive annual range")
    docs = [envelopes] if isinstance(envelopes, dict) else list(envelopes)
    if not 1 <= len(docs) <= MAX_ENVELOPES:
        raise ValueError("Provide between one and 64 observation envelopes")

    seen: set[tuple[str, str, str, int]] = set()
    editions: dict[str, list[dict[str, Any]]] = {}
    rows: list[tuple[str, str, str, int, Decimal | None, Decimal | None, Decimal | None, Decimal | None]] = []
    warnings = {
        "Sums cover only reported annual observations; counts disclose missing data.",
        "Different regions, declared scopes, and source metadata editions remain separate; no cross-scope totals.",
        "The source metadata hash identifies the supplied provenance metadata only; it does not authenticate the upstream payload.",
        "Matched wind/solar share uses only years with all three generation fields, and is unavailable for a zero/invalid denominator.",
        "Emissions values, where reported, preserve the provider's definition rather than representing avoided carbon.",
    }
    for supplied in docs:
        envelope = ProvenanceEnvelope[dict[str, Any]].model_validate(supplied)
        if envelope.kind != "observed":
            raise ValueError("Analytics accepts observed envelopes, not scenarios or claims")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}", envelope.region):
            raise ValueError("Invalid region label")
        if not envelope.scope or len(envelope.scope) > 120:
            raise ValueError("Invalid scope label")
        metadata = _metadata(envelope.sources)
        serialized = json.dumps(
            metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        )
        edition_id = hashlib.sha256(serialized.encode()).hexdigest()
        editions[edition_id] = metadata
        for source in metadata:
            if source.get("sha256") is None:
                warnings.add(
                    "At least one source lacks a raw payload fingerprint; its metadata is retained without claiming verification."
                )
        observations = envelope.data.get("observations")
        if not isinstance(observations, list) or not observations:
            raise ValueError("Analytics requires an observations list")
        if len(rows) + len(observations) > MAX_ROWS:
            raise ValueError("Analytics observation limit exceeded")
        for item in observations:
            row = Observation.model_validate(item)
            key = (envelope.region, envelope.scope, edition_id, row.year)
            if key in seen:
                raise ValueError("Duplicate region/scope/source-edition/year; refusing double-count")
            seen.add(key)
            rows.append(
                (
                    *key,
                    _exact(row.wind.generation_twh),
                    _exact(row.solar.generation_twh),
                    _exact(row.total_generation_twh),
                    _exact(row.total_emissions_mtco2e),
                )
            )
        warnings.update(envelope.warnings)

    # All SQL is fixed, values use bound parameters. External files, network
    # access and extension autoloading are disabled; the connection is temporary.
    connection = duckdb.connect(
        ":memory:",
        config={
            "enable_external_access": "false",
            "threads": "1",
            "memory_limit": "128MB",
            "temp_directory": "",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
        },
    )
    try:
        connection.execute("""
            CREATE TABLE observations (
                region VARCHAR, scope VARCHAR, edition_id VARCHAR, year INTEGER,
                wind_twh DECIMAL(24,8), solar_twh DECIMAL(24,8), total_twh DECIMAL(24,8),
                emissions_mtco2e DECIMAL(24,8), PRIMARY KEY(region,scope,edition_id,year)
            )
        """)
        connection.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?)", rows)
        result = connection.execute(QUERY, [lo, hi]).fetchall()
    finally:
        connection.close()
    if not result:
        raise ValueError("No observation falls within the requested range")

    groups: list[dict[str, Any]] = []
    active: set[str] = set()
    for (
        region,
        scope,
        edition,
        first,
        last,
        count,
        wind_n,
        wind_sum,
        solar_n,
        solar_sum,
        total_n,
        total_sum,
        pair_n,
        pair_renewable,
        pair_total,
        emission_n,
        emission_sum,
    ) in result:
        active.add(edition)
        weighted = None
        if (
            pair_total is not None
            and pair_renewable is not None
            and 0 < pair_total
            and pair_renewable <= pair_total
        ):
            with localcontext() as ctx:
                ctx.prec = 32
                weighted = (100 * pair_renewable / pair_total).quantize(QUANTUM)
        groups.append(
            {
                "region": region,
                "scope": scope,
                "source_metadata_sha256": edition,
                "first_observed_year": first,
                "last_observed_year": last,
                "observed_year_count": count,
                "wind_generation_twh_sum": _decimal_text(wind_sum),
                "wind_reported_years": wind_n,
                "solar_generation_twh_sum": _decimal_text(solar_sum),
                "solar_reported_years": solar_n,
                "total_generation_twh_sum": _decimal_text(total_sum),
                "total_reported_years": total_n,
                "matched_generation_years": pair_n,
                "matched_wind_solar_generation_twh": _decimal_text(pair_renewable),
                "matched_total_generation_twh": _decimal_text(pair_total),
                "weighted_wind_solar_generation_share_pct": _decimal_text(weighted),
                "total_electricity_emissions_mtco2e_sum": _decimal_text(emission_sum),
                "emissions_reported_years": emission_n,
            }
        )
    active_sources = {
        json.dumps(s, sort_keys=True, ensure_ascii=True): s for edition in active for s in editions[edition]
    }
    return {
        "kind": "comparison",
        "region": groups[0]["region"] if len({g["region"] for g in groups}) == 1 else "MULTIPLE",
        "scope": groups[0]["scope"] if len({g["scope"] for g in groups}) == 1 else "separate declared scopes",
        "methodology_note": "Fixed DuckDB decimal query over reported annual rows, bounded in-memory store; no arbitrary SQL.",
        "warnings": sorted(warnings),
        "sources": [active_sources[k] for k in sorted(active_sources)],
        "data": {
            "from_year": from_year,
            "to_year": to_year,
            "groups": groups,
            "source_editions": {key: editions[key] for key in sorted(active)},
        },
    }
