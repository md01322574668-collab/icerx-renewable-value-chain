"""A deterministic capacity-to-energy sensitivity, not historical data."""

from argparse import ArgumentParser
from calendar import isleap
from decimal import Decimal, localcontext

from pydantic import Field, ValidationError

from icerx_renewable.compat.domain import LimitModel


class PlanningInputs(LimitModel):
    year: int = Field(ge=1949, le=2100)
    wind_gw: Decimal = Field(ge=0, le=10000, max_digits=9, decimal_places=4)
    solar_gw: Decimal = Field(ge=0, le=10000, max_digits=9, decimal_places=4)
    wind_factor_pct: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)
    solar_factor_pct: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)


class PlanningResult(LimitModel):
    basis: str = "hypothetical operator inputs; not historical data or a forecast"
    method: str = "GW × calendar-year hours × capacity factor (%) ÷ 100,000 = TWh"
    calendar_hours: int
    wind_twh: Decimal
    solar_twh: Decimal
    total_twh: Decimal
    inputs: PlanningInputs


def calculate(inputs: PlanningInputs) -> PlanningResult:
    hours = 8784 if isleap(inputs.year) else 8760
    with localcontext() as ctx:
        ctx.prec = 28
        wind = inputs.wind_gw * hours * inputs.wind_factor_pct / 100_000
        solar = inputs.solar_gw * hours * inputs.solar_factor_pct / 100_000
        return PlanningResult(
            calendar_hours=hours, wind_twh=wind, solar_twh=solar, total_twh=wind + solar, inputs=inputs
        )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True)
    for field in ("wind-gw", "solar-gw", "wind-factor-pct", "solar-factor-pct"):
        parser.add_argument("--" + field, required=True)
    try:
        inputs = PlanningInputs.model_validate(vars(parser.parse_args()))
    except ValidationError as error:
        parser.error(str(error))
    print(calculate(inputs).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
