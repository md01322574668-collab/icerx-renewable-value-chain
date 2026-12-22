"""Compatible v1/v2 data service with lock-free reads and serialized refreshes."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from csv import Error as CsvError
from datetime import UTC, datetime
from decimal import InvalidOperation
from pathlib import Path
from typing import Any, Literal, Self, cast
from uuid import uuid4

import httpx
from pydantic import AwareDatetime, Field, ValidationError, model_validator

from icerx_renewable.adapters.eia_mer import CAP_URL, GEN_URL, EIAProvider, LoadedDataset, run_sync
from icerx_renewable.compat.domain import (
    Comparison,
    Dataset,
    Delivery,
    LimitModel,
    Report,
    compare_years,
    select,
)
from icerx_renewable.storage.cache import (
    CacheLockTimeout,
    CacheLockUnavailable,
    SingleFlight,
    atomic_write_text,
    refresh_lock,
)

LOGGER = logging.getLogger(__name__)
CACHE_LIMIT = 1024 * 1024
CACHE_VERSION = 1
LIVE_ERRORS = (OSError, ValueError, CsvError, InvalidOperation, httpx.HTTPError)


class DataUnavailable(RuntimeError):
    pass


class Cached(LimitModel):
    schema_version: Literal[1] = 1
    fetched_utc: AwareDatetime
    dataset: Dataset
    # Optional fields for backwards-compatible reading of pre-v3 cache files.
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    generation_etag: str | None = Field(default=None, max_length=2048)
    capacity_etag: str | None = Field(default=None, max_length=2048)
    generation_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    capacity_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    generation_bytes: int | None = Field(default=None, ge=1, le=8 * 1024 * 1024)
    capacity_bytes: int | None = Field(default=None, ge=1, le=8 * 1024 * 1024)

    @model_validator(mode="after")
    def _paired_source_metadata(self) -> Self:
        if any(
            (digest is None) != (size is None)
            for digest, size in (
                (self.generation_sha256, self.generation_bytes),
                (self.capacity_sha256, self.capacity_bytes),
            )
        ):
            raise ValueError("Raw source byte count and SHA-256 must accompany one another")
        return self


class RefreshFailure(LimitModel):
    failed_utc: AwareDatetime
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")


class DiskCache:
    def __init__(self, directory: str | Path) -> None:
        self.path = Path(directory) / "eia-annual-v1.json"
        self.failure_path = self.path.with_suffix(".failure.json")

    def read(self) -> Cached | None:
        # Atomic replacements mean no read-side network or file lock is needed.
        try:
            with self.path.open("rb") as stream:
                data = stream.read(CACHE_LIMIT + 1)
            if len(data) > CACHE_LIMIT:
                return None
            doc = Cached.model_validate_json(data)
            pair = (doc.dataset.sources.generation, doc.dataset.sources.capacity)
            if any(
                s.mode != "live download" or s.source_url != url or s.downloaded_utc is None
                for s, url in zip(pair, (GEN_URL, CAP_URL))
            ):
                return None
            if any(s.downloaded_utc is None or s.downloaded_utc > doc.fetched_utc for s in pair):
                return None
            return doc
        except FileNotFoundError:
            return None
        except (OSError, ValidationError):
            LOGGER.warning("Ignoring unreadable or malformed cache")
            return None

    def put(self, record: Cached) -> None:
        atomic_write_text(self.path, record.model_dump_json())

    def read_failure(self) -> RefreshFailure | None:
        try:
            with self.failure_path.open("rb") as stream:
                payload = stream.read(4097)
            if len(payload) > 4096:
                return None
            return RefreshFailure.model_validate_json(payload)
        except (OSError, ValidationError):
            return None

    def put_failure(self, failure: RefreshFailure) -> None:
        atomic_write_text(self.failure_path, failure.model_dump_json())

    def clear_failure(self) -> None:
        self.failure_path.unlink(missing_ok=True)


class RenewableService:
    def __init__(
        self,
        provider: Any,
        cache: DiskCache,
        *,
        fresh_seconds: int = 86400,
        max_seconds: int = 1209600,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        retry_seconds: int = 300,
    ) -> None:
        if not 0 <= fresh_seconds <= max_seconds <= 31536000 or retry_seconds < 0:
            raise ValueError("cache limits must satisfy 0 <= TTL <= max age <= 365 days")
        self.provider = provider
        self.cache = cache
        self.fresh_seconds = fresh_seconds
        self.max_seconds = max_seconds
        self.retry_seconds = retry_seconds
        self.clock = clock
        self._flights: SingleFlight[tuple[Dataset, Delivery, Cached | None]] = SingleFlight()
        self.last_failure: datetime | None = None
        self._local_failure: datetime | None = None

    @staticmethod
    def _delivery(
        record: Cached,
        now: datetime,
        status: Literal["live", "cache-fresh", "cache-stale", "offline-cache", "snapshot"],
        warning: str | None = None,
    ) -> Delivery:
        return Delivery(
            status=status,
            fetched_utc=record.fetched_utc,
            age_seconds=max(0, (now - record.fetched_utc).total_seconds()),
            latest_observation_year=record.dataset.observations[-1].year,
            warning=warning,
        )

    def _usable(self, record: Cached | None, now: datetime) -> bool:
        return record is not None and 0 <= (now - record.fetched_utc).total_seconds() <= self.max_seconds

    def _fresh(self, record: Cached | None, now: datetime) -> bool:
        return record is not None and 0 <= (now - record.fetched_utc).total_seconds() <= self.fresh_seconds

    def _cooldown(self, failure: RefreshFailure | None, now: datetime, record: Cached | None) -> bool:
        stamp = failure.failed_utc if failure else self._local_failure
        return (
            stamp is not None
            and (record is None or stamp >= record.fetched_utc)
            and 0 <= (now - stamp).total_seconds() < self.retry_seconds
        )

    def _fallback(
        self,
        record: Cached | None,
        now: datetime,
        message: str,
        cause: Exception | None = None,
    ) -> tuple[Dataset, Delivery, Cached | None]:
        if record is not None and self._usable(record, now):
            return record.dataset, self._delivery(record, now, "cache-stale", message), record
        raise DataUnavailable("Official EIA data unavailable and no usable cached dataset") from cause

    async def _load(self, old: Cached | None) -> LoadedDataset:
        # The official async provider supports conditional revalidation.
        # Existing v2 synchronous fixture providers still work via a thread.
        method = getattr(self.provider, "async_load_cached", None)
        if method is not None:
            return cast(
                LoadedDataset,
                await method(
                    old.dataset if old is not None else None,
                    generation_etag=old.generation_etag if old is not None else None,
                    capacity_etag=old.capacity_etag if old is not None else None,
                    generation_sha256=old.generation_sha256 if old is not None else None,
                    capacity_sha256=old.capacity_sha256 if old is not None else None,
                    generation_bytes=old.generation_bytes if old is not None else None,
                    capacity_bytes=old.capacity_bytes if old is not None else None,
                ),
            )
        async_method = getattr(self.provider, "async_load", None)
        if async_method is not None:
            return LoadedDataset(await async_method())
        return LoadedDataset(await asyncio.to_thread(self.provider.load))

    async def _refresh(
        self,
        initial: Cached | None,
        initial_failure: RefreshFailure | None,
        refresh: bool,
    ) -> tuple[Dataset, Delivery, Cached | None]:
        try:
            async with refresh_lock(self.cache.path):
                return await self._refresh_under_lock(initial, initial_failure, refresh)
        except CacheLockTimeout as error:
            return self._fallback(
                self.cache.read(),
                self.clock(),
                "Another EIA refresh timed out; using last known good data.",
                error,
            )
        except CacheLockUnavailable:
            # Read-only/otherwise unwritable cache directories must not force
            # a network result to be unusable. Never write without the lock.
            return await self._refresh_under_lock(
                initial,
                initial_failure,
                refresh,
                persist=False,
            )

    async def _refresh_under_lock(
        self,
        initial: Cached | None,
        initial_failure: RefreshFailure | None,
        refresh: bool,
        *,
        persist: bool = True,
    ) -> tuple[Dataset, Delivery, Cached | None]:
        now = self.clock()
        # Recheck durable state even if expired: last-known-good age is a
        # delivery eligibility rule, NOT authority to overwrite newer years.
        record = self.cache.read()
        failure = self.cache.read_failure()
        if record is not None:
            if not refresh and self._fresh(record, now):
                return record.dataset, self._delivery(record, now, "cache-fresh"), record
            if record != initial and self._usable(record, now):
                status: Literal["cache-fresh", "cache-stale"] = (
                    "cache-fresh" if self._fresh(record, now) else "cache-stale"
                )
                warning = (
                    None
                    if status == "cache-fresh"
                    else "Reused a concurrent refresh result outside fresh TTL."
                )
                return record.dataset, self._delivery(record, now, status, warning), record
        if (not refresh and self._cooldown(failure, now, record)) or (
            failure is not None and failure != initial_failure and self._cooldown(failure, now, record)
        ):
            return self._fallback(
                record,
                now,
                "EIA refresh is in cooldown; showing last known good data.",
            )
        try:
            previous = record if record is not None and record.fetched_utc <= now else None
            loaded = await self._load(previous)
            dataset = loaded.dataset
            # Re-read under the writer lock immediately before comparison:
            # even an expired newer edition guards against upstream regression.
            newest = self.cache.read()
            existing = [x for x in (record, newest) if x is not None]
            if any(dataset.observations[-1].year < x.dataset.observations[-1].year for x in existing):
                raise ValueError("Upstream response regressed to an earlier observation year")
        except LIVE_ERRORS as error:
            LOGGER.warning("Official EIA refresh failed: %s", type(error).__name__)
            now = self.clock()
            self.last_failure = now
            self._local_failure = now
            if persist:
                try:
                    self.cache.put_failure(RefreshFailure(failed_utc=now, revision=uuid4().hex))
                    self._local_failure = None
                except OSError:
                    LOGGER.warning("Unable to persist renewable refresh cooldown")
            return self._fallback(
                self.cache.read(),
                now,
                "Official EIA refresh failed; showing last known good data.",
                error,
            )
        self.last_failure = None
        self._local_failure = None
        now = self.clock()
        fresh = Cached(
            fetched_utc=now,
            dataset=dataset,
            revision=uuid4().hex,
            generation_etag=loaded.generation_etag,
            capacity_etag=loaded.capacity_etag,
            generation_sha256=loaded.generation_sha256,
            capacity_sha256=loaded.capacity_sha256,
            generation_bytes=loaded.generation_bytes,
            capacity_bytes=loaded.capacity_bytes,
        )
        warning = None
        try:
            if not persist:
                raise OSError("No cache writer lock")
            self.cache.put(fresh)
        except OSError:
            LOGGER.warning("Unable to persist renewable data cache")
            warning = "Live data were validated, but could not be saved for offline use."
        else:
            try:
                self.cache.clear_failure()
            except OSError:
                LOGGER.warning("Unable to clear renewable refresh cooldown")
        return dataset, self._delivery(fresh, now, "live", warning), fresh

    async def async_dataset_with_metadata(
        self,
        *,
        offline: bool = False,
        refresh: bool = False,
        generation_path: str | Path | None = None,
        capacity_path: str | Path | None = None,
    ) -> tuple[Dataset, Delivery, Cached | None]:
        if generation_path or capacity_path:
            if offline or refresh:
                raise ValueError("Snapshots cannot be combined with offline or refresh")
            try:
                method = getattr(self.provider, "async_load", None)
                dataset = (
                    await method(generation_path, capacity_path)
                    if method is not None
                    else await asyncio.to_thread(self.provider.load, generation_path, capacity_path)
                )
            except LIVE_ERRORS as error:
                raise DataUnavailable(f"Snapshot could not be validated: {error}") from error
            return (
                dataset,
                Delivery(
                    status="snapshot",
                    fetched_utc=None,
                    age_seconds=None,
                    latest_observation_year=dataset.observations[-1].year,
                ),
                None,
            )
        if offline and refresh:
            raise ValueError("offline and refresh are incompatible")
        now = self.clock()
        record = self.cache.read()
        if offline:
            if record is None or not self._usable(record, now):
                raise DataUnavailable("No valid offline cache within maximum age; refresh while online")
            return record.dataset, self._delivery(record, now, "offline-cache"), record
        if record is not None and not refresh and self._fresh(record, now):
            return record.dataset, self._delivery(record, now, "cache-fresh"), record
        failure = self.cache.read_failure()
        if not refresh and self._cooldown(failure, now, record):
            return self._fallback(
                record,
                now,
                "EIA refresh is in cooldown; showing last known good data.",
            )
        # One task per mode on the same loop. The writer lock and durable
        # record/failure revisions additionally coalesce cross-loop callers.
        return await self._flights.run(
            "refresh" if refresh else "normal",
            lambda: self._refresh(record, failure, refresh),
        )

    def dataset_with_metadata(self, **load_options: Any) -> tuple[Dataset, Delivery, Cached | None]:
        """Exact delivered cache record, including raw-source fingerprints.

        The v1 report format remains unchanged; this metadata is for callers
        that need source evidence without a second, race-prone cache read.
        """
        return run_sync(self.async_dataset_with_metadata(**load_options))

    async def async_dataset(self, **load_options: Any) -> tuple[Dataset, Delivery]:
        dataset, delivery, _ = await self.async_dataset_with_metadata(**load_options)
        return dataset, delivery

    def dataset(self, **load_options: Any) -> tuple[Dataset, Delivery]:
        return run_sync(self.async_dataset(**load_options))

    async def async_observations(
        self,
        *,
        years: int = 5,
        start: int | None = None,
        end: int | None = None,
        selected: int | None = None,
        **load_options: Any,
    ) -> Report:
        ds, delivery = await self.async_dataset(**load_options)
        return Report(
            sources=ds.sources,
            observations=select(ds, years=years, start=start, end=end, selected=selected),
            delivery=delivery,
        )

    def observations(self, **options: Any) -> Report:
        return run_sync(self.async_observations(**options))

    async def async_comparison(self, start: int, end: int, **load_options: Any) -> Comparison:
        ds, delivery = await self.async_dataset(**load_options)
        return compare_years(ds, delivery, start, end)

    def comparison(self, start: int, end: int, **load_options: Any) -> Comparison:
        return run_sync(self.async_comparison(start, end, **load_options))


def build_service(directory: str | Path | None = None) -> RenewableService:
    directory = directory or os.environ.get("ICERX_RENEWABLE_CACHE_DIR")
    if directory is None:
        directory = (
            Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            / "icerx"
            / "renewable"
        )
    fresh = int(os.environ.get("ICERX_RENEWABLE_TTL_SECONDS", "86400"))
    max_age = int(os.environ.get("ICERX_RENEWABLE_MAX_STALE_SECONDS", "1209600"))
    return RenewableService(EIAProvider(), DiskCache(directory), fresh_seconds=fresh, max_seconds=max_age)
