"""Adversarial transport and concurrency regressions for the v3 foundation."""

from __future__ import annotations

import asyncio
import json
import multiprocessing
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient

from icerx_renewable.adapters.http_client import AsyncHTTPClient, assert_safe_https_url
from renewable_api import create_app
from renewable_domain import Dataset, analyze
from renewable_eia import CAP_URL, GEN_URL, EIAProvider
from renewable_service import DataUnavailable, DiskCache, RenewableService

GEN = b"""MSN,YYYYMM,Value,Unit
WYETPUS,202413,100000,Million Kilowatthours
SOETPUS,202413,120000,Million Kilowatthours
ELETPUS,202413,700000,Million Kilowatthours
WYETPUS,202513,125000,Million Kilowatthours
SOETPUS,202513,180000,Million Kilowatthours
ELETPUS,202513,1000000,Million Kilowatthours
"""
CAP = b"""MSN,YYYYMM,Value,Unit
WYGBPUS,202413,40,Million Kilowatts
SOGBPUS,202413,35,Million Kilowatts
WYGBPUS,202513,50,Million Kilowatts
SOGBPUS,202513,55,Million Kilowatts
"""
STAMP = "Mon, 21 Dec 2026 10:00:00 GMT"


def mock_dataset(now: datetime, regress: bool = False) -> Dataset:
    generation, capacity = GEN, CAP
    if regress:
        generation, capacity = (
            b"\n".join(line for line in payload.splitlines() if b"202513" not in line)
            for payload in (GEN, CAP)
        )
    return Dataset.model_validate(
        {
            "observations": analyze(generation, capacity),
            "sources": {
                "generation": {"mode": "live download", "source_url": GEN_URL, "downloaded_utc": now},
                "capacity": {"mode": "live download", "source_url": CAP_URL, "downloaded_utc": now},
            },
        }
    )


def http_client(handler, **options):
    return AsyncHTTPClient(
        allowed_hosts={"www.eia.gov"},
        transport=httpx.MockTransport(handler),
        backoff_seconds=0,
        **options,
    )


@pytest.mark.parametrize(
    "target",
    [
        "http://www.eia.gov/path",
        "https://evil.example/path",
        "https://www.eia.gov.evil.example/path",
        "https://someone@www.eia.gov/path",
        "https://@www.eia.gov/path",
        "https://www.eia.gov:8443/path",
        "https://www.eia.gov\\@evil.example/path",
        "//evil.example/path",
        " https://www.eia.gov/path",
    ],
)
def test_renewable_redirect_rejected_before_contact(target):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": target})

    with pytest.raises(ValueError):
        asyncio.run(http_client(handler).fetch(GEN_URL))
    assert calls == [GEN_URL]


def test_renewable_https_relative_redirect_and_host_normalization():
    assert_safe_https_url("HTTPS://WWW.EIA.GOV:443/path", {"www.eia.gov"})
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx.Response(302, headers={"location": "/data.csv"})
        return httpx.Response(200, content=b"x")

    result = asyncio.run(http_client(handler).fetch(GEN_URL))
    assert result.payload == b"x"
    assert result.final_url == "https://www.eia.gov/data.csv"
    assert calls == [GEN_URL, "https://www.eia.gov/data.csv"]


def test_renewable_redirect_does_not_inherit_representation_validator():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(302, headers={"location": "/different.csv"})
        return httpx.Response(200, content=b"new")

    result = asyncio.run(http_client(handler).fetch(GEN_URL, etag='"old"'))
    assert result.payload == b"new"
    assert calls[0].headers["if-none-match"] == '"old"'
    assert "if-none-match" not in calls[1].headers


def test_renewable_unsafe_initial_url_never_requested():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b"x")

    with pytest.raises(ValueError):
        asyncio.run(http_client(handler).fetch("http://www.eia.gov/x"))
    assert calls == []


def test_renewable_redirect_loop_bounded():
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        return httpx.Response(302, headers={"location": f"/{count}"})

    with pytest.raises(ValueError, match="Too many redirects"):
        asyncio.run(http_client(handler, max_redirects=2).fetch(GEN_URL))
    assert count == 3


