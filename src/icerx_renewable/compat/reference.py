"""Verify and serve the bundled, dated EIA aggregate reference."""

from functools import lru_cache
from importlib.resources import files

from pydantic import AwareDatetime, Field

from icerx_renewable.adapters.eia_mer import CAP_URL, GEN_URL
from icerx_renewable.compat.domain import (
    Comparison,
    Dataset,
    Delivery,
    LimitModel,
    Report,
    compare_years,
    select,
)


class Digest(LimitModel):
    url: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    bytes: int = Field(gt=0, le=8 * 1024 * 1024)


class Reference(LimitModel):
    acquired_utc: AwareDatetime
    generation_input: Digest
    capacity_input: Digest
    dataset: Dataset

    def delivery(self) -> Delivery:
        return Delivery(
            status="snapshot",
            fetched_utc=self.acquired_utc,
            age_seconds=None,
            latest_observation_year=self.dataset.observations[-1].year,
            warning="Bundled EIA reference; fixed acquisition date, not a live refresh.",
        )

    def observations(self, *, years: int = 5, start: int | None = None, end: int | None = None) -> Report:
        return Report(
            sources=self.dataset.sources,
            observations=select(self.dataset, years=years, start=start, end=end),
            delivery=self.delivery(),
        )

    def comparison(self, start: int, end: int) -> Comparison:
        return compare_years(self.dataset, self.delivery(), start, end)


@lru_cache(maxsize=1)
def reference() -> Reference:
    ref = Reference.model_validate_json(files("renewable_assets").joinpath("eia-reference.json").read_bytes())
    for source, original, expected in (
        (ref.dataset.sources.generation, ref.generation_input, GEN_URL),
        (ref.dataset.sources.capacity, ref.capacity_input, CAP_URL),
    ):
        if (
            original.url != expected
            or source.source_url != expected
            or source.downloaded_utc != ref.acquired_utc
        ):
            raise ValueError("Bundled EIA source identity or acquisition time is inconsistent")
    return ref
