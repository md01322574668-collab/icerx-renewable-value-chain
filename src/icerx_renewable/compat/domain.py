import csv
import io
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

GEN_SERIES = {"wind": "WYETPUS", "solar": "SOETPUS", "total": "ELETPUS"}
CAP_SERIES = {"wind": "WYGBPUS", "solar": "SOGBPUS"}
Nonnegative = Annotated[float, Field(ge=0)]
Percent = Annotated[float, Field(ge=0, le=100)]
Year = Annotated[int, Field(ge=1949, le=2100)]


class LimitModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(LimitModel):
    mode: Literal["live download", "local snapshot"]
    source_url: str | None = None
    expected_source_url: str | None = None
    downloaded_utc: AwareDatetime | None = None
    last_modified: str | None = None


class Provenance(LimitModel):
    generation: Source
    capacity: Source


class Technology(LimitModel):
    generation_twh: Nonnegative
    generation_share_pct: Percent
    generation_yoy_change_pct: float | None
    net_summer_capacity_gw: Nonnegative
    net_summer_capacity_change_gw: float | None


class Observation(LimitModel):
    year: Year
    total_generation_twh: Nonnegative
    wind_and_solar_generation_share_pct: Percent
    solar: Technology
    wind: Technology


class Dataset(LimitModel):
    sources: Provenance
    observations: list[Observation] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def sorted_unique(self) -> Self:
        years = [row.year for row in self.observations]
        if years != sorted(set(years)):
            raise ValueError("Dataset years must be strictly increasing")
        return self


class Delivery(LimitModel):
    status: Literal["live", "cache-fresh", "cache-stale", "offline-cache", "snapshot"]
    fetched_utc: AwareDatetime | None
    age_seconds: Nonnegative | None
    latest_observation_year: Year
    warning: str | None = None


class Report(Dataset):
    region: Literal["United States"] = "United States"
    scope: Literal["utility scale"] = "utility scale"
    delivery: Delivery


class Difference(LimitModel):
    generation_change_twh: float
    generation_change_pct: float | None
    generation_share_change_pp: float
    net_summer_capacity_change_gw: float


class Comparison(LimitModel):
    from_year: Year
    to_year: Year
    wind: Difference
    solar: Difference
    wind_and_solar_share_change_pp: float
    region: Literal["United States"] = "United States"
    scope: Literal["utility scale"] = "utility scale"
    sources: Provenance
    delivery: Delivery


class QueryError(ValueError):
    pass


def select(
    dataset: Dataset,
    *,
    years: int = 5,
    start: int | None = None,
    end: int | None = None,
    selected: int | None = None,
) -> list[Observation]:
    available = dataset.observations
    earliest, latest = available[0].year, available[-1].year
    if selected is not None:
        result = [row for row in available if row.year == selected]
        if not result:
            raise QueryError(f"No observation for {selected}; available interval is {earliest}–{latest}")
        return result
    if start is not None and end is not None and end < start:
        raise QueryError("end year must not precede start year")
    if start is not None or end is not None:
        result = [
            row
            for row in available
            if (start is None or row.year >= start) and (end is None or row.year <= end)
        ]
        if not result:
            raise QueryError(f"No result in requested range; available interval is {earliest}–{latest}")
        return result
    if not 1 <= years <= 80:
        raise QueryError("years must be between 1 and 80")
    return available[-years:]


def compare_years(dataset: Dataset, delivery: Delivery, start: int, end: int) -> Comparison:
    if end <= start:
        raise QueryError("to year must be later than from year")
    older = select(dataset, selected=start)[0]
    newer = select(dataset, selected=end)[0]

    def change(key: str) -> Difference:
        a, b = getattr(older, key), getattr(newer, key)
        return Difference(
            generation_change_twh=round(b.generation_twh - a.generation_twh, 3),
            generation_change_pct=round(100 * (b.generation_twh / a.generation_twh - 1), 3)
            if a.generation_twh
            else None,
            generation_share_change_pp=round(b.generation_share_pct - a.generation_share_pct, 3),
            net_summer_capacity_change_gw=round(b.net_summer_capacity_gw - a.net_summer_capacity_gw, 3),
        )

    return Comparison(
        from_year=start,
        to_year=end,
        wind=change("wind"),
        solar=change("solar"),
        wind_and_solar_share_change_pp=round(
            newer.wind_and_solar_generation_share_pct - older.wind_and_solar_generation_share_pct, 3
        ),
        sources=dataset.sources,
        delivery=delivery,
    )


