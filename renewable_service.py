from csv import Error as CsvError
from datetime import datetime, timezone
from decimal import InvalidOperation
import logging
import os
from pathlib import Path
import tempfile
from threading import Lock
from typing import Literal

from pydantic import AwareDatetime, ValidationError

from renewable_domain import Dataset, Delivery, LimitModel, Report, compare_years, select
from renewable_eia import EIAProvider, CAP_URL, GEN_URL

LOGGER=logging.getLogger(__name__)
CACHE_LIMIT=1024*1024
CACHE_VERSION=1
LIVE_ERRORS=(OSError, ValueError, CsvError, InvalidOperation)

class DataUnavailable(RuntimeError):
    pass

class Cached(LimitModel):
    schema_version: Literal[1]=1
    fetched_utc: AwareDatetime
    dataset: Dataset

class DiskCache:
    def __init__(self,directory):
        self.path=Path(directory)/"eia-annual-v1.json"

    def read(self):
        try:
            with self.path.open("rb") as f:
                data=f.read(CACHE_LIMIT+1)
            if len(data)>CACHE_LIMIT:
                return None
            doc=Cached.model_validate_json(data)
            pair=(doc.dataset.sources.generation,doc.dataset.sources.capacity)
            if any(s.mode!="live download" or s.source_url!=url or s.downloaded_utc is None
                   for s,url in zip(pair,(GEN_URL,CAP_URL))):
                return None
            if any(s.downloaded_utc>doc.fetched_utc for s in pair):
                return None
            return doc
        except FileNotFoundError:
            return None
        except (OSError,ValidationError):
            LOGGER.warning("Ignoring unreadable or malformed cache")
            return None

    def put(self,record):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        name=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.path.parent,
                                             prefix="eia-",suffix=".tmp",delete=False) as f:
                name=f.name
                f.write(record.model_dump_json())
                f.flush()
                os.fsync(f.fileno())
            os.replace(name,self.path)
        finally:
            if name is not None and os.path.exists(name):
                os.unlink(name)

class RenewableService:
    def __init__(self,provider,cache,*,fresh_seconds=86400,max_seconds=1209600,
                 clock=lambda:datetime.now(timezone.utc),retry_seconds=300):
        if not 0<=fresh_seconds<=max_seconds<=31536000:
            raise ValueError("cache limits must satisfy 0 <= TTL <= max age <= 365 days")
        self.provider=provider
        self.cache=cache
        self.fresh_seconds=fresh_seconds
        self.max_seconds=max_seconds
        self.retry_seconds=retry_seconds
        self.clock=clock
        self.lock=Lock()
        self.last_failure=None

    @staticmethod
    def _delivery(record, now, status, warning=None):
        return Delivery(status=status,fetched_utc=record.fetched_utc,
                        age_seconds=max(0,(now-record.fetched_utc).total_seconds()),
                        latest_observation_year=record.dataset.observations[-1].year,
                        warning=warning)

    def dataset(self,*,offline=False,refresh=False,generation_path=None,capacity_path=None):
        if (generation_path or capacity_path):
            if offline or refresh:
                raise ValueError("Snapshots cannot be combined with offline or refresh")
            try:
                dataset=self.provider.load(generation_path,capacity_path)
            except LIVE_ERRORS as e:
                raise DataUnavailable(f"Snapshot could not be validated: {e}") from e
            return dataset,Delivery(status="snapshot",fetched_utc=None,age_seconds=None,
                                    latest_observation_year=dataset.observations[-1].year)
        if offline and refresh:
            raise ValueError("offline and refresh are incompatible")
        with self.lock:
            now=self.clock()
            old=self.cache.read()
            if old is not None:
                age=(now-old.fetched_utc).total_seconds()
                if age<0 or age>self.max_seconds:
                    old=None
            if offline:
                if old is None:
                    raise DataUnavailable("No valid offline cache within maximum age; refresh while online")
                return old.dataset,self._delivery(old,now,"offline-cache")
            if old is not None and not refresh and age<=self.fresh_seconds:
                return old.dataset,self._delivery(old,now,"cache-fresh")
            if (not refresh and self.last_failure is not None
                and 0<=(now-self.last_failure).total_seconds()<self.retry_seconds):
                if old is not None:
                    return old.dataset,self._delivery(old,now,"cache-stale",
                        "EIA refresh is in cooldown; showing last known good data.")
                raise DataUnavailable("Official EIA data unavailable; retry after refresh cooldown")
            try:
                dataset=self.provider.load()
                if old is not None and dataset.observations[-1].year<old.dataset.observations[-1].year:
                    raise ValueError("Upstream response regressed to an earlier observation year")
            except LIVE_ERRORS as e:
                LOGGER.warning("Official EIA refresh failed: %s",e)
                now=self.clock()
                self.last_failure=now
                # Recheck after the network call to honor the absolute cap.
                if old is not None and (now-old.fetched_utc).total_seconds()<=self.max_seconds:
                    return old.dataset,self._delivery(old,now,"cache-stale",
                        "Official EIA refresh failed; showing last known good data.")
                raise DataUnavailable("Official EIA data unavailable and no usable cached dataset") from e
            self.last_failure=None
            now=self.clock()
            record=Cached(fetched_utc=now,dataset=dataset)
            warning=None
            try:
                self.cache.put(record)
            except OSError:
                LOGGER.warning("Unable to persist renewable data cache")
                warning="Live data were validated, but could not be saved for offline use."
            return dataset,self._delivery(record,now,"live",warning)

    def observations(self,*,years=5,start=None,end=None,selected=None,**load_options):
        ds,delivery=self.dataset(**load_options)
        return Report(sources=ds.sources,observations=select(ds,years=years,start=start,end=end,
                                                             selected=selected),delivery=delivery)

    def comparison(self,start,end,**load_options):
        ds,delivery=self.dataset(**load_options)
        return compare_years(ds,delivery,start,end)

def build_service(directory=None):
    directory=directory or os.environ.get("ICERX_RENEWABLE_CACHE_DIR")
    if directory is None:
        directory=(Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")
                   /"icerx"/"renewable")
    fresh=int(os.environ.get("ICERX_RENEWABLE_TTL_SECONDS","86400"))
    max_age=int(os.environ.get("ICERX_RENEWABLE_MAX_STALE_SECONDS","1209600"))
    return RenewableService(EIAProvider(),DiskCache(directory),fresh_seconds=fresh,max_seconds=max_age)
