"""Legacy EIA pair adapter backed by safe asynchronous HTTP."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

import httpx

from icerx_renewable.adapters.http_client import (
    ALLOWED_HOSTS,
    AsyncHTTPClient,
    FetchResult,
)
from icerx_renewable.compat.domain import Dataset, analyze

GEN_URL = "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=T07.02A"
CAP_URL = "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=T07.07A"
LIMIT = 8 * 1024 * 1024
T = TypeVar("T")


def run_sync(coro: Coroutine[Any, Any, T]) -> T:
    """Preserve synchronous callers; async consumers use async_load directly."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # A legacy sync entry point invoked from an event-loop thread must not
    # attempt nesting asyncio.run there. Prefer the native async API instead.
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


def _snapshot(url: str, path: str | Path) -> tuple[bytes, dict[str, Any]]:
    with Path(path).open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if not 0 < len(data) <= LIMIT:
        raise ValueError("EIA response is empty or exceeds the 8 MiB input limit")
    return data, {"mode": "local snapshot", "expected_source_url": url}


def _downloaded(url: str, result: FetchResult) -> tuple[bytes, dict[str, Any]]:
    if result.payload is None or result.not_modified:
        raise ValueError("EIA response did not include a complete source representation")
    # The requested official table URL is the source identity in the v1
    # report. The HTTP adapter separately retains the verified final URL.
    return result.payload, {
        "mode": "live download",
        "source_url": url,
        "last_modified": result.last_modified,
        "downloaded_utc": datetime.now(UTC),
    }


def fetch(url: str, path: str | Path | None = None) -> tuple[bytes, dict[str, Any]]:
    """Compatibility helper; no unvalidated requests or automatic redirects."""
    if path:
        return _snapshot(url, path)
    client = AsyncHTTPClient(allowed_hosts=ALLOWED_HOSTS["us_eia_mer"], max_bytes=LIMIT)
    return _downloaded(url, run_sync(client.fetch(url)))


@dataclass(frozen=True)
class LoadedDataset:
    dataset: Dataset
    generation_etag: str | None = None
    capacity_etag: str | None = None
    generation_sha256: str | None = None
    capacity_sha256: str | None = None
    generation_bytes: int | None = None
    capacity_bytes: int | None = None


class EIAProvider:
    """Fetch and validate the two public EIA tables as one coherent pair."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.client = AsyncHTTPClient(
            allowed_hosts=ALLOWED_HOSTS["us_eia_mer"],
            max_bytes=LIMIT,
            transport=transport,
        )

    async def _pair(
        self,
        g_modified: str | None,
        g_etag: str | None,
        c_modified: str | None,
        c_etag: str | None,
    ) -> tuple[FetchResult, FetchResult]:
        pending = (
            asyncio.create_task(
                self.client.fetch(
                    GEN_URL,
                    if_modified_since=g_modified,
                    etag=g_etag,
                )
            ),
            asyncio.create_task(
                self.client.fetch(
                    CAP_URL,
                    if_modified_since=c_modified,
                    etag=c_etag,
                )
            ),
        )
        try:
            generation, capacity = await asyncio.gather(*pending)
        except BaseException:
            for request in pending:
                request.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            raise
        return generation, capacity

    async def async_load_cached(
        self,
        previous: Dataset | None,
        *,
        generation_etag: str | None = None,
        capacity_etag: str | None = None,
        generation_sha256: str | None = None,
        capacity_sha256: str | None = None,
        generation_bytes: int | None = None,
        capacity_bytes: int | None = None,
    ) -> LoadedDataset:
        """Validate the pair; retain both prior bytes' meaning only on double 304.

        The durable cache stores normalized data, not raw CSV bytes. When
        exactly one table changed, retrieve the unchanged table unconditionally
        so both raw sources are available to recalculate and validate the pair.
        """
        # Older caches did not preserve raw-source fingerprints. Upgrade
        # their provenance on the next online refresh by obtaining raw bytes
        # rather than accepting a 304 carrying no new fingerprint.
        g_verified = previous is not None and generation_sha256 is not None and generation_bytes is not None
        c_verified = previous is not None and capacity_sha256 is not None and capacity_bytes is not None
        g_modified = previous.sources.generation.last_modified if previous and g_verified else None
        c_modified = previous.sources.capacity.last_modified if previous and c_verified else None
        g_etag = generation_etag if g_verified else None
        c_etag = capacity_etag if c_verified else None
        g, c = await self._pair(g_modified, g_etag, c_modified, c_etag)
        if g.not_modified and c.not_modified:
            if previous is None:
                raise ValueError("304 pair without a validated cached dataset")
            # Preserve original source acquisition metadata; freshness of the
            # pair's conditional revalidation is recorded by the service.
            copy = previous.model_copy(deep=True)
            if g.last_modified:
                copy.sources.generation.last_modified = g.last_modified
            if c.last_modified:
                copy.sources.capacity.last_modified = c.last_modified
            return LoadedDataset(
                copy,
                g.etag or g_etag,
                c.etag or c_etag,
                generation_sha256,
                capacity_sha256,
                generation_bytes,
                capacity_bytes,
            )
        if g.not_modified:
            g = await self.client.fetch(GEN_URL)
        if c.not_modified:
            c = await self.client.fetch(CAP_URL)
        gb, gm = _downloaded(GEN_URL, g)
        cb, cm = _downloaded(CAP_URL, c)
        # Potentially costly parsing should not run on the async request loop.
        rows = await asyncio.to_thread(analyze, gb, cb, years=80)
        return LoadedDataset(
            Dataset.model_validate(
                {
                    "sources": {"generation": gm, "capacity": cm},
                    "observations": rows,
                }
            ),
            g.etag,
            c.etag,
            g.sha256,
            c.sha256,
            len(gb),
            len(cb),
        )

    async def async_load(
        self,
        generation_path: str | Path | None = None,
        capacity_path: str | Path | None = None,
    ) -> Dataset:
        if bool(generation_path) != bool(capacity_path):
            raise ValueError("Provide both snapshots to avoid mixing archived and live data")
        if generation_path and capacity_path:
            gb, gm = await asyncio.to_thread(_snapshot, GEN_URL, generation_path)
            cb, cm = await asyncio.to_thread(_snapshot, CAP_URL, capacity_path)
            rows = await asyncio.to_thread(analyze, gb, cb, years=80)
            return Dataset.model_validate(
                {
                    "sources": {"generation": gm, "capacity": cm},
                    "observations": rows,
                }
            )
        return (await self.async_load_cached(None)).dataset

    def load(
        self,
        generation_path: str | Path | None = None,
        capacity_path: str | Path | None = None,
    ) -> Dataset:
        """v2 import/call compatibility."""
        return run_sync(self.async_load(generation_path, capacity_path))
