"""Bridge the frozen V2 EIA package and the V3 decimal observation contract."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files
from typing import Any, Literal

from icerx_renewable.adapters.eia_mer import CAP_URL, GEN_URL
from icerx_renewable.compat.reference import reference as legacy_reference
from icerx_renewable.domain.models import Observation, SourceArtifact
from icerx_renewable.services.eia_service import build_service


@lru_cache(maxsize=1)
def reference() -> tuple[tuple[Observation, ...], tuple[SourceArtifact, ...]]:
    doc = legacy_reference()  # original URL / acquisition consistency checker
    # Read the same packaged normalized JSON as Decimal directly, not float.
    payload = json.loads(
        files("renewable_assets").joinpath("eia-reference.json").read_bytes(), parse_float=Decimal
    )
    observations = tuple(Observation.model_validate(row) for row in payload["dataset"]["observations"])
    sources = tuple(
        SourceArtifact(
            provider="us_eia_mer",
            dataset_id=table,
            mode="bundled-snapshot",
            source_url=artifact.url,
            sha256=artifact.sha256,
            bytes=artifact.bytes,
            retrieved_utc=doc.acquired_utc,
            attribution="U.S. Energy Information Administration, Monthly Energy Review",
            note="Source CSV fingerprint, not normalized JSON. U.S. utility-scale data; small-scale solar excluded.",
        )
        for table, artifact in (("T07.02A", doc.generation_input), ("T07.07A", doc.capacity_input))
    )
    return observations, sources


@lru_cache(maxsize=1)
def _current_service() -> Any:
    return build_service()


async def async_current(
    *, offline: bool = False
) -> tuple[tuple[Observation, ...], tuple[SourceArtifact, ...], list[str]]:
    ds, delivery, record = await _current_service().async_dataset_with_metadata(offline=offline)
    if delivery.status not in ("live", "cache-fresh", "cache-stale", "offline-cache"):
        raise ValueError("Unexpected EIA current delivery status")
    mode: Literal["live", "cache-fresh", "cache-stale", "offline-cache"] = delivery.status
    rows = tuple(Observation.model_validate(row.model_dump(mode="python")) for row in ds.observations)
    # Bind metadata from the exact delivery record rather than rereading a cache
    # that might have changed concurrently. Pre-V3 caches may have null fingerprints.
    sources = tuple(
        SourceArtifact(
            provider="us_eia_mer",
            dataset_id=table,
            mode=mode,
            source_url=url,
            retrieved_utc=artifact.downloaded_utc,
            last_modified=artifact.last_modified,
            sha256=getattr(record, prefix + "_sha256", None),
            bytes=getattr(record, prefix + "_bytes", None),
            etag=getattr(record, prefix + "_etag", None),
            attribution="U.S. Energy Information Administration, Monthly Energy Review",
            note="Current validated pair; raw response hashes are null when unavailable in the legacy cache. Delivery freshness is separate from observation/retrieval.",
        )
        for table, url, artifact, prefix in (
            ("T07.02A", GEN_URL, ds.sources.generation, "generation"),
            ("T07.07A", CAP_URL, ds.sources.capacity, "capacity"),
        )
    )
    return rows, sources, [delivery.warning] if delivery.warning else []


def current(
    *, offline: bool = False
) -> tuple[tuple[Observation, ...], tuple[SourceArtifact, ...], list[str]]:
    return asyncio.run(async_current(offline=offline))
