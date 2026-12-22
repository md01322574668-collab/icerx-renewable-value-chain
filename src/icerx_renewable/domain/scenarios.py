"""Annual energy accounting with explicit assumptions, not dispatch or forecasts."""

from __future__ import annotations

from calendar import isleap
from decimal import Decimal, localcontext
from typing import Annotated, Any

from pydantic import Field, model_validator

from .models import StrictModel, envelope

D = Decimal
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=15, decimal_places=8)]
PositivePercent = Annotated[Decimal, Field(gt=0, le=100, max_digits=15, decimal_places=8)]
Cost = Annotated[Decimal, Field(ge=0, le=100_000_000, max_digits=20, decimal_places=8)]


class ScenarioInputs(StrictModel):
    year: int = Field(default=2025, ge=1949, le=2100)
    load_mw: Decimal = Field(default=D(500), gt=0, le=100_000, max_digits=15, decimal_places=8)
    target_clean_pct: Percent = D(80)
    solar_share_pct: Percent = D(60)
    solar_cf_pct: PositivePercent = D(24)
    wind_cf_pct: PositivePercent = D(36)
    bess_hours: Decimal = Field(default=D(4), ge=0, le=168, max_digits=15, decimal_places=8)
    roundtrip_efficiency_pct: PositivePercent = D(85)
    curtailment_pct: Decimal = Field(default=D(0), ge=0, lt=100, max_digits=15, decimal_places=8)
    storage_share_pct: Percent = D(25)
    solar_capex_low_usd_per_kw: Cost | None = None
    solar_capex_high_usd_per_kw: Cost | None = None
    wind_capex_low_usd_per_kw: Cost | None = None
    wind_capex_high_usd_per_kw: Cost | None = None
    bess_capex_low_usd_per_kwh: Cost | None = None
    bess_capex_high_usd_per_kwh: Cost | None = None
    annual_fixed_opex_usd: Cost | None = None
    variable_opex_usd_per_mwh: Cost | None = None
    discount_rate_pct: Percent | None = None
    asset_lifetime_years: int | None = Field(default=None, ge=1, le=100)
    displaced_grid_emissions_kgco2_per_mwh: Cost | None = None
    renewable_emissions_kgco2_per_mwh: Cost | None = None

    @model_validator(mode="after")
    def validate_assumptions(self) -> ScenarioInputs:
        if self.target_clean_pct > 0 and self.storage_share_pct > 0 and self.bess_hours == 0:
            raise ValueError("Positive storage share needs positive BESS duration")
        for prefix in ("solar", "wind", "bess"):
            suffix = "kwh" if prefix == "bess" else "kw"
            low = getattr(self, f"{prefix}_capex_low_usd_per_{suffix}")
            high = getattr(self, f"{prefix}_capex_high_usd_per_{suffix}")
            if (low is None) != (high is None) or (low is not None and high is not None and low > high):
                raise ValueError(f"{prefix} capital cost requires a complete, ordered low/high pair")
        if (self.displaced_grid_emissions_kgco2_per_mwh is None) != (
            self.renewable_emissions_kgco2_per_mwh is None
        ):
            raise ValueError("Provide both emissions intensity assumptions or neither")
        if (self.discount_rate_pct is None) != (self.asset_lifetime_years is None):
            raise ValueError("Discount rate and asset lifetime must be supplied together")
        return self


def _cost_total(capacities: tuple[Decimal, ...], rates: tuple[Decimal | None, ...]) -> Decimal | None:
    # Zero capacity means this component contributes zero without a rate.
    if any(cap > 0 and rate is None for cap, rate in zip(capacities, rates)):
        return None
    return sum((cap * rate * D(1_000_000) for cap, rate in zip(capacities, rates) if rate is not None), D(0))


