"""Regression gates for review V4 (public data, synthetic inputs, no model credentials)."""

import csv
import io
from decimal import Decimal
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from icerx_renewable.adapters import eia_v2, ember
from icerx_renewable.adapters.http_client import ALLOWED_HOSTS, assert_safe_https_url
from icerx_renewable.agents.analyst import verify_brief
from icerx_renewable.agents.auditor import audit
from icerx_renewable.agents.workflow import research
from icerx_renewable.api.app import create_app
from icerx_renewable.domain.sensitivity import SensitivityInputs, sample_sensitivity


def test_exact_source_allowlists() -> None:
    assert urlsplit(ember.SOURCE_URL).hostname in ALLOWED_HOSTS["ember_global"]
    assert_safe_https_url(ember.SOURCE_URL, ALLOWED_HOSTS["ember_global"])
    assert_safe_https_url(eia_v2.SOURCE_URL, ALLOWED_HOSTS["us_eia_v2"])
    with pytest.raises(ValueError, match="unexpected"):
        assert_safe_https_url(
            "https://files.ember-energy.org.attacker.example/data.csv", ALLOWED_HOSTS["ember_global"]
        )


@pytest.mark.asyncio
async def test_async_eia_key_never_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    from icerx_renewable.adapters.http_client import AsyncHTTPClient

    visited = []

    async def handler(request: httpx.Request) -> httpx.Response:
        visited.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://api.eia.gov/other"})

    original = AsyncHTTPClient
    monkeypatch.setattr(
        eia_v2, "AsyncHTTPClient", lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler))
    )
    with pytest.raises(RuntimeError, match="unavailable") as error:
        await eia_v2.EIAV2Provider().async_load(start=2025, end=2025, api_key="TESTKEYONLY")
    assert visited == ["api.eia.gov"]
    assert "TESTKEYONLY" not in str(error.value)


@pytest.mark.parametrize(
    ("claim", "verdict"),
    [
        ("China generated over 1800 TWh from wind and solar in 2024", "VERIFIED"),
        ("Global solar share exceeded 7% in 2025", "VERIFIED"),
        ("德国2025年全口径光伏发电量超过80 TWh", "VERIFIED"),
        ("India solar generation growth 2025 was over 10%", "VERIFIED"),
        ("中国2025年风电发电量超过9000 TWh", "CONTRADICTED"),
        ("2025 US utility-scale solar generation was approximately 296 TWh", "VERIFIED"),
        ("2025 Germany wind generation was over 9999 TWh", "CONTRADICTED"),
        ("China and Germany wind generation 2025 was 10 TWh", "UNVERIFIABLE"),
        ("2025 France solar generation forecast 10 TWh", "UNVERIFIABLE"),
    ],
)
def test_multiregion_claims(claim: str, verdict: str) -> None:
    result = audit(claim)
    assert result["verdict"] == verdict
    assert "<script" not in result["svg"]
    if result["actual"]:
        assert result["evidence"]["sources"]


def test_research_same_scope_multi_region() -> None:
    result = research("Compare China, US, and Germany solar generation 2020-2025")
    assert set(result["plan"]["regions"]) == {"CN", "US", "DE"}
    assert result["plan"]["years"] == list(range(2020, 2026))
    assert {row["scope"] for row in result["evidence"]} == {"all-sectors"}
    assert len({row["source_id"] for row in result["evidence"]}) == len(result["evidence"])
    assert all(row["sources"][0]["sha256"] for row in result["evidence"])
    verify_brief({"claims": result["claims"]}, result["evidence"])


def test_numeric_narrative_gate() -> None:
    evidence = [dict(source_id="E1", value="12.5", unit="GW", year=2025)]
    good = {
        "claims": [dict(source_id="E1", value="12.5", unit="GW")],
        "narrative_summary": "In 2025, the reference was 12.5 GW [E1].",
    }
    assert verify_brief(good, evidence).narrative_summary
    for bad in (
        "The reference was 15 GW [E1].",
        "The reference was 12.5 TWh [E1].",
        "The reference was 12.5 GW.",
    ):
        with pytest.raises(ValueError):
            verify_brief(good | {"narrative_summary": bad}, evidence)


def test_v4_api_csv_card_sensitivity_preserves_v1() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/reference/provenance").status_code == 200
        r = client.get("/api/v2/value-chain.csv?region=CN&source=ember&from_year=2025")
        assert r.status_code == 200
        rows = list(csv.DictReader(io.StringIO(r.text)))
        assert rows and not any(k.endswith("_json") for k in rows[0])
        assert Decimal(rows[0]["solar_generation_twh"]) == Decimal("1173.24")
        assert len(rows[0]["source_sha256"]) == 64
        comp = client.get(
            "/api/v2/compare.csv?region=CN&compare_region=DE&source=ember&from_year=2025&to_year=2025"
        )
        assert comp.status_code == 200
        assert len(list(csv.DictReader(io.StringIO(comp.text)))) > 5
        card = client.post(
            "/api/v2/audit/card.svg", json={"claim_text": "Global solar share exceeded 7% in 2025"}
        )
        assert card.status_code == 200 and card.headers["content-type"].startswith("image/svg+xml")
        assert "SHA-256" in card.text
        sense = client.post("/api/v2/sensitivity", json={"trials": 10})
        assert sense.status_code == 200 and len(sense.json()["data"]["sensitivity_rank"]) == 2


def test_sensitivity_ordering() -> None:
    data = sample_sensitivity(SensitivityInputs(trials=10))["data"]
    ranking = data["sensitivity_rank"]
    assert Decimal(str(ranking[0]["swing_gw"])) >= Decimal(str(ranking[1]["swing_gw"]))


def test_optional_model_extraction_literal_gate() -> None:
    pytest.importorskip("pydantic_ai")
    from pydantic_ai.models.test import TestModel

    claim = "2025 Germany all sectors solar output 90 TWh"
    fields = dict(
        region="DE", year=2025, metric="solar.generation_twh", value="90", unit="TWh", comparator="exact"
    )
    result = audit(claim, extraction_mode="model", extraction_model=TestModel(custom_output_args=fields))
    assert result["verdict"] == "VERIFIED", result["reason"]
    invalid = fields | {"value": "999"}
    result = audit(claim, extraction_mode="model", extraction_model=TestModel(custom_output_args=invalid))
    assert result["verdict"] == "UNVERIFIABLE"


def test_optional_analytics_endpoint_and_grid() -> None:
    pytest.importorskip("duckdb")
    with TestClient(create_app()) as client:
        data = client.post(
            "/api/v2/analytics/summary",
            json={"regions": ["US", "CN", "DE"], "from_year": 2020, "to_year": 2025},
        )
        assert data.status_code == 200, data.text
        assert len(data.json()["data"]["groups"]) == 3
        assert client.post("/api/v2/analytics/summary", json={"regions": ["CN", "CN"]}).status_code == 422
        pytest.importorskip("pypsa")
        result = client.post("/api/v2/grid/dispatch", json={})
        assert result.status_code == 200
        assert len(result.json()["data"]["hourly"]) == 24
        assert Decimal(result.json()["data"]["maximum_balance_error_mw"]) <= Decimal("0.00001")
