"""EIA Electric Power Annual Table 4.5 aggregate plans, not realized capacity.

Public-domain EIA data under EIA copyright/reuse policy. Only national wind
and solar rows are retained. No facility records, names or operational data.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from html.parser import HTMLParser
from importlib.resources import files
from typing import Literal

from pydantic import Field

from icerx_renewable.domain.models import SourceArtifact, StrictModel

SOURCE_URL = "https://www.eia.gov/electricity/annual/html/epa_04_05.html"
MAX_BYTES = 2 * 1024 * 1024
LABELS = {"Wind": "wind", "Solar Thermal and Photovoltaic": "solar"}
PERIODS = ("2026", "2027", "2028", "2029", "2030", "2026-2030")


class TableParser(HTMLParser):
    """Extract text from the official SAS data table, not markup or links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.active = False
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table" and (dict(attrs).get("summary") or "").startswith("Procedure Report:"):
            self.active = True
        if self.active:
            if tag == "tr":
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.cell = []

    def handle_data(self, data: str) -> None:
        if self.active and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self.active:
            return
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            self.active = False


class PlanRow(StrictModel):
    period: Literal["2026", "2027", "2028", "2029", "2030", "2026-2030"]
    technology: Literal["wind", "solar"]
    addition_generator_records: int = Field(ge=0)
    planned_additions_net_summer_gw: Decimal = Field(ge=0)
    retirement_generator_records: int | None = Field(default=None, ge=0)
    planned_retirements_net_summer_gw: Decimal | None = Field(default=None, ge=0)
    net_generator_records: int | None = None
    planned_net_change_summer_gw: Decimal | None = None


class PlannedCapacityReference(StrictModel):
    source: SourceArtifact
    plans_as_of: date
    publication_date: date
    records: tuple[PlanRow, ...]
    transformation: str


def _number(value: str) -> Decimal | None:
    if value == "--":
        return None
    result = Decimal(value.replace(",", ""))
    if not result.is_finite():
        raise ValueError("Nonfinite EIA plan value")
    return result


def _count(value: str) -> int | None:
    result = _number(value)
    if result is None:
        return None
    if result != result.to_integral_value():
        raise ValueError("Invalid noninteger generator count")
    return int(result)


def _gw(value: str) -> Decimal | None:
    number = _number(value)
    return number / 1000 if number is not None else None


def _validate(doc: PlannedCapacityReference) -> PlannedCapacityReference:
    keys = [(r.period, r.technology) for r in doc.records]
    if len(keys) != len(set(keys)) or set(keys) != {(y, t) for y in PERIODS for t in LABELS.values()}:
        raise ValueError("Incomplete or duplicate EIA national aggregate plan rows")
    return doc


def make_reference(raw: bytes, *, acquired: datetime, bundled: bool = True) -> PlannedCapacityReference:
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("EIA planned additions table outside bounded size")
    html = raw.decode("iso-8859-1")
    if (
        "2026-2030" not in html
        or "December 31, 2025" not in html
        or "Planned Utility-Scale Generating Capacity Changes" not in html
    ):
        raise ValueError("Unexpected EIA Electric Power Annual plan table edition")
    parser = TableParser()
    parser.feed(html)
    period = ""
    records: list[PlanRow] = []
    for row in parser.rows:
        if len(row) == 1 and row[0].startswith("Year "):
            period = row[0].removeprefix("Year ")
        if not row or row[0] not in LABELS or period not in PERIODS:
            continue
        if len(row) != 7:
            raise ValueError("Unexpected EIA plan table row schema")
        records.append(
            PlanRow.model_validate(
                {
                    "period": period,
                    "technology": LABELS[row[0]],
                    "addition_generator_records": _count(row[1]),
                    "planned_additions_net_summer_gw": _gw(row[2]),
                    "retirement_generator_records": _count(row[3]),
                    "planned_retirements_net_summer_gw": _gw(row[4]),
                    "net_generator_records": _count(row[5]),
                    "planned_net_change_summer_gw": _gw(row[6]),
                }
            )
        )
    return _validate(
        PlannedCapacityReference(
            source=SourceArtifact(
                provider="us_eia_epa",
                dataset_id="EPA-4.5-2025",
                mode="bundled-snapshot" if bundled else "local-snapshot",
                source_url=SOURCE_URL,
                sha256=sha256(raw).hexdigest(),
                bytes=len(raw),
                retrieved_utc=acquired,
                attribution="U.S. Energy Information Administration, Electric Power Annual, Table 4.5 (October 21, 2026)",
                license_url="https://www.eia.gov/about/copyrights_reuse.php",
                note="Source HTML fingerprint. Survey-reported plans as of December 31, 2025, not construction commitments or realized capacity.",
            ),
            plans_as_of=date(2025, 12, 31),
            publication_date=date(2026, 10, 21),
            records=tuple(records),
            transformation="Select national Wind and Solar Thermal and Photovoltaic source rows only, for annual and provider-issued 2026–2030 total periods. Convert MW to GW; preserve -- as null and counts of reported generator records. Do not infer battery plans from mixed Other Energy Sources or derive queue duration.",
        )
    )


@lru_cache(maxsize=1)
def reference() -> PlannedCapacityReference:
    doc = PlannedCapacityReference.model_validate_json(
        files("icerx_renewable.assets").joinpath("pipeline-reference.json").read_bytes()
    )
    if doc.source.source_url != SOURCE_URL or doc.source.mode != "bundled-snapshot" or not doc.source.sha256:
        raise ValueError("Unexpected bundled plan source identity")
    return _validate(doc)
