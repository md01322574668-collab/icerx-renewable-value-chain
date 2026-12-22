"""Ember's July 2026 wide yearly electricity schema, no key for frozen reference.

Source: https://ember-energy.org/data/yearly-electricity-data/
Official dataset license: CC BY 4.0. Redistribution of normalized subset with
attribution and identified transformations. Do not mix Ember capacity with
EIA net summer capacity.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from pydantic import Field

from icerx_renewable.domain.models import Observation, SourceArtifact, StrictModel, Technology

SOURCE_URL = (
    "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv"
)
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
MAX_BYTES = 32 * 1024 * 1024
# Top 20 countries/economies with reported 2025 total generation in captured file,
# plus Italy and Poland for research coverage, and the provider's own World total.
ISO3 = {
    "CHN": "CN",
    "USA": "US",
    "IND": "IN",
    "RUS": "RU",
    "JPN": "JP",
    "BRA": "BR",
    "CAN": "CA",
    "KOR": "KR",
    "FRA": "FR",
    "IDN": "ID",
    "DEU": "DE",
    "SAU": "SA",
    "IRN": "IR",
    "MEX": "MX",
    "TUR": "TR",
    "VNM": "VN",
    "GBR": "GB",
    "TWN": "TW",
    "ESP": "ES",
    "AUS": "AU",
    "ITA": "IT",
    "POL": "PL",
}
CODES = frozenset(ISO3.values()) | {"GLOBAL"}
SOURCES = {"Wind", "Solar", "Wind and solar", "Total generation", "Demand"}
REQUIRED = {
    "Area",
    "ISO 3 code",
    "Year",
    "Area type",
    "Electricity source",
    "Generation (TWh)",
    "Generation YoY change (TWh)",
    "Generation YoY change (%)",
    "Share of generation (%)",
    "Capacity (GW)",
    "Emissions (MtCO2e)",
    "Emissions intensity (gCO2e/kWh)",
}


class EmberRegion(StrictModel):
    area: str
    observations: tuple[Observation, ...]

    @property
    def years(self) -> list[int]:
        return [row.year for row in self.observations]


class EmberReference(StrictModel):
    source: SourceArtifact
    regions: dict[str, EmberRegion] = Field(min_length=1)
    transformation: str


def decimal_or_none(value: str | None, *, signed: bool = False) -> Decimal | None:
    if value is None or not value.strip():
        return None
    if len(value) > 60:
        raise ValueError("Oversized Ember numeric field")
    try:
        result = Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError("Unrecognized Ember numeric value") from exc
    if not result.is_finite() or (not signed and result < 0) or abs(result) > Decimal("1e12"):
        raise ValueError("Nonfinite or out-of-range Ember field")
    return result


def parse_csv(raw: bytes, *, regions: frozenset[str] = CODES) -> dict[str, EmberRegion]:
    """Select provider-scope rows without summing country rows or imputing missing cells."""
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Ember CSV is empty or exceeds 32 MiB")
    if not regions or not regions <= CODES:
        raise ValueError("Unsupported Ember region request")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if not REQUIRED <= set(reader.fieldnames or ()):
        raise ValueError("Unrecognized Ember wide yearly CSV schema")
    grouped: dict[tuple[str, int], dict[str, dict[str, str]]] = defaultdict(dict)
    names: dict[str, str] = {}
    for row in reader:
        if row["Area type"] == "Country or economy":
            code = ISO3.get(row["ISO 3 code"])
        elif row["Area type"] == "Region" and row["Area"] == "World":
            code = "GLOBAL"
        else:
            continue
        metric = row["Electricity source"]
        if code not in regions or metric not in SOURCES:
            continue
        assert code is not None
        year = int(row["Year"])
        if not 1900 <= year <= 2100:
            raise ValueError("Unexpected Ember annual period")
        if year < 2000:
            continue
        if names.setdefault(code, row["Area"]) != row["Area"]:
            raise ValueError("Ambiguous Ember area label")
        values = grouped[(code, year)]
        if metric in values:
            raise ValueError("Duplicate Ember area/year/electricity source")
        values[metric] = row
    result: dict[str, list[Observation]] = defaultdict(list)
    for (code, year), metrics in sorted(grouped.items()):

        def number(metric: str, column: str, *, signed: bool = False) -> Decimal | None:
            return decimal_or_none(metrics.get(metric, {}).get(column), signed=signed)

        def technology(metric: str) -> Technology:
            return Technology(
                generation_twh=number(metric, "Generation (TWh)"),
                generation_share_pct=number(metric, "Share of generation (%)"),
                generation_yoy_change_pct=number(metric, "Generation YoY change (%)", signed=True),
                generation_change_twh=number(metric, "Generation YoY change (TWh)", signed=True),
                capacity_gw=number(metric, "Capacity (GW)"),
                # No net summer capacity or storage metric in this source scope.
            )

        observation = Observation(
            year=year,
            total_generation_twh=number("Total generation", "Generation (TWh)"),
            wind_and_solar_generation_share_pct=number("Wind and solar", "Share of generation (%)"),
            solar=technology("Solar"),
            wind=technology("Wind"),
            total_emissions_mtco2e=number("Total generation", "Emissions (MtCO2e)"),
            emissions_intensity_gco2e_per_kwh=number("Total generation", "Emissions intensity (gCO2e/kWh)"),
            electricity_demand_twh=number("Demand", "Generation (TWh)"),
        )
        if any(
            value is not None
            for value in (
                observation.total_generation_twh,
                observation.solar.generation_twh,
                observation.wind.generation_twh,
                observation.solar.capacity_gw,
                observation.wind.capacity_gw,
                observation.total_emissions_mtco2e,
                observation.electricity_demand_twh,
            )
        ):
            result[code].append(observation)
    if not result:
        raise ValueError("No requested Ember annual observations")
    return {code: EmberRegion(area=names[code], observations=tuple(rows)) for code, rows in result.items()}


def make_reference(raw: bytes, *, acquired: datetime, bundled: bool = False) -> EmberReference:
    return EmberReference(
        source=SourceArtifact(
            provider="ember_global",
            dataset_id="yearly-electricity-global-2026-wide",
            mode="bundled-snapshot" if bundled else "local-snapshot",
            source_url=SOURCE_URL,
            sha256=sha256(raw).hexdigest(),
            bytes=len(raw),
            retrieved_utc=acquired,
            attribution="Ember, Yearly Electricity Data; selected and normalized by icerx",
            license_url=LICENSE,
            note="Raw input fingerprint, not normalized JSON. Source reports all-sector country/economy aggregates; World is supplied by Ember, not reconstructed.",
        ),
        regions=parse_csv(raw),
        transformation="Select published Wind, Solar, Wind and solar, Total generation, Demand rows for 22 reported countries/economies and World. Preserve provider values/units; blanks remain null. No independent emissions or capacity-factor derivation.",
    )


@lru_cache(maxsize=1)
def reference() -> EmberReference:
    doc = EmberReference.model_validate_json(
        files("icerx_renewable.assets").joinpath("ember-reference.json").read_bytes()
    )
    if (
        doc.source.source_url != SOURCE_URL
        or doc.source.provider != "ember_global"
        or doc.source.mode != "bundled-snapshot"
        or not doc.source.sha256
    ):
        raise ValueError("Bundled Ember provenance is inconsistent")
    if not set(doc.regions) <= CODES:
        raise ValueError("Unexpected bundled Ember region")
    for region in doc.regions.values():
        if region.years != sorted(set(region.years)):
            raise ValueError("Bundled Ember years not unique and sorted")
    return doc


class EmberProvider:
    """Offline user-supplied CSV loader; never performs implicit network I/O."""

    provider_id = "ember_global"

    def load(self, path: str | Path, *, acquired: datetime) -> EmberReference:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        return make_reference(raw, acquired=acquired)