def test_renewable_conditional_request_and_retry():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(304, headers={"ETag": '"new"'})

    result = asyncio.run(
        http_client(handler).fetch(
            GEN_URL,
            if_modified_since=STAMP,
            etag='"previous"',
        )
    )
    assert result.not_modified and result.payload is None and result.etag == '"new"'
    assert len(calls) == 2
    assert all(
        call.headers["if-modified-since"] == STAMP and call.headers["if-none-match"] == '"previous"'
        for call in calls
    )


def test_renewable_unsolicited_304_rejected():
    with pytest.raises(ValueError, match="Unsolicited 304"):
        asyncio.run(http_client(lambda _: httpx.Response(304)).fetch(GEN_URL))


def test_renewable_404_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(404)

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(http_client(handler).fetch(GEN_URL))
    assert len(calls) == 1


def test_renewable_async_total_timeout_bounds_slow_source():
    async def handler(_):
        await asyncio.sleep(5)
        return httpx.Response(200, content=b"x")

    with pytest.raises(TimeoutError):
        asyncio.run(
            http_client(
                handler,
                total_timeout=0.05,
                request_timeout=0.05,
            ).fetch(GEN_URL)
        )


def test_renewable_stream_cap_exact_boundary_and_abort():
    class Bytes(httpx.AsyncByteStream):
        def __init__(self, chunks):
            self.chunks = chunks
            self.consumed = 0
            self.closed = False

        async def __aiter__(self):
            for chunk in self.chunks:
                self.consumed += 1
                yield chunk

        async def aclose(self):
            self.closed = True

    # 8 MiB precisely accepted; one extra byte rejected before any later chunk.
    cap = 8 * 1024 * 1024
    exact = Bytes([b"x" * (cap // 2), b"x" * (cap // 2)])
    result = asyncio.run(
        http_client(
            lambda _: httpx.Response(200, stream=exact),
            max_bytes=cap,
        ).fetch(GEN_URL)
    )
    assert result.payload is not None and len(result.payload) == cap and exact.closed
    too_large = Bytes([b"x" * cap, b"x" * 65536, b"should not be consumed"])
    with pytest.raises(ValueError, match="size limit"):
        asyncio.run(
            http_client(
                lambda _: httpx.Response(200, stream=too_large),
                max_bytes=cap,
            ).fetch(GEN_URL)
        )
    assert too_large.closed
    assert too_large.consumed == 2


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Length": "9000000"},
        {"Content-Encoding": "gzip"},
    ],
)
def test_renewable_reject_oversize_declared_and_compressed(headers):
    with pytest.raises(ValueError):
        asyncio.run(
            http_client(
                lambda _: httpx.Response(200, headers=headers, content=b"x"),
                max_bytes=8 * 1024 * 1024,
            ).fetch(GEN_URL)
        )


def test_renewable_pair_double_304_revalidates_without_fabricated_acquisition(tmp_path):
    calls = []
    cache = DiskCache(tmp_path)

    def handler(request):
        url = str(request.url)
        is_gen = url == GEN_URL
        etag = '"gen-v1"' if is_gen else '"cap-v1"'
        calls.append((url, request.headers.get("if-none-match"), request.headers.get("if-modified-since")))
        if request.headers.get("if-none-match") == etag:
            return httpx.Response(304)
        return httpx.Response(
            200,
            content=GEN if is_gen else CAP,
            headers={"ETag": etag, "Last-Modified": STAMP},
        )

    async def exercise():
        svc = RenewableService(EIAProvider(transport=httpx.MockTransport(handler)), cache)
        first, _ = await svc.async_dataset()
        old = cache.read()
        second, delivery, delivered = await svc.async_dataset_with_metadata(refresh=True)
        new = cache.read()
        assert delivered == new
        assert delivered.generation_sha256 == sha256(GEN).hexdigest()
        assert delivered.capacity_sha256 == sha256(CAP).hexdigest()
        assert delivered.generation_bytes == len(GEN)
        assert delivered.capacity_bytes == len(CAP)
        assert first == second
        assert old and new and old.revision != new.revision
        assert new.fetched_utc >= old.fetched_utc
        assert new.dataset.sources.generation.downloaded_utc == old.dataset.sources.generation.downloaded_utc
        assert delivery.status == "live"
        assert new.generation_etag == '"gen-v1"' and new.capacity_etag == '"cap-v1"'

    asyncio.run(exercise())
    assert len(calls) == 4
    assert {(etag, modified) for _, etag, modified in calls[2:]} == {
        ('"gen-v1"', STAMP),
        ('"cap-v1"', STAMP),
    }


def test_renewable_pair_mixed_304_refetches_raw_unchanged_table(tmp_path):
    calls = []
    updated = False

    def handler(request):
        url = str(request.url)
        gen = url == GEN_URL
        validator = request.headers.get("if-none-match")
        calls.append((url, validator))
        if gen and validator == '"g1"':
            return httpx.Response(304, headers={"ETag": '"g1"'})
        return httpx.Response(
            200,
            headers={"ETag": ('"g1"' if gen else '"c2"' if updated else '"c1"')},
            content=GEN if gen else CAP.replace(b"202513,55,", b"202513,56,") if updated else CAP,
        )

    async def exercise():
        nonlocal updated
        svc = RenewableService(
            EIAProvider(transport=httpx.MockTransport(handler)),
            DiskCache(tmp_path),
        )
        await svc.async_dataset()
        updated = True
        dataset, _ = await svc.async_dataset(refresh=True)
        assert dataset.observations[-1].solar.net_summer_capacity_gw == 56
        assert dataset.observations[-1].solar.generation_twh == 180

    asyncio.run(exercise())
    assert len(calls) == 5
    assert calls[-1] == (GEN_URL, None)


def test_renewable_async_offline_read_singleflight_and_cancellation(tmp_path):
    now = [datetime.now(UTC)]
    initial = mock_dataset(now[0])

    async def exercise():
        class Provider:
            calls = 0
            started = asyncio.Event()
            release = asyncio.Event()

            async def async_load(self):
                self.calls += 1
                if self.calls > 1:
                    self.started.set()
                    await self.release.wait()
                return initial

        provider = Provider()
        svc = RenewableService(
            provider,
            DiskCache(tmp_path),
            fresh_seconds=60,
            max_seconds=300,
            clock=lambda: now[0],
        )
        await svc.async_dataset()
        now[0] += timedelta(seconds=61)
        first = asyncio.create_task(svc.async_dataset(refresh=True))
        await asyncio.wait_for(provider.started.wait(), 1)
        second = asyncio.create_task(svc.async_dataset(refresh=True))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        # Neither the read path nor cancellation is allowed to block/abort the shared refresh.
        cached, delivery = await asyncio.wait_for(svc.async_dataset(offline=True), 0.5)
        assert cached == initial and delivery.status == "offline-cache"
        assert not second.done()
        provider.release.set()
        assert (await second)[1].status == "live"
        assert provider.calls == 2

    asyncio.run(exercise())


def test_renewable_sync_offline_reads_during_slow_refresh(tmp_path):
    now = [datetime.now(UTC)]
    entered, release = Event(), Event()

    class SlowProvider:
        calls = 0

        def load(self):
            self.calls += 1
            if self.calls > 1:
                entered.set()
                if not release.wait(3):
                    raise OSError("test refresh never released")
            return mock_dataset(now[0])

    async def exercise():
        svc = RenewableService(
            SlowProvider(),
            DiskCache(tmp_path),
            fresh_seconds=60,
            max_seconds=300,
            clock=lambda: now[0],
        )
        await asyncio.to_thread(svc.dataset)
        now[0] += timedelta(seconds=61)
        refresh = asyncio.create_task(asyncio.to_thread(svc.dataset, refresh=True))
        try:
            assert await asyncio.to_thread(entered.wait, 1)
            _, delivery = await asyncio.wait_for(asyncio.to_thread(svc.dataset, offline=True), 0.5)
            assert delivery.status == "offline-cache"
            assert not refresh.done()
        finally:
            release.set()
            await refresh

    asyncio.run(exercise())


def test_renewable_expired_cache_cannot_be_overwritten_by_regressed_upstream(tmp_path):
    now = [datetime.now(UTC)]

    class Provider:
        regress = False

        def load(self):
            return mock_dataset(now[0], regress=self.regress)

    cache = DiskCache(tmp_path)
    provider = Provider()
    svc = RenewableService(
        provider,
        cache,
        fresh_seconds=60,
        max_seconds=300,
        clock=lambda: now[0],
    )
    svc.dataset()
    previous = cache.path.read_bytes()
    now[0] += timedelta(seconds=301)
    provider.regress = True
    with pytest.raises(DataUnavailable):
        svc.dataset(refresh=True)
    assert cache.path.read_bytes() == previous
    assert cache.read().dataset.observations[-1].year == 2025
    with pytest.raises(DataUnavailable):
        svc.dataset(offline=True)


def _refresh_process(directory, read_event, started, release, counter, output, fail):
    class Cache(DiskCache):
        def read_failure(self):
            result = super().read_failure()
            read_event.set()
            return result

    class Provider:
        def load(self):
            with counter.get_lock():
                counter.value += 1
            started.set()
            if not release.wait(10) or fail:
                raise OSError("test refresh failed")
            return mock_dataset(datetime.now(UTC))

    try:
        _, delivery = RenewableService(Provider(), Cache(directory)).dataset(refresh=True)
        output.put(delivery.status)
    except DataUnavailable:
        output.put("unavailable")
    except BaseException as error:
        output.put(type(error).__name__)


@pytest.mark.parametrize("fail", [False, True])
def test_renewable_cross_process_refresh_shares_success_or_cooldown(tmp_path, fail):
    ctx = multiprocessing.get_context("spawn")
    read_one, read_two, entered, release = (ctx.Event() for _ in range(4))
    count = ctx.Value("i", 0)
    queue = ctx.Queue()
    args = (entered, release, count, queue, fail)
    first = ctx.Process(target=_refresh_process, args=(str(tmp_path), read_one, *args))
    second = ctx.Process(target=_refresh_process, args=(str(tmp_path), read_two, *args))
    first.start()
    try:
        assert read_one.wait(10) and entered.wait(10)
        second.start()
        assert read_two.wait(10)
        # Let both processes enter cache coordination before allowing the
        # first to finish; the second already read the initial cache.
        second.join(0.1)
        assert second.is_alive()
        release.set()
        observed = sorted(queue.get(timeout=10) for _ in range(2))
        first.join(10)
        second.join(10)
        assert first.exitcode == second.exitcode == 0
        assert count.value == 1
        assert observed == (["unavailable", "unavailable"] if fail else ["cache-fresh", "live"])
    finally:
        release.set()
        for process in (first, second):
            if process.pid is not None:
                process.join(1)
                if process.is_alive():
                    process.terminate()
                    process.join(2)
        queue.close()


def test_renewable_reference_compare_routes_and_lazy_import(monkeypatch, tmp_path):
    with TestClient(create_app()) as client:
        result = client.get("/api/v1/reference/compare?from_year=2024&to_year=2025")
        assert result.status_code == 200 and result.json()["delivery"]["status"] == "snapshot"
        export = client.get("/api/v1/reference/compare.csv?from_year=2024&to_year=2025")
        assert export.status_code == 200 and export.headers["x-data-status"] == "snapshot"
        assert export.text.splitlines()[1].startswith("2024,2025,")
        assert client.get("/api/v1/reference/compare?from_year=2025&to_year=2024").status_code == 422
    monkeypatch.setenv("ICERX_RENEWABLE_TTL_SECONDS", "not an integer")
    # Neither importing the module nor CLI bundled modes may initialize the live cache.
    subprocess.run([sys.executable, "-c", "import renewable_api"], check=True)
    for args in ([], ["--reference"]):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "renewable_value_chain",
                *args,
                "--year",
                "2025",
                "--json",
                "--cache-dir",
                str(tmp_path / "unused"),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        report = json.loads(result.stdout)
        assert report["observations"][0]["year"] == 2025
        assert report["delivery"]["status"] == "snapshot"
    monkeypatch.delenv("ICERX_RENEWABLE_TTL_SECONDS")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "renewable_value_chain",
            "--offline",
            "--compare",
            "2024",
            "2025",
            "--json",
            "--cache-dir",
            str(tmp_path / "unused"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)["delivery"]["status"] == "snapshot"
    assert not (tmp_path / "unused").exists()
