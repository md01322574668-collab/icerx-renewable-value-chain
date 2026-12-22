"""End-to-end API and CLI use the same evidence/scenario engine."""

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from icerx_renewable.api.app import create_app
from icerx_renewable.cli.main import app

runner = CliRunner()


def test_v3_reference_and_csv():
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/v2/value-chain", params={"region": "US", "from_year": 2025, "to_year": 2025}
        )
        assert response.status_code == 200, response.text
        doc = response.json()
        assert doc["kind"] == "observed"
        assert doc["data"]["observations"][0]["year"] == 2025
        assert doc["sources"] and doc["scope"]
        assert (
            client.get("/api/v2/value-chain.csv", params={"region": "US", "from_year": 2025}).status_code
            == 200
        )
        assert client.get("/api/v2/compare", params={"from_year": 2020, "to_year": 2025}).status_code == 200
        assert (
            client.get("/api/v1/reference/compare", params={"from_year": 2020, "to_year": 2025}).status_code
            == 200
        )
        assert client.get("/api/v2/value-chain", params={"region": "ZZ"}).status_code in (422, 503)


def test_scenario_and_cli():
    response = runner.invoke(app, ["simulate", "--load-mw", "500"])
    assert response.exit_code == 0, response.output
    assert "scenario" in response.output and "demand_twh" in response.output
    with TestClient(create_app()) as client:
        result = client.post("/api/v2/simulate/ai-datacenter", json={"load_mw": "500"})
        assert result.status_code == 200, result.text
        assert result.json()["kind"] == "scenario"
        assert client.post("/api/v2/simulate/ai-datacenter", json={"solar_cf_pct": 0}).status_code == 422
        assert client.post("/api/v2/simulate/ai-datacenter", json={"ignored": 1}).status_code == 422


def test_audit_and_research_bounds():
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v2/audit",
            json={
                "region": "US",
                "year": 2025,
                "metric": "solar.generation_twh",
                "value": "295.671",
                "unit": "TWh",
                "scope": "utility scale",
            },
        )
        assert response.status_code == 200, response.text
        assert "VERIFIED" in response.text
        assert client.post("/api/v2/audit", json={"claim_text": "x" * 3001}).status_code == 422
        assert (
            client.post("/api/v2/research", json={"question": "US annual wind output in 2025"}).status_code
            == 200
        )


def test_cli_data_no_key_and_invalid_request():
    response = runner.invoke(app, ["data", "--region", "US"])
    assert response.exit_code == 0, response.output
    assert "bundled" in response.output.lower()
    invalid = runner.invoke(app, ["data", "--region", "ZZ"])
    assert invalid.exit_code != 0
