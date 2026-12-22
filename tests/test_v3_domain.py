"""Deterministic core tests, including unit and energy accounting properties."""

import json
from decimal import Decimal as D

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from icerx_renewable.adapters import ember, nrel_atb
from icerx_renewable.adapters.eia_v2 import EIAV2Provider, parse_response
from icerx_renewable.domain.scenarios import simulate
from icerx_renewable.services.observatory import compare, cost_benchmarks, value_chain


def numeric(d, key):
    v = d[key]
    assert isinstance(v, str)
    return D(v)


def near(a, b):
    assert abs(a - b) <= max(D("1e-24"), abs(b) * D("1e-24"))


@given(
    year=st.sampled_from([2023, 2024, 2000, 2100]),
    load=st.integers(1, 100_000),
    clean=st.integers(0, 100),
    share=st.integers(0, 100),
    wind_cf=st.integers(1, 100),
    solar_cf=st.integers(1, 100),
    efficiency=st.integers(1, 100),
    curtail=st.integers(0, 99),
    storage=st.integers(0, 100),
    duration=st.integers(1, 168),
)
@settings(max_examples=120, deadline=None)
def test_scenario_conserves_energy_and_units(
    year, load, clean, share, wind_cf, solar_cf, efficiency, curtail, storage, duration
):
    doc = simulate(
        year=year,
        load_mw=load,
        target_clean_pct=clean,
        solar_share_pct=share,
        wind_cf_pct=wind_cf,
        solar_cf_pct=solar_cf,
        roundtrip_efficiency_pct=efficiency,
        curtailment_pct=curtail,
        storage_share_pct=storage,
        bess_hours=duration,
    )
    assert doc["kind"] == "scenario" and doc["sources"] == []
    x = doc["data"]
    hours = D(8784 if year in (2000, 2024) else 8760)
    assert x["calendar_hours"] == int(hours)
    demand, target, gross = [
        numeric(x, key) for key in ("demand_twh", "clean_target_twh", "gross_generation_twh")
    ]
    direct, delivered, charge, storage_loss, curtailed, residual = [
        numeric(x, key)
        for key in (
            "direct_clean_twh",
            "bess_delivered_twh",
            "bess_charge_twh",
            "storage_losses_twh",
            "curtailment_twh",
            "grid_residual_twh",
        )
    ]
    assert demand == D(load) * hours / D(1_000_000)
    assert target == demand * D(clean) / 100
    near(target, direct + delivered)
    near(demand, target + residual)
    near(charge, delivered + storage_loss)
    near(gross, target + storage_loss + curtailed)
    near(curtailed, gross * D(curtail) / 100)
    near(delivered, charge * D(efficiency) / 100)
    near(numeric(x, "solar_generation_twh") + numeric(x, "wind_generation_twh"), gross)
    near(numeric(x, "solar_capacity_gw") * hours * D(solar_cf) / 100_000, numeric(x, "solar_generation_twh"))
    near(numeric(x, "wind_capacity_gw") * hours * D(wind_cf) / 100_000, numeric(x, "wind_generation_twh"))
    assert numeric(x, "bess_energy_gwh") == numeric(x, "bess_power_gw") * duration
    assert min(demand, target, gross, direct, delivered, charge, storage_loss, curtailed, residual) >= 0
    if not target:
        assert gross == 0 and numeric(x, "bess_energy_gwh") == 0
    for key in ("lcoe_usd_per_mwh", "emissions_avoided_mtco2"):
        assert x[key] is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"load_mw": 0},
        {"load_mw": "NaN"},
        {"solar_cf_pct": 0},
        {"target_clean_pct": 101},
        {"curtailment_pct": 100},
        {"bess_hours": 0},
        {"roundtrip_efficiency_pct": 0},
        {"solar_capex_low_usd_per_kw": 200},
        {"solar_capex_low_usd_per_kw": 200, "solar_capex_high_usd_per_kw": 100},
        {"displaced_grid_emissions_kgco2_per_mwh": 100},
        {"unexpected": 1},
    ],
)
def test_scenario_rejects_invalid(kwargs):
    with pytest.raises((ValueError, ValidationError)):
        simulate(**kwargs)


