import argparse
import csv
import io
import json
from decimal import InvalidOperation

from icerx_renewable.compat.domain import Comparison, Report, select
from icerx_renewable.compat.domain import analyze as analyze  # Existing parser import retained.
from icerx_renewable.compat.reference import reference
from icerx_renewable.services.eia_service import DataUnavailable, build_service


def csv_export(report: Report) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "year",
            "solar_capacity_gw",
            "solar_generation_twh",
            "solar_generation_share_pct",
            "wind_capacity_gw",
            "wind_generation_twh",
            "wind_generation_share_pct",
            "total_generation_twh",
            "wind_solar_generation_share_pct",
            "data_status",
            "retrieved_utc",
            "eia_generation_source",
            "eia_capacity_source",
        ]
    )
    gen, cap = report.sources.generation, report.sources.capacity
    when = report.delivery.fetched_utc
    for r in report.observations:
        writer.writerow(
            [
                r.year,
                r.solar.net_summer_capacity_gw,
                r.solar.generation_twh,
                r.solar.generation_share_pct,
                r.wind.net_summer_capacity_gw,
                r.wind.generation_twh,
                r.wind.generation_share_pct,
                r.total_generation_twh,
                r.wind_and_solar_generation_share_pct,
                report.delivery.status,
                when.isoformat() if when else "",
                gen.source_url or gen.expected_source_url,
                cap.source_url or cap.expected_source_url,
            ]
        )
    return output.getvalue()


