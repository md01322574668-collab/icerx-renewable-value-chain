import os
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_renewable import CAP, GEN

from renewable_api import create_app
from renewable_domain import Dataset, analyze
from renewable_eia import CAP_URL, GEN_URL, EIAProvider
from renewable_service import DataUnavailable, DiskCache, RenewableService


class FakeProvider:
    def __init__(self, now):
        self.now = now
        self.calls = 0
        self.fail = False
        self.regress = False

    def load(self):
        self.calls += 1
        if self.fail:
            raise OSError("fake server unavailable")
        g, c = (GEN, CAP)
        if self.regress:

            def previous_only(data):
                return b"\n".join(row for row in data.splitlines() if b"202513" not in row)

            g, c = previous_only(g), previous_only(c)
        return Dataset.model_validate(
            {
                "observations": analyze(g, c),
                "sources": {
                    "generation": {
                        "mode": "live download",
                        "source_url": GEN_URL,
                        "downloaded_utc": self.now[0],
                    },
                    "capacity": {
                        "mode": "live download",
                        "source_url": CAP_URL,
                        "downloaded_utc": self.now[0],
                    },
                },
            }
        )


@pytest.fixture
def runtime(tmp_path):
    now = [datetime(2026, 12, 20, tzinfo=UTC)]
    provider = FakeProvider(now)
    cache = DiskCache(tmp_path)
    svc = RenewableService(provider, cache, fresh_seconds=60, max_seconds=300, clock=lambda: now[0])
    return svc, provider, now, cache


def test_durable_disk_cache(runtime):
    svc, p, now, cache = runtime
    first = svc.observations()
    assert first.delivery.status == "live"
    assert cache.path.is_file()
    new = RenewableService(p, cache, fresh_seconds=60, max_seconds=300, clock=lambda: now[0])
    assert new.observations(offline=True).delivery.status == "offline-cache"
    assert new.observations().delivery.status == "cache-fresh"
    assert p.calls == 1


def test_outage_fallback_and_expiration(runtime):
    svc, p, now, cache = runtime
    svc.observations()
    p.fail = True
    now[0] += timedelta(seconds=61)
    stale = svc.observations()
    assert stale.delivery.status == "cache-stale"
    assert stale.delivery.warning
    assert stale.delivery.age_seconds == 61
    assert svc.observations().delivery.status == "cache-stale"
    assert p.calls == 2
    now[0] += timedelta(seconds=240)
    with pytest.raises(DataUnavailable):
        svc.observations(offline=True)
    with pytest.raises(DataUnavailable):
        svc.observations()


def test_regression_does_not_replace_good_cache(runtime):
    svc, p, now, cache = runtime
    svc.observations()
    before = cache.path.read_bytes()
    p.regress = True
    result = svc.observations(refresh=True)
    assert result.delivery.status == "cache-stale"
    assert result.observations[-1].year == 2025
    assert cache.path.read_bytes() == before


def test_bad_cache_offline_never_calls_upstream(runtime):
    svc, p, _, cache = runtime
    cache.path.write_text('{"bad":"val"}')
    with pytest.raises(DataUnavailable):
        svc.observations(offline=True)
    assert p.calls == 0


def test_api_fixture_filter_export_and_docs(runtime):
    svc, p, _, _ = runtime
    with TestClient(create_app(svc)) as client:
        assert client.get("/healthz").status_code == 200
        assert p.calls == 0
        assert "/api/v1/compare" in client.get("/openapi.json").json()["paths"]
        response = client.get("/api/v1/observations?from_year=2025&to_year=2025")
        assert response.status_code == 200
        result = response.json()
        assert [r["year"] for r in result["observations"]] == [2025]
        assert result["delivery"]["status"] == "live"
        assert result["observations"][0]["solar"]["generation_twh"] == 180
        csv = client.get("/api/v1/observations.csv?from_year=2025&offline=true")
        assert csv.headers["x-data-status"] == "offline-cache"
        assert csv.text.splitlines()[1].startswith("2025,55.0,180.0")


def test_api_comparison_and_errors(runtime):
    svc, p, _, _ = runtime
    with TestClient(create_app(svc)) as client:
        assert client.get("/api/v1/observations?offline=true").status_code == 503
        assert p.calls == 0
        assert client.get("/api/v1/observations?years=0").status_code == 422
        assert client.get("/api/v1/observations?from_year=2025&to_year=2024").status_code == 422
        response = client.get("/api/v1/compare?from_year=2024&to_year=2025")
        assert response.status_code == 200
        assert response.json()["solar"]["net_summer_capacity_change_gw"] == 20
        assert response.json()["solar"]["generation_change_twh"] == 60
        export = client.get("/api/v1/compare.csv?from_year=2024&to_year=2025&offline=true")
        assert export.status_code == 200
        assert export.headers["x-data-status"] == "offline-cache"
        assert export.headers["content-type"].startswith("text/csv")
        assert export.text.splitlines()[1].startswith("2024,2025,20.0,60.0")
        assert client.get("/api/v1/compare.csv?from_year=2025&to_year=2024").status_code == 422


def test_comparison_uses_precision_beyond_display(runtime):
    from renewable_domain import Delivery, compare_years

    svc, _, now, _ = runtime
    dataset, _ = svc.dataset()
    a, b = dataset.observations
    a.wind.generation_twh = 451.904357
    b.wind.generation_twh = 464.390610
    d = Delivery(status="snapshot", fetched_utc=None, age_seconds=None, latest_observation_year=b.year)
    report = compare_years(dataset, d, a.year, b.year)
    assert report.wind.generation_change_twh == 12.486


def test_dashboard_uses_fixture_and_filters(runtime):
    svc, _, _, _ = runtime
    with TestClient(create_app(svc)) as client:
        response = client.get("/?from_year=2025&to_year=2025")
        assert response.status_code == 200
        assert "<svg" in response.text and "Download selected observations" in response.text
        assert "<th scope='row'>2025</th>" in response.text
        assert "<th scope='row'>2024</th>" not in response.text
        assert client.get("/?from_year=&to_year=").status_code == 200
        assert client.get("/?from_year=not-a-year").status_code == 422


@pytest.mark.live
@pytest.mark.skipif(os.getenv("ICERX_LIVE_TEST") != "1", reason="Set ICERX_LIVE_TEST=1 to contact EIA")
def test_live_api_then_offline(tmp_path):
    svc = RenewableService(EIAProvider(), DiskCache(tmp_path))
    with TestClient(create_app(svc)) as client:
        response = client.get("/api/v1/observations?years=3")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["delivery"]["status"] == "live"
        assert len(data["observations"]) == 3
        assert data["sources"]["generation"]["source_url"] == GEN_URL
        assert 0 < data["observations"][-1]["wind_and_solar_generation_share_pct"] < 100
        offline = client.get("/api/v1/observations?years=3&offline=true").json()
        assert offline["delivery"]["status"] == "offline-cache"
        assert offline["observations"] == data["observations"]
