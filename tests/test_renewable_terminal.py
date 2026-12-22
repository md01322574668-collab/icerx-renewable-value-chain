import json
import sys
from subprocess import run

from fastapi.testclient import TestClient

from renewable_api import create_app
from renewable_reference import reference


def test_reference_is_bundled_and_matches_export_contract():
    with TestClient(create_app()) as client:
        main = client.get("/")
        assert main.status_code == 200
        assert "Bundled EIA reference" in main.text and "Planning laboratory" in main.text
        proof = client.get("/api/v1/reference/provenance").json()
        assert (proof["start_year"], proof["end_year"]) == (2006, 2025)
        assert (
            proof["generation_input"]["sha256"]
            == "f75f3e7c70c8c2b6c35b5d1cb2990e7fccb28de5347036fb2daeabc2964138f9"
        )
        assert (
            proof["capacity_input"]["sha256"]
            == "985fc21359664201aa48d2f0a4ce701254091d587488f4cddbec42970ce60507"
        )
        result = client.get("/api/v1/reference/observations?from_year=2025&to_year=2025")
        assert result.status_code == 200
        assert result.json()["observations"][0]["year"] == 2025
        assert result.json()["delivery"]["status"] == "snapshot"
        export = client.get("/api/v1/reference/observations.csv?from_year=2025")
        assert export.headers["x-data-status"] == "snapshot"
        assert export.text.splitlines()[1].startswith("2025,")
        assert client.get("/api/v1/reference/observations?from_year=2025&to_year=2024").status_code == 422
        assert len(reference().dataset.observations) == 20


def test_planning_same_cli_and_api():
    inputs = {
        "year": 2024,
        "wind_gw": "2",
        "solar_gw": "3",
        "wind_factor_pct": "50",
        "solar_factor_pct": "25",
    }
    argv = [args for key, val in inputs.items() for args in ("--" + key.replace("_", "-"), str(val))]
    actual = run(
        [sys.executable, "-m", "renewable_planning", *argv], capture_output=True, text=True, check=True
    )
    output = json.loads(actual.stdout)
    assert output["calendar_hours"] == 8784
    assert output["total_twh"] == "15.372"
    assert "not historical" in output["basis"]
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/planning", json=inputs).json() == output
        assert "15.3720" in client.get("/planning", params=inputs).text
        assert client.post("/api/v1/planning", json=dict(inputs, wind_factor_pct=101)).status_code == 422
        assert (
            client.get("/planning", params=dict(inputs, wind_gw="<script>alert(1)</script>")).status_code
            == 422
        )
        assert (
            "<script>"
            not in client.get("/planning", params=dict(inputs, wind_gw="<script>alert(1)</script>")).text
        )