def comparison_csv(report: Comparison) -> str:
    """Serialize one year-to-year comparison as one CSV record."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    keys = (
        "net_summer_capacity_change_gw",
        "generation_change_twh",
        "generation_change_pct",
        "generation_share_change_pp",
    )
    writer.writerow(
        [
            "from_year",
            "to_year",
            *(f"{tech}_{key}" for tech in ("solar", "wind") for key in keys),
            "wind_and_solar_share_change_pp",
            "data_status",
            "retrieved_utc",
            "eia_generation_source",
            "eia_capacity_source",
        ]
    )
    gen, cap = report.sources.generation, report.sources.capacity
    when = report.delivery.fetched_utc
    writer.writerow(
        [
            report.from_year,
            report.to_year,
            *(getattr(tech, key) for tech in (report.solar, report.wind) for key in keys),
            report.wind_and_solar_share_change_pp,
            report.delivery.status,
            when.isoformat() if when else "",
            gen.source_url or gen.expected_source_url,
            cap.source_url or cap.expected_source_url,
        ]
    )
    return output.getvalue()


def markdown(report: Report) -> str:
    d = report.delivery
    lines = [
        "# U.S. utility-scale wind and solar build-out",
        "",
        f"Data status: **{d.status}**. Latest covered year: **{d.latest_observation_year}**.",
        "",
        "Capacity is net summer capability (GW); generation is calendar-year net output (TWh).",
        "",
        "| Year | Solar GW | Solar TWh | Wind GW | Wind TWh | Wind+solar share |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in report.observations:
        s, w = r.solar, r.wind
        lines.append(
            f"| {r.year} | {s.net_summer_capacity_gw:.3f} | {s.generation_twh:.3f} | "
            f"{w.net_summer_capacity_gw:.3f} | {w.generation_twh:.3f} | "
            f"{r.wind_and_solar_generation_share_pct:.3f}% |"
        )
    if d.warning:
        lines.extend(["", d.warning])
    lines.extend(
        [
            "",
            "## Sources",
            f"- [Generation]({report.sources.generation.source_url or report.sources.generation.expected_source_url})",
            f"- [Capacity]({report.sources.capacity.source_url or report.sources.capacity.expected_source_url})",
        ]
    )
    if d.fetched_utc:
        lines.append(f"- Retrieved: {d.fetched_utc.isoformat()}")
    return "\n".join(lines)


def comparison_markdown(report: Comparison) -> str:
    d = report.delivery
    lines = [
        f"# Build-out comparison: {report.from_year} → {report.to_year}",
        "",
        f"Data status: **{d.status}**.",
        "",
        f"- Solar: {report.solar.net_summer_capacity_change_gw:+.3f} GW capacity; "
        f"{report.solar.generation_change_twh:+.3f} TWh output.",
        f"- Wind: {report.wind.net_summer_capacity_change_gw:+.3f} GW capacity; "
        f"{report.wind.generation_change_twh:+.3f} TWh output.",
        f"- Wind and solar combined: {report.wind_and_solar_share_change_pp:+.3f} percentage points of generation share.",
    ]
    if d.warning:
        lines.append(d.warning)
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description="Analyze U.S. wind and solar build-out using public EIA data")
    period = p.add_mutually_exclusive_group()
    period.add_argument("--years", type=int, default=None, help="number of most recent joined years")
    period.add_argument("--year", type=int, help="one specific EIA annual report year")
    period.add_argument(
        "--compare", type=int, nargs=2, metavar=("FROM", "TO"), help="compare two available years"
    )
    p.add_argument("--from-year", type=int, help="minimum year for a date-range report")
    p.add_argument("--to-year", type=int, help="maximum year for a date-range report")
    p.add_argument("--generation-snapshot")
    p.add_argument("--capacity-snapshot")
    p.add_argument("--cache-dir")
    network = p.add_mutually_exclusive_group()
    network.add_argument("--offline", action="store_true")
    network.add_argument("--refresh", action="store_true", help="force an explicit live refresh")
    network.add_argument("--live", action="store_true", help="online source; use validated cache if fresh")
    network.add_argument("--reference", action="store_true", help="use the bundled reference (default)")

    output = p.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--csv", action="store_true")
    a = p.parse_args()
    if a.years is not None and not 1 <= a.years <= 80:
        p.error("--years must be 1–80")
    if (a.from_year is not None or a.to_year is not None) and (
        a.year is not None or a.compare is not None or a.years is not None
    ):
        p.error("date bounds cannot be combined with a preset period or comparison")
    if bool(a.generation_snapshot) != bool(a.capacity_snapshot):
        p.error("provide both snapshots")
    if a.generation_snapshot and (a.offline or a.refresh or a.live or a.reference):
        p.error("snapshots cannot be combined with a data mode")
    opts = dict(
        offline=a.offline,
        refresh=a.refresh,
        generation_path=a.generation_snapshot,
        capacity_path=a.capacity_snapshot,
    )

    def bundled() -> Report | Comparison:
        ref = reference()
        if a.compare:
            return ref.comparison(*a.compare)
        return Report(
            sources=ref.dataset.sources,
            observations=select(
                ref.dataset, years=a.years or 5, start=a.from_year, end=a.to_year, selected=a.year
            ),
            delivery=ref.delivery(),
        )

    def current() -> Report | Comparison:
        svc = build_service(a.cache_dir)
        if a.compare:
            return svc.comparison(*a.compare, **opts)
        return svc.observations(years=a.years or 5, start=a.from_year, end=a.to_year, selected=a.year, **opts)

    try:
        if a.generation_snapshot or a.live or a.refresh:
            result = current()
        elif a.offline:
            # The explicit legacy offline mode retains cache-first behavior,
            # while a first-run without any cache can use the packaged edition.
            try:
                result = current()
            except DataUnavailable:
                result = bundled()
        else:
            result = bundled()
    except (DataUnavailable, ValueError, InvalidOperation) as e:
        p.exit(2, f"Renewable data unavailable: {e}\n")
    if a.json:
        print(json.dumps(result.model_dump(mode="json"), indent=2, allow_nan=False))
    elif a.csv:
        print(comparison_csv(result) if isinstance(result, Comparison) else csv_export(result), end="")
    else:
        print(comparison_markdown(result) if isinstance(result, Comparison) else markdown(result))


if __name__ == "__main__":
    main()