def simulate(**kwargs: Any) -> dict[str, Any]:
    i = ScenarioInputs.model_validate(kwargs)
    with localcontext() as ctx:
        ctx.prec = 28
        hours = D(8784 if isleap(i.year) else 8760)
        demand = i.load_mw * hours / D(1_000_000)
        target = demand * i.target_clean_pct / D(100)
        stored_delivered = target * i.storage_share_pct / D(100)
        direct = target - stored_delivered
        to_storage = stored_delivered / (i.roundtrip_efficiency_pct / D(100))
        storage_losses = to_storage - stored_delivered
        after_curtail = direct + to_storage
        gross = after_curtail / (1 - i.curtailment_pct / D(100))
        curtailment = gross - after_curtail
        solar_gross = gross * i.solar_share_pct / D(100)
        wind_gross = gross - solar_gross
        solar_gw = solar_gross * D(1000) / (hours * i.solar_cf_pct / D(100))
        wind_gw = wind_gross * D(1000) / (hours * i.wind_cf_pct / D(100))
        bess_power_gw = i.load_mw * i.target_clean_pct / D(100_000) if stored_delivered else D(0)
        bess_energy_gwh = bess_power_gw * i.bess_hours
        # BESS annual delivered energy / output-nameplate bound is a lower-bound
        # cycling indicator, not a guarantee that charging and discharging fit.
        bess_equivalent_cycles = stored_delivered * D(1000) / bess_energy_gwh if bess_energy_gwh else D(0)
        residual = demand - target
        low = _cost_total(
            (solar_gw, wind_gw, bess_energy_gwh),
            (i.solar_capex_low_usd_per_kw, i.wind_capex_low_usd_per_kw, i.bess_capex_low_usd_per_kwh),
        )
        high = _cost_total(
            (solar_gw, wind_gw, bess_energy_gwh),
            (i.solar_capex_high_usd_per_kw, i.wind_capex_high_usd_per_kw, i.bess_capex_high_usd_per_kwh),
        )
        lcoe_low = lcoe_high = crf = None
        if i.discount_rate_pct is not None and i.asset_lifetime_years is not None:
            rate = i.discount_rate_pct / D(100)
            n = i.asset_lifetime_years
            crf = D(1) / n if rate == 0 else rate * (1 + rate) ** n / ((1 + rate) ** n - 1)
            if (
                low is not None
                and high is not None
                and target
                and i.annual_fixed_opex_usd is not None
                and i.variable_opex_usd_per_mwh is not None
            ):
                # Variable OPEX per gross generated MWh; delivery denominator
                # includes the explicit annual curtailment/storage losses.
                annual_opex = i.annual_fixed_opex_usd + i.variable_opex_usd_per_mwh * gross * D(1_000_000)
                lcoe_low = (low * crf + annual_opex) / (target * D(1_000_000))
                lcoe_high = (high * crf + annual_opex) / (target * D(1_000_000))
        lcoe = (lcoe_low + lcoe_high) / 2 if lcoe_low is not None and lcoe_high is not None else None
        avoided = None
        if (
            i.displaced_grid_emissions_kgco2_per_mwh is not None
            and i.renewable_emissions_kgco2_per_mwh is not None
        ):
            # 1 TWh = 1e6 MWh; 1 Mt = 1e9 kg. Lifecycle emissions not represented
            # unless included in the two user-supplied intensity assumptions.
            avoided = (
                target * i.displaced_grid_emissions_kgco2_per_mwh
                - gross * i.renewable_emissions_kgco2_per_mwh
            ) / D(1000)
        warnings = [
            "Hypothetical annual-energy matching only. Does not certify hourly reliability, firm power, dispatch, siting, interconnection, grid imports or a viable BESS operating schedule.",
            "Storage power is a sizing convention equal to target share of load, not optimized power; duration specifies delivered-energy nameplate. Required equivalent cycles are descriptive only.",
            "CAPEX, OPEX, discount rate, lifetime and emission intensities are operator assumptions, not actual project costs or verified avoided emissions; missing assumptions remain null.",
            "LCOE (if enabled) is annualized installed cost plus stated OPEX divided by delivered target electricity. It excludes omitted grid, financing, replacements, degradation, taxes and residual power costs.",
        ]
        if bess_equivalent_cycles * i.bess_hours > hours:
            warnings.append(
                "Equivalent discharge hours exceed calendar hours. Chosen BESS parameters cannot represent annual delivered storage under even a simple output-power bound."
            )
        return envelope(
            "scenario",
            region="HYPOTHETICAL",
            scope="annual-energy-accounting",
            methodology_note="Constant user-specified load, calendar-year hours, explicit gross renewable allocation, curtailment, storage round-trip loss and residual demand; no observed data or forecast.",
            warnings=warnings,
            data={
                "inputs": i.model_dump(mode="python"),
                "assumptions": i.model_dump(mode="python"),
                "calendar_hours": int(hours),
                "demand_twh": demand,
                "clean_target_twh": target,
                "gross_generation_twh": gross,
                "solar_generation_twh": solar_gross,
                "wind_generation_twh": wind_gross,
                "solar_capacity_gw": solar_gw,
                "wind_capacity_gw": wind_gw,
                "bess_power_gw": bess_power_gw,
                "bess_energy_gwh": bess_energy_gwh,
                "bess_equivalent_cycles": bess_equivalent_cycles,
                "direct_clean_twh": direct,
                "bess_delivered_twh": stored_delivered,
                "bess_charge_twh": to_storage,
                "storage_losses_twh": storage_losses,
                "curtailment_twh": curtailment,
                "grid_residual_twh": residual,
                "capex_low_usd": low,
                "capex_high_usd": high,
                "capital_recovery_factor": crf,
                "lcoe_low_usd_per_mwh": lcoe_low,
                "lcoe_high_usd_per_mwh": lcoe_high,
                "lcoe_usd_per_mwh": lcoe,
                "emissions_avoided_mtco2": avoided,
                "units": {
                    "capacity": "GW",
                    "energy": "TWh",
                    "bess_energy": "GWh",
                    "capex": "USD",
                    "lcoe": "USD/MWh delivered target energy",
                    "emissions": "MtCO2",
                },
            },
        )
