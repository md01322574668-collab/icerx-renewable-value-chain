"""Optional analytics tests, synthetic fixtures explicitly local to tests."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from icerx_renewable.storage.duckdb_store import summarize_observations

pytest.importorskip("duckdb")


def fixture_envelope(region: str = "US", scope: str = "utility scale") -> dict[str, Any]:
    return {
        "kind": "observed",
        "region": region,
        "scope": scope,
        "methodology_note": "Synthetic test fixture only",
        "warnings": [],
        "sources": [
            {
                "provider": "test-fixture",
                "dataset_id": "sample",
                "mode": "local-snapshot",
                "source_url": "https://example.org/synthetic-fixture",
                "sha256": "0" * 64,
            }
        ],
        "data": {
            "observations": [
                {
                    "year": 2024,
                    "wind": {"generation_twh": "10.10000001"},
                    "solar": {"generation_twh": "20.00000000"},
                    "total_generation_twh": "100",
                    "total_emissions_mtco2e": "4",
                },
                {
                    "year": 2025,
                    "wind": {"generation_twh": "0"},
                    "solar": {"generation_twh": None},
                    "total_generation_twh": "100",
                    "total_emissions_mtco2e": None,
                },
            ]
        },
    }


def test_decimal_and_missing_coverage() -> None:
    x = summarize_observations(fixture_envelope())
    g = x["data"]["groups"][0]
    assert g["observed_year_count"] == 2
    assert g["wind_generation_twh_sum"] == "10.10000001"
    assert g["wind_reported_years"] == 2  # A reported zero is not missing.
    assert g["solar_generation_twh_sum"] == "20.00000000"
    assert g["solar_reported_years"] == 1
    assert g["total_generation_twh_sum"] == "200.00000000"
    assert g["matched_generation_years"] == 1
    assert g["matched_total_generation_twh"] == "100.00000000"
    assert g["weighted_wind_solar_generation_share_pct"] == "30.10000001"
    assert g["emissions_reported_years"] == 1
    assert x["data"]["source_editions"][g["source_metadata_sha256"]][0]["sha256"] == "0" * 64


def test_no_cross_scope_or_edition_pooling() -> None:
    a, b, c = fixture_envelope(), fixture_envelope(scope="all sectors"), fixture_envelope()
    c["sources"][0]["sha256"] = "1" * 64
    x = summarize_observations([a, b, c], from_year=2024, to_year=2024)
    assert len(x["data"]["groups"]) == 3
    assert all(g["observed_year_count"] == 1 for g in x["data"]["groups"])
    assert x["scope"] == "separate declared scopes"
    assert len(x["data"]["source_editions"]) == 2


def test_duplicate_observation_rejected() -> None:
    source = fixture_envelope()
    with pytest.raises(ValueError, match="Duplicate"):
        summarize_observations([source, deepcopy(source)])


def test_missing_pair_is_null_not_zero() -> None:
    x = summarize_observations(fixture_envelope(), from_year=2025, to_year=2025)
    g = x["data"]["groups"][0]
    assert g["wind_generation_twh_sum"] == "0.00000000"
    assert g["solar_generation_twh_sum"] is None
    assert g["matched_generation_years"] == 0
    assert g["weighted_wind_solar_generation_share_pct"] is None
    assert g["total_electricity_emissions_mtco2e_sum"] is None


@pytest.mark.parametrize(
    "url", ["https://u:p@example.org/path", "http://example.org", "https://example.org?api_key=test"]
)
def test_credential_or_downgraded_source_rejected(url: str) -> None:
    data = fixture_envelope()
    data["sources"][0]["source_url"] = url
    with pytest.raises(ValueError, match="HTTPS|Credential"):
        summarize_observations(data)


def test_scenario_and_rounded_or_out_of_range_values_rejected() -> None:
    source = fixture_envelope()
    source["kind"] = "scenario"
    with pytest.raises(ValueError, match="observed"):
        summarize_observations(source)
    source = fixture_envelope()
    source["data"]["observations"][0]["wind"]["generation_twh"] = "10.100000001"
    with pytest.raises(ValueError, match="eight fractional"):
        summarize_observations(source)
    with pytest.raises(ValueError, match="No observation"):
        summarize_observations(fixture_envelope(), from_year=1999, to_year=1999)


def test_actual_ember_reference_retains_raw_source_fingerprint() -> None:
    from icerx_renewable.adapters.ember import reference

    ref = reference()
    docs = []
    for region in ("US", "CN"):
        docs.append(
            {
                "kind": "observed",
                "region": region,
                "scope": "all sectors",
                "methodology_note": "Ember normalized dataset",
                "warnings": [],
                "sources": [ref.source.model_dump(mode="json")],
                "data": {
                    "observations": [r.model_dump(mode="json") for r in ref.regions[region].observations]
                },
            }
        )
    result = summarize_observations(docs, from_year=2024, to_year=2025)
    assert result["region"] == "MULTIPLE"
    assert len(result["data"]["groups"]) == 2
    assert all(group["matched_generation_years"] == 2 for group in result["data"]["groups"])
    assert result["sources"][0]["sha256"] == ref.source.sha256
