"""Typed, source-attributed V3 research contracts; legacy V1 stays separate."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

T = TypeVar("T")
Nonnegative = Annotated[Decimal, Field(ge=0)]
Percentage = Annotated[Decimal, Field(ge=0, le=100)]
Year = Annotated[int, Field(ge=1900, le=2100)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class SourceArtifact(StrictModel):
    provider: str
    dataset_id: str
    mode: Literal["live", "cache-fresh", "cache-stale", "offline-cache", "bundled-snapshot", "local-snapshot"]
    source_url: str
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    bytes: int | None = Field(default=None, gt=0)
    retrieved_utc: AwareDatetime | None = None
    last_modified: str | None = None
    etag: str | None = None
    attribution: str | None = None
    license_url: str | None = None
    note: str | None = None


class Technology(StrictModel):
    generation_twh: Nonnegative | None = None
    generation_share_pct: Percentage | None = None
    generation_yoy_change_pct: Decimal | None = None
    net_summer_capacity_gw: Nonnegative | None = None
    net_summer_capacity_change_gw: Decimal | None = None
    capacity_gw: Nonnegative | None = None
    capacity_change_gw: Decimal | None = None
    generation_change_twh: Decimal | None = None


class Observation(StrictModel):
    year: Year
    total_generation_twh: Nonnegative | None = None
    wind_and_solar_generation_share_pct: Percentage | None = None
    solar: Technology
    wind: Technology
    bess_power_gw: Nonnegative | None = None
    bess_energy_gwh: Nonnegative | None = None
    total_emissions_mtco2e: Nonnegative | None = None
    emissions_intensity_gco2e_per_kwh: Nonnegative | None = None
    electricity_demand_twh: Nonnegative | None = None

    @model_validator(mode="after")
    def generation_consistency(self) -> Observation:
        if self.total_generation_twh is not None:
            parts = (self.wind.generation_twh, self.solar.generation_twh)
            if all(x is not None for x in parts):
                # Ember source rounded aggregate observations to 0.001 TWh.
                # Some tiny markets have rounded components slightly above total.
                if sum((x for x in parts if x is not None), Decimal(0)) > self.total_generation_twh + Decimal(
                    "0.002"
                ):
                    raise ValueError("Wind + solar generation exceeds the reported total")
        return self


class ProvenanceEnvelope(StrictModel, Generic[T]):
    kind: Literal["observed", "comparison", "scenario", "audit"]
    region: str
    scope: str
    methodology_note: str
    warnings: tuple[str, ...] = ()
    sources: tuple[SourceArtifact, ...] = ()
    data: T


def envelope(
    kind: Literal["observed", "comparison", "scenario", "audit"],
    *,
    region: str,
    scope: str,
    methodology_note: str,
    data: dict[str, Any],
    sources: list[SourceArtifact] | tuple[SourceArtifact, ...] = (),
    warnings: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Pydantic preserves Decimal as JSON strings, rejects non-finite model fields."""
    return ProvenanceEnvelope[dict[str, Any]](
        kind=kind,
        region=region,
        scope=scope,
        methodology_note=methodology_note,
        data=data,
        sources=tuple(sources),
        warnings=tuple(warnings),
    ).model_dump(mode="json")


def parse_timestamp(value: str) -> datetime:
    """Require an explicit timezone when marking a user-provided acquisition."""
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("Acquisition timestamp must include a timezone")
    return timestamp