def test_cost_and_emissions_scenario():
    d = simulate(
        load_mw=100,
        target_clean_pct=100,
        solar_share_pct=100,
        solar_cf_pct=25,
        wind_cf_pct=40,
        storage_share_pct=0,
        bess_hours=0,
        solar_capex_low_usd_per_kw=500,
        solar_capex_high_usd_per_kw=1000,
        annual_fixed_opex_usd=0,
        variable_opex_usd_per_mwh=0,
        discount_rate_pct=0,
        asset_lifetime_years=20,
        displaced_grid_emissions_kgco2_per_mwh=500,
        renewable_emissions_kgco2_per_mwh=0,
    )["data"]
    assert numeric(d, "demand_twh") == D(".876")
    assert numeric(d, "solar_capacity_gw") == D(".4")
    assert numeric(d, "capex_low_usd") == D(200_000_000)
    assert numeric(d, "capex_high_usd") == D(400_000_000)
    near(numeric(d, "lcoe_low_usd_per_mwh"), D(10_000_000) / D(876_000))
    assert numeric(d, "emissions_avoided_mtco2") == D(".438")
    assert numeric(d, "bess_power_gw") == 0


def test_reference_and_comparison_integrity():
    doc = value_chain()
    assert doc["kind"] == "observed" and doc["scope"] == "utility-scale"
    assert len(doc["data"]["observations"]) == 20
    latest = doc["data"]["observations"][-1]
    assert latest["year"] == 2025
    assert D(latest["solar"]["net_summer_capacity_gw"]) == D("153.35")
    assert latest["solar"]["capacity_gw"] is None
    assert latest["bess_energy_gwh"] is None
    assert doc["sources"][0]["sha256"] == "f75f3e7c70c8c2b6c35b5d1cb2990e7fccb28de5347036fb2daeabc2964138f9"
    assert doc["data"]["layers"]["L1"]["benchmark"]["kind"] == "scenario"
    assert D(doc["data"]["layers"]["L2"]["pipeline_capacity_gw"]) == D("163.8419")
    assert doc["data"]["layers"]["L2"]["interconnection_queue_duration_years"] is None
    assert doc["data"]["layers"]["L2"]["under_construction_capacity_gw"] is None
    assert doc["data"]["layers"]["L2"]["planned"]["kind"] == "scenario"
    assert (
        doc["data"]["layers"]["L2"]["planned"]["sources"][0]["sha256"]
        == "d335f444d0374fa2bbe968c690f9bcebb04348c42c40febfcd3be36651c38566"
    )
    assert doc["data"]["layers"]["L2"]["status"] == "planned"
    comp = compare(from_year=2024, to_year=2025)
    assert D(comp["data"]["wind_and_solar_share_change_pp"]) == D("1.568571")
    assert D(comp["data"]["solar"]["net_summer_capacity_change_gw"]) == D("29.898")
    assert comp["data"]["solar"]["capacity_change_gw"] is None
    with pytest.raises(ValueError):
        compare(from_year=1999, to_year=2025)
    with pytest.raises(ValueError):
        compare(from_year=2025, to_year=2025)


def test_ember_and_cross_region_provenance():
    ref = ember.reference()
    assert len(ref.regions) == 23 and len(ref.regions["CN"].observations) == 26
    assert ref.source.sha256 == "130295933e12e7918c64a998b71aef07e7c139d470b1c0f520a937a1767b3f81"
    doc = value_chain("CN", 2025, 2025)
    assert doc["scope"] == "all-sectors"
    assert D(doc["data"]["observations"][0]["total_generation_twh"]) == D("10505.74")
    assert doc["data"]["observations"][0]["solar"]["net_summer_capacity_gw"] is None
    comp = compare("US", 2025, 2025, compare_region="CN")
    assert comp["kind"] == "comparison" and comp["scope"] == "all-sectors"
    assert len(comp["sources"]) == 1 and comp["sources"][0]["provider"] == "ember_global"
    assert comp["data"]["from_region"] == "US" and comp["data"]["to_region"] == "CN"
    assert comp["data"]["solar"]["net_summer_capacity_change_gw"] is None
    assert value_chain("GLOBAL", 2025, 2025)["data"]["area"] == "World"
    assert D(value_chain("GLOBAL", 2025, 2025)["data"]["observations"][0]["total_generation_twh"]) == D(
        "31984.537"
    )
    with pytest.raises(ValueError):
        compare("US", 2025, 2025, compare_region="CN", source="live")
    with pytest.raises(ValueError):
        value_chain("XX")


