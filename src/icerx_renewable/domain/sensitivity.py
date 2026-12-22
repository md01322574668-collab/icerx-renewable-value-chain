"""Seeded assumption sensitivity, not a forecast or calibrated uncertainty model."""

from decimal import Decimal, localcontext
from random import Random
from typing import Any

from pydantic import Field, model_validator

from .models import StrictModel, envelope
from .scenarios import ScenarioInputs, simulate

D = Decimal


class SensitivityInputs(StrictModel):
    scenario: ScenarioInputs = Field(default_factory=ScenarioInputs)
    solar_cf_low_pct: Decimal = Field(default=D(18), gt=0, le=100)
    solar_cf_high_pct: Decimal = Field(default=D(30), gt=0, le=100)
    wind_cf_low_pct: Decimal = Field(default=D(28), gt=0, le=100)
    wind_cf_high_pct: Decimal = Field(default=D(44), gt=0, le=100)
    trials: int = Field(default=200, ge=10, le=1000)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)

    @model_validator(mode="after")
    def ordered(self) -> "SensitivityInputs":
        if self.solar_cf_low_pct > self.solar_cf_high_pct or self.wind_cf_low_pct > self.wind_cf_high_pct:
            raise ValueError("Capacity factor ranges must be ordered")
        return self


def _quantile(values: list[Decimal], fraction: Decimal) -> Decimal:
    ordered = sorted(values)
    x = D(len(ordered) - 1) * fraction
    low = int(x)
    high = min(low + 1, len(ordered) - 1)
    weight = x - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def sample_sensitivity(inputs: SensitivityInputs) -> dict[str, Any]:
    """Draw independent uniform operator-specified capacity factor assumptions."""
    rng = Random(inputs.seed)
    keys = (
        "solar_capacity_gw",
        "wind_capacity_gw",
        "capex_low_usd",
        "capex_high_usd",
        "lcoe_low_usd_per_mwh",
        "lcoe_high_usd_per_mwh",
    )
    samples: dict[str, list[Decimal]] = {key: [] for key in keys}
    with localcontext() as ctx:
        ctx.prec = 28
        for _ in range(inputs.trials):
            # Decimal arithmetic, fixed seed and eight place input precision.
            solar = (
                inputs.solar_cf_low_pct
                + D(str(rng.random())) * (inputs.solar_cf_high_pct - inputs.solar_cf_low_pct)
            ).quantize(D("0.00000001"))
            wind = (
                inputs.wind_cf_low_pct
                + D(str(rng.random())) * (inputs.wind_cf_high_pct - inputs.wind_cf_low_pct)
            ).quantize(D("0.00000001"))
            if solar <= 0 or wind <= 0:
                raise ValueError("Capacity factors below supported eight-place precision")
            params = inputs.scenario.model_dump(mode="python") | {"solar_cf_pct": solar, "wind_cf_pct": wind}
            row = simulate(**params)["data"]
            for key in keys:
                if row[key] is not None:
                    samples[key].append(D(row[key]))
        bands = {
            key: {f"p{q}": _quantile(values, D(q) / 100) for q in (5, 50, 95)} if values else None
            for key, values in samples.items()
        }
    ranking = []
    for label, field, low, high, metric in (
        (
            "solar_cf_pct",
            "solar_cf_pct",
            inputs.solar_cf_low_pct,
            inputs.solar_cf_high_pct,
            "solar_capacity_gw",
        ),
        ("wind_cf_pct", "wind_cf_pct", inputs.wind_cf_low_pct, inputs.wind_cf_high_pct, "wind_capacity_gw"),
    ):
        baseline = inputs.scenario.model_dump(mode="python")
        values = [D(simulate(**(baseline | {field: value}))["data"][metric]) for value in (low, high)]
        ranking.append({"parameter": label, "metric": metric, "swing_gw": abs(values[0] - values[1])})
    ranking.sort(key=lambda row: D(str(row["swing_gw"])), reverse=True)
    return envelope(
        "scenario",
        region="HYPOTHETICAL",
        scope="annual-energy-assumption-sensitivity",
        methodology_note="Independent uniform capacity-factor draws, fixed operator ranges and seed; annual energy formulas repeated for each sample. Linear interpolated sample quantiles.",
        warnings=[
            "Assumption sensitivity, not calibrated market/weather uncertainty, forecast or reliability assessment.",
            "All omitted cost fields remain null.",
        ],
        data={
            "inputs": inputs.model_dump(mode="python"),
            "bands": bands,
            "sensitivity_rank": ranking,
            "trials": inputs.trials,
            "seed": inputs.seed,
        },
    )
