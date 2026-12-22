"""2025 National Laboratory of the Rockies ATB selected engineering benchmarks.

These are published model assumptions/estimates and projections, not costs
observed at actual assets. All monetary values are in 2023 USD. Entity name
NREL is retained in provider identifier for continuity; the publisher now
uses National Laboratory of the Rockies (NLR).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from typing import Literal

from pydantic import Field

from icerx_renewable.domain.models import SourceArtifact, StrictModel

SOURCE_URL = "https://oedi-data-lake.s3.amazonaws.com/ATB/electricity/parquet/2025/v2.0.0/ATBe.parquet"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
CATALOG = "https://catalog.data.gov/dataset/2025-annual-technology-baseline-atb-cost-and-performance-data-for-electricity-generation-t"
MAX_BYTES = 32 * 1024 * 1024
PARAMETERS = {
    "CAPEX": "$/kW",
    "Fixed O&M": "$/kW-yr",
    "Variable O&M": "$/MWh",
    "LCOE": "$/MWh",
    "CF": "",
    "Round-Trip Efficiency": "",
}
SELECTED = {
    ("UtilityPV", "Class5", "Tracking PV", 30),
    ("LandbasedWind", "Class4", "Wind Turbine Technology 1", 30),
    ("OffShoreWind", "Class3", "Fixed-Bottom", 30),
    ("Utility-Scale Battery Storage", "4Hr Battery Storage", "Lithium Ion - 4 Hr", 20),
}
YEARS = {2025, 2030, 2040, 2050}


class ATBRecord(StrictModel):
    technology: str
    techdetail: str
    techdetail2: str
    display_name: str
    cost_recovery_years: int
    case: Literal["R&D"]
    scenario: Literal["Conservative", "Moderate", "Advanced"]
    year: int
    parameter: str
    unit: str
    value: Decimal = Field(ge=0)
    source_metric_key: str
    currency_basis: Literal["2023 USD", "not monetary"]


class ATBReference(StrictModel):
    source: SourceArtifact
    records: tuple[ATBRecord, ...]
    transformation: str


def _validate(doc: ATBReference) -> ATBReference:
    keys = [
        (r.technology, r.techdetail, r.techdetail2, r.cost_recovery_years, r.scenario, r.year, r.parameter)
        for r in doc.records
    ]
    if not keys or len(keys) != len(set(keys)):
        raise ValueError("ATB records empty or duplicate")
    for r in doc.records:
        if (
            r.technology,
            r.techdetail,
            r.techdetail2,
            r.cost_recovery_years,
        ) not in SELECTED or r.year not in YEARS:
            raise ValueError("Unrecognized ATB representative technology or model year")
        if r.parameter not in PARAMETERS or r.unit != PARAMETERS[r.parameter]:
            raise ValueError("Unexpected ATB parameter or unit")
        if not r.unit and r.value > 1:
            raise ValueError("ATB fractional factor must be in [0,1]")
        if r.currency_basis != ("2023 USD" if "$" in r.unit else "not monetary"):
            raise ValueError("ATB currency basis mismatch")
    return doc


class NRELATBProvider:
    """Optional local official Parquet adapter; no network or cloud credentials."""

    provider_id = "nrel_atb"

    def load(self, path: str | Path, *, acquired: datetime, bundled: bool = False) -> ATBReference:
        file = Path(path)
        with file.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if not raw or len(raw) > MAX_BYTES or raw[:4] != b"PAR1" or raw[-4:] != b"PAR1":
            raise ValueError("Expected official ATB Parquet within 32 MiB")
        try:
            import duckdb
        except ImportError as exc:
            raise RuntimeError("ATB local Parquet loading requires the optional analytics extra") from exc
        # Read the exact fingerprinted bytes using a private temporary file,
        # not a user-supplied SQL fragment or URI.
        from tempfile import TemporaryDirectory

        records: list[ATBRecord] = []
        with TemporaryDirectory(prefix="icerx-atb-") as tmp:
            safe_path = Path(tmp) / "ATBe.parquet"
            safe_path.write_bytes(raw)
            with duckdb.connect(
                config={"autoload_known_extensions": "false", "autoinstall_known_extensions": "false"}
            ) as conn:
                query = """
                SELECT technology, techdetail, techdetail2, display_name, crpyears,
                       core_metric_case, scenario, core_metric_variable, core_metric_parameter,
                       units, value, core_metric_key
                FROM read_parquet(?)
                WHERE atb_year=2025 AND core_metric_case='R&D'
                  AND tax_credit_case IS NULL AND scenario IN ('Advanced','Moderate','Conservative')
                  AND core_metric_variable IN (2025,2030,2040,2050)
                  AND core_metric_parameter IN ('CAPEX','Fixed O&M','Variable O&M','LCOE','CF','Round-Trip Efficiency')
                  AND (
                  (technology='UtilityPV' AND techdetail='Class5' AND techdetail2='Tracking PV' AND crpyears=30)
                  OR (technology='LandbasedWind' AND techdetail='Class4' AND techdetail2='Wind Turbine Technology 1' AND crpyears=30)
                  OR (technology='OffShoreWind' AND techdetail='Class3' AND techdetail2='Fixed-Bottom' AND crpyears=30)
                  OR (technology='Utility-Scale Battery Storage' AND techdetail='4Hr Battery Storage' AND techdetail2='Lithium Ion - 4 Hr' AND crpyears=20))
                ORDER BY technology, scenario, core_metric_variable, core_metric_parameter
                """
                for row in conn.execute(query, [str(safe_path)]).fetchall():
                    if row[10] is None:  # missing estimates are not zeros
                        continue
                    records.append(
                        ATBRecord(
                            technology=row[0],
                            techdetail=row[1],
                            techdetail2=row[2],
                            display_name=row[3],
                            cost_recovery_years=row[4],
                            case=row[5],
                            scenario=row[6],
                            year=row[7],
                            parameter=row[8],
                            unit=row[9],
                            value=Decimal(str(row[10])),
                            source_metric_key=str(row[11]),
                            currency_basis="2023 USD" if "$" in row[9] else "not monetary",
                        )
                    )
        return _validate(
            ATBReference(
                source=SourceArtifact(
                    provider="nrel_atb",
                    dataset_id="ATB-electricity-2025-v2.0.0",
                    source_url=SOURCE_URL,
                    mode="bundled-snapshot" if bundled else "local-snapshot",
                    sha256=sha256(raw).hexdigest(),
                    bytes=len(raw),
                    retrieved_utc=acquired,
                    attribution="National Laboratory of the Rockies, 2025 Electricity Annual Technology Baseline (ATB), v2.0.0; selection by icerx",
                    license_url=LICENSE,
                    note="Model estimates/projections, not observations or vendor quotes. Source raw Parquet data; 2023 USD. License recorded by DOE Data.gov catalog.",
                ),
                records=tuple(records),
                transformation="Select representative utility PV Class 5 tracking (30-year), land wind Class 4 tech 1 (30-year), offshore wind Class 3 fixed-bottom (30-year), and utility lithium-ion 4-hour BESS (20-year); exact R&D case and three advancement scenarios for 2025, 2030, 2040, 2050; omit missing values. Preserve provider units and source metric key. Source Double values converted to decimal strings without additional modeled precision.",
            )
        )


@lru_cache(maxsize=1)
def reference() -> ATBReference:
    doc = ATBReference.model_validate_json(
        files("icerx_renewable.assets").joinpath("atb-reference.json").read_bytes()
    )
    if doc.source.source_url != SOURCE_URL or doc.source.mode != "bundled-snapshot" or not doc.source.sha256:
        raise ValueError("Unexpected bundled ATB source identity")
    return _validate(doc)