def test_bundled_atb_records_model_not_observed():
    doc = nrel_atb.reference()
    assert len(doc.records) == 168
    assert doc.source.sha256 == "c380220b472b7832d864afe9dd15d6c748aee0a7f58a6ffc26d89261413502b4"
    benchmark = cost_benchmarks()
    assert benchmark["kind"] == "scenario"
    row = next(
        r
        for r in benchmark["data"]["records"]
        if r["technology"] == "UtilityPV" and r["parameter"] == "CAPEX"
    )
    assert D(row["value"]) == D("1465.4923031520602") and row["currency_basis"] == "2023 USD"
    battery = next(
        r
        for r in benchmark["data"]["records"]
        if r["technology"] == "Utility-Scale Battery Storage" and r["parameter"] == "CAPEX"
    )
    assert battery["unit"] == "$/kW"
    assert not any(
        r["technology"] == "Utility-Scale Battery Storage" and r["parameter"] == "LCOE"
        for r in benchmark["data"]["records"]
    )
    with pytest.raises(ValueError):
        cost_benchmarks(2026)


def test_blank_ember_cell_is_not_zero_and_duplicate_rejected():
    header = ",".join(sorted(ember.REQUIRED))
    cols = header.split(",")
    values = {
        "Area": "China",
        "ISO 3 code": "CHN",
        "Year": "2025",
        "Area type": "Country or economy",
        "Electricity source": "Wind",
        "Generation (TWh)": "0",
        "Capacity (GW)": "",
    }
    row = ",".join(values.get(k, "") for k in cols)
    raw = (header + "\n" + row + "\n").encode()
    x = ember.parse_csv(raw)["CN"].observations[0]
    assert x.wind.generation_twh == 0 and x.wind.capacity_gw is None and x.solar.generation_twh is None
    with pytest.raises(ValueError, match="Duplicate"):
        ember.parse_csv(raw + (row + "\n").encode())


def sample_v2():
    rows = [
        {
            "period": "2025",
            "location": "US",
            "sectorid": "99",
            "fueltypeid": fuel,
            "generation-units": "thousand megawatthours",
            "generation": v,
        }
        for fuel, v in (("ALL", "4000000"), ("WND", "500000"), ("SUN", None))
    ]
    return {
        "response": {"frequency": "annual", "total": "3", "data": rows},
        "request": {"params": {"api_key": "secret"}},
    }


def test_eia_v2_units_and_secret_free_fingerprint(monkeypatch):
    doc = sample_v2()
    rows, raw = parse_response(json.dumps(doc).encode(), start=2025, end=2025)
    assert rows[0].total_generation_twh == D(4000)
    assert rows[0].wind.generation_twh == D(500)
    assert rows[0].solar.generation_twh is None
    assert rows[0].wind_and_solar_generation_share_pct is None
    assert b"secret" not in raw
    doc["request"]["params"]["api_key"] = "different"
    assert parse_response(json.dumps(doc).encode(), start=2025, end=2025)[1] == raw
    doc["response"]["data"][0]["generation-units"] = "megawatthours"
    with pytest.raises(ValueError, match="units"):
        parse_response(json.dumps(doc).encode(), start=2025, end=2025)
    monkeypatch.delenv("ICERX_EIA_API_KEY", raising=False)
    monkeypatch.delenv("EIA_API_KEY", raising=False)
    with pytest.raises(ValueError, match="requires"):
        EIAV2Provider().load()