def annual_records(data: bytes, codes: dict[str, str], unit: str) -> dict[int, dict[str, Decimal]]:
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    required = {"MSN", "YYYYMM", "Value", "Unit"}
    if not required.issubset(rows.fieldnames or []):
        raise ValueError("EIA CSV missing MSN, YYYYMM, Value or Unit")
    reverse = {v: k for k, v in codes.items()}
    series: dict[int, dict[str, Decimal]] = {}
    for row in rows:
        stamp = row["YYYYMM"] or ""
        code = row["MSN"]
        if (
            code not in reverse
            or len(stamp) != 6
            or not stamp.isascii()
            or not stamp.isdecimal()
            or not stamp.endswith("13")
        ):
            continue
        if row["Unit"] != unit:
            raise ValueError(f"Unexpected EIA unit for {code}: {row['Unit']!r}")
        raw = (row["Value"] or "").strip()
        if raw in {"", "NA", "Not Available", "--", "W", "NM"}:
            continue
        try:
            value = Decimal(raw)
        except InvalidOperation as e:
            raise ValueError(f"Unrecognized EIA value for {code}: {raw!r}") from e
        if not value.is_finite() or value < 0 or value > 10**10:
            raise ValueError(f"Invalid EIA value for {code}: {raw!r}")
        year = int(stamp[:4])
        key = reverse[code]
        record = series.setdefault(year, {})
        if key in record:
            raise ValueError(f"Duplicate annual record for {code}, {year}")
        record[key] = value
    return series


def rounded(value: Decimal) -> float:
    # Retain sub-display precision in the cached observations for comparisons.
    return float(round(value, 6))


def analyze(
    generation: bytes, capacity: bytes, *, years: int = 5, selected: int | None = None
) -> list[dict[str, Any]]:
    gen = annual_records(generation, GEN_SERIES, "Million Kilowatthours")
    cap = annual_records(capacity, CAP_SERIES, "Million Kilowatts")
    valid = sorted(
        y
        for y in gen.keys() & cap.keys()
        if GEN_SERIES.keys() <= gen[y].keys() and CAP_SERIES.keys() <= cap[y].keys() and gen[y]["total"] > 0
    )
    if not valid:
        raise ValueError("No complete joined annual EIA observations")
    if selected is not None and selected not in valid:
        raise ValueError(f"No complete joined observation for {selected}; latest available: {valid[-1]}")
    result = []
    for year in [selected] if selected is not None else valid[-years:]:
        total, w_solar, w_wind = (gen[year][k] for k in ("total", "solar", "wind"))
        if w_solar + w_wind > total:
            raise ValueError(f"Combined generation exceeds total in {year}")
        row: dict[str, Any] = {
            "year": year,
            "total_generation_twh": rounded(total / 1000),
            "wind_and_solar_generation_share_pct": rounded(100 * (w_solar + w_wind) / total),
        }
        for tech in ("solar", "wind"):
            current = gen[year][tech]
            prior = gen.get(year - 1, {}).get(tech)
            summer = cap[year][tech]
            prior_summer = cap.get(year - 1, {}).get(tech)
            row[tech] = {
                "generation_twh": rounded(current / 1000),
                "generation_share_pct": rounded(100 * current / total),
                "generation_yoy_change_pct": rounded(100 * (current / prior - 1)) if prior else None,
                "net_summer_capacity_gw": rounded(summer),
                "net_summer_capacity_change_gw": rounded(summer - prior_summer)
                if prior_summer is not None
                else None,
            }
        result.append(row)
    return result
