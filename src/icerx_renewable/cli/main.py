"""New CLI, alongside all legacy commands."""

from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from icerx_renewable import __version__

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="icerx Renewable — traceable observations, scenarios and claim auditing.",
)


def render(func: Callable[..., dict[str, Any]], *, as_json: bool = True, **kwargs: Any) -> None:
    try:
        result = func(**kwargs)
    except (ValueError, OSError, RuntimeError, TypeError) as exc:
        typer.echo(f"Research request unavailable: {exc}", err=True)
        raise typer.Exit(2) from exc
    if as_json:
        typer.echo(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return
    table = Table(title=f"{result.get('kind', 'research')} · {result.get('region', 'scenario')}")
    table.add_column("Field")
    table.add_column("Value")
    for k, v in result.get("data", result).items():
        table.add_row(k, json.dumps(v, ensure_ascii=False, default=str))
    Console().print(table)


@app.command()
def version() -> None:
    """Show installed version."""
    typer.echo(__version__)


@app.command()
def data(
    region: str = "US",
    from_year: int | None = None,
    to_year: int | None = None,
    source: str = "reference",
    table: bool = False,
) -> None:
    """Read a verified dated reference or explicitly selected live mode."""
    from icerx_renewable.services.observatory import value_chain

    render(
        value_chain,
        region=region.upper(),
        from_year=from_year,
        to_year=to_year,
        source=source,
        as_json=not table,
    )


@app.command("compare")
def compare_command(
    region: str = "US",
    from_year: int = 2020,
    to_year: int = 2025,
    compare_region: str | None = None,
    source: str = "reference",
    table: bool = False,
) -> None:
    from icerx_renewable.services.observatory import compare

    render(
        compare,
        region=region.upper(),
        from_year=from_year,
        to_year=to_year,
        compare_region=compare_region.upper() if compare_region else None,
        source=source,
        as_json=not table,
    )


@app.command("simulate")
def simulate_command(
    load_mw: float = 500,
    target_clean_pct: float = 80,
    solar_share_pct: float = 60,
    solar_cf_pct: float = 24,
    wind_cf_pct: float = 36,
    bess_hours: float = 4,
    year: int = 2025,
    roundtrip_efficiency_pct: float = 85,
    curtailment_pct: float = 0,
    storage_share_pct: float = 25,
    table: bool = False,
    assumptions_json: str | None = typer.Option(
        None, help="Optional cost and emissions parameter JSON object"
    ),
) -> None:
    """Run an annual-energy scenario, not an operational simulation."""
    from icerx_renewable.domain.scenarios import ScenarioInputs, simulate

    extra: dict[str, Any] = {}
    if assumptions_json is not None:
        try:
            extra = json.loads(assumptions_json)
            if not isinstance(extra, dict):
                raise ValueError("Assumptions must be a JSON object")
            allowed = set(ScenarioInputs.model_fields) - {
                "load_mw",
                "target_clean_pct",
                "solar_share_pct",
                "solar_cf_pct",
                "wind_cf_pct",
                "bess_hours",
                "year",
                "roundtrip_efficiency_pct",
                "curtailment_pct",
                "storage_share_pct",
            }
            if not set(extra) <= allowed:
                raise ValueError("Only optional cost, financing and emissions assumptions allowed")
        except (ValueError, TypeError) as exc:
            raise typer.BadParameter(str(exc)) from exc
    render(
        simulate,
        load_mw=Decimal(str(load_mw)),
        target_clean_pct=Decimal(str(target_clean_pct)),
        solar_share_pct=Decimal(str(solar_share_pct)),
        solar_cf_pct=Decimal(str(solar_cf_pct)),
        wind_cf_pct=Decimal(str(wind_cf_pct)),
        bess_hours=Decimal(str(bess_hours)),
        year=year,
        roundtrip_efficiency_pct=Decimal(str(roundtrip_efficiency_pct)),
        curtailment_pct=Decimal(str(curtailment_pct)),
        storage_share_pct=Decimal(str(storage_share_pct)),
        as_json=not table,
        **extra,
    )


@app.command("audit")
def audit_command(
    claim_text: str | None = typer.Argument(None),
    region: str | None = None,
    year: int | None = None,
    metric: str | None = None,
    value: str | None = None,
    unit: str | None = None,
    scope: str | None = None,
) -> None:
    """Audit bounded text or structured claims against the pinned evidence."""
    from icerx_renewable.agents.auditor import audit

    params: dict[str, Any] = dict(
        claim_text=claim_text, region=region, year=year, metric=metric, value=value, unit=unit, scope=scope
    )
    render(audit, **{k: v for k, v in params.items() if v is not None})


@app.command("research")
def research_command(question: str, mode: str = "deterministic") -> None:
    from icerx_renewable.agents.workflow import research

    render(research, question=question, mode=mode)


@app.command("sensitivity")
def sensitivity(trials: int = 200, seed: int = 42) -> None:
    """Repeat explicit hypothetical capacity-factor assumptions with a fixed seed."""
    from icerx_renewable.domain.sensitivity import SensitivityInputs, sample_sensitivity

    render(sample_sensitivity, inputs=SensitivityInputs(trials=trials, seed=seed))


@app.command("planned")
def planned() -> None:
    """Read source-dated nationwide planned additions/retirements, not actual builds."""
    from icerx_renewable.services.observatory import planned_capacity

    render(planned_capacity)


@app.command("costs")
def costs(year: int = 2025, scenario: str = "Moderate") -> None:
    """Read NLR ATB representative-technology scenario benchmarks."""
    from icerx_renewable.services.observatory import cost_benchmarks

    render(cost_benchmarks, year=year, scenario=scenario)


@app.command("analytics")
def analytics(
    region: str = "US", from_year: int | None = None, to_year: int | None = None, source: str = "reference"
) -> None:
    """Optional DuckDB summary of verified observations."""
    from icerx_renewable.services.observatory import value_chain
    from icerx_renewable.storage.duckdb_store import summarize_observations

    def summarize() -> dict[str, Any]:
        return summarize_observations(
            value_chain(region=region, from_year=from_year, to_year=to_year, source=source),
            from_year=from_year,
            to_year=to_year,
        )

    render(summarize)


@app.command("grid")
def grid(
    load_mw: float = 100,
    solar_capacity_mw: float = 100,
    wind_capacity_mw: float = 100,
    battery_power_mw: float = 30,
    battery_energy_mwh: float = 120,
    roundtrip_efficiency_pct: float = 85,
) -> None:
    """Optional synthetic representative-period PyPSA experiment."""
    from icerx_renewable.services.grid import SyntheticGridInputs, run_synthetic_dispatch

    inputs = SyntheticGridInputs(
        load_mw=Decimal(str(load_mw)),
        solar_capacity_mw=Decimal(str(solar_capacity_mw)),
        wind_capacity_mw=Decimal(str(wind_capacity_mw)),
        battery_power_mw=Decimal(str(battery_power_mw)),
        battery_energy_mwh=Decimal(str(battery_energy_mwh)),
        roundtrip_efficiency_pct=Decimal(str(roundtrip_efficiency_pct)),
    )
    try:
        result = run_synthetic_dispatch(inputs)
    except (ValueError, RuntimeError, ImportError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(json.dumps(result, indent=2, allow_nan=False, default=str))


@app.command("serve")
def serve(host: str = "127.0.0.1", port: int = 8000, mcp_enabled: bool = False) -> None:
    """Serve legacy and modern workbench routes; opt-in MCP HTTP."""
    import uvicorn

    from icerx_renewable.api.app import create_app

    if host not in ("127.0.0.1", "localhost", "::1"):
        typer.echo("Non-loopback binding requires an intentional local deployment policy.", err=True)
    uvicorn.run(create_app(mcp_enabled=mcp_enabled), host=host, port=port)


@app.command("mcp")
def mcp(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8001) -> None:
    """Start native Model Context Protocol server (optional mcp extra)."""
    from icerx_renewable.mcp_server.server import run

    if transport not in ("stdio", "streamable-http"):
        raise typer.BadParameter("stdio or streamable-http")
    run(transport=transport, host=host, port=port)


if __name__ == "__main__":
    app()
