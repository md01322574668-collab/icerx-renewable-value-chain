import asyncio
from functools import lru_cache
from html import escape
from typing import Any, Literal, cast
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError

from icerx_renewable.compat.cli import comparison_csv, csv_export
from icerx_renewable.compat.domain import Comparison, QueryError, Report
from icerx_renewable.compat.planning import PlanningInputs, PlanningResult, calculate
from icerx_renewable.compat.reference import reference
from icerx_renewable.services.eia_service import DataUnavailable, RenewableService, build_service


def render_dashboard(
    report: Report | None = None,
    error: str | None = None,
    start: int | None = None,
    end: int | None = None,
    bundled: bool = False,
) -> str:
    warning = escape(error or "")
    source_text = ""
    rows = ""
    chart = ""
    cards = ""
    if report:
        d = report.delivery
        note = d.warning or ""
        when = d.fetched_utc.isoformat() if d.fetched_utc else "not fetched live"
        source_text = (
            f"Provenance: <strong>{escape(d.status)}</strong>. Latest available year: "
            f"{d.latest_observation_year}. Retrieved {escape(when)}. {escape(note)}"
        )
        latest = report.observations[-1]
        cards = (
            f'<dl class="readouts"><div><dt>Latest selected year</dt><dd>{latest.year}</dd></div>'
            f"<div><dt>Wind + solar net generation</dt><dd>{latest.wind.generation_twh + latest.solar.generation_twh:,.1f} TWh</dd></div>"
            f"<div><dt>Wind + solar generation share</dt><dd>{latest.wind_and_solar_generation_share_pct:.2f}%</dd></div></dl>"
        )
        values = [r.wind_and_solar_generation_share_pct for r in report.observations]
        peak = max([1, *values])
        bars = []
        column = 680 / max(1, len(values))
        for i, (r, value) in enumerate(zip(report.observations, values)):
            x = 43 + i * column
            h = 146 * value / peak
            bars.append(
                f'<rect x="{x:.1f}" y="{174 - h:.1f}" width="{max(3, column - 5):.1f}" height="{h:.1f}" rx="3"><title>{r.year}: {value:.2f}%</title></rect>'
            )
            stride = max(1, (len(values) + 11) // 12)
            if i % stride == 0 or i == len(values) - 1:
                bars.append(f'<text x="{x:.1f}" y="197">{r.year}</text>')
            rows += (
                f"<tr><th scope='row'>{r.year}</th><td>{r.solar.net_summer_capacity_gw:.3f}</td>"
                f"<td>{r.solar.generation_twh:.3f}</td><td>{r.wind.net_summer_capacity_gw:.3f}</td>"
                f"<td>{r.wind.generation_twh:.3f}</td><td>{value:.3f}%</td></tr>"
            )
        chart = (
            '<svg viewBox="0 0 750 205" role="img" aria-label="Annual combined wind and solar share of U.S. utility-scale electricity generation.">'
            f'<text x="4" y="25">{peak:.1f}%</text><text x="4" y="178">0%</text>'
            '<line x1="37" y1="174" x2="732" y2="174"/>' + "".join(bars) + "</svg>"
        )
    params = {k: v for k, v in {"from_year": start, "to_year": end}.items() if v is not None}
    csv_url = (
        ("/api/v1/reference/observations.csv" if bundled else "/api/v1/observations.csv")
        + "?"
        + urlencode(params)
    )
    a = "" if start is None else str(start)
    b = "" if end is None else str(end)
    results = (
        f"""<p class="notice">{source_text}</p>{cards}
        <section><h2>Wind and solar share of utility-scale generation</h2>{chart}</section>
        <div class="table" role="region" tabindex="0" aria-label="Scrollable annual observations"><table><caption>Calendar-year observations</caption>
        <thead><tr><th>Year</th><th>Solar GW</th><th>Solar TWh</th><th>Wind GW</th><th>Wind TWh</th><th>Share</th></tr></thead>
        <tbody>{rows}</tbody></table></div>
        <p><a href="{escape(csv_url, quote=True)}">Download selected observations (CSV)</a></p>"""
        if report
        else ""
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>icerx Renewable Build-out</title>
    <style>
    :root{{background:#f1f6f1;color:#15271d;font:16px/1.55 system-ui,sans-serif}}
    main{{max-width:1140px;margin:0 auto;padding:clamp(1rem,4vw,3rem)}}
    h1,h2{{line-height:1.15}} h1{{font-size:clamp(1.9rem,5vw,3.1rem);margin:.3em 0}}
    .kicker{{letter-spacing:.12em;text-transform:uppercase;font-weight:bold;color:#216342}}
    form{{display:flex;gap:.8em;flex-wrap:wrap;align-items:end;padding:1rem;background:#dfeee3;border-radius:.65rem}}
    label{{display:grid;font-size:.9rem}}input,button{{font:inherit;padding:.35rem .6rem;border:1px solid #497759;border-radius:.35rem}}
    button{{color:white;background:#174831;cursor:pointer}}
    a{{color:#185734}} .notice{{padding:.7rem 1rem;border-left:4px solid #418e60;background:#e0eee3}}
    .readouts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:.75rem}}
    .readouts > div{{padding:.8rem;border:1px solid #a0bbae;background:white}}dt{{font-size:.88rem}}dd{{margin:0;font-size:1.25rem;font-weight:bold}}
    input,button{{min-height:44px;max-width:100%;box-sizing:border-box}}form label{{min-width:0}}
    :focus-visible{{outline:3px solid #7a4013;outline-offset:3px}}
    .error{{color:#791e17}}.table{{overflow:auto}}table{{border-collapse:collapse;min-width:540px;width:100%}}
    caption{{text-align:left;font-weight:bold}}th,td{{padding:.6rem;text-align:right;border-bottom:1px solid #b5cabb}}th:first-child{{text-align:left}}
    svg{{width:100%;display:block}}svg rect{{fill:#2d7e50}}svg text{{font-size:11px;fill:#263e2e}}svg line{{stroke:#50705c}}
    </style></head>
    <body><main><p class="kicker">icerx research tools</p><h1>Renewable build-out monitor</h1>
    <nav aria-label="Research sections"><a href="/">Observed data</a> · <a href="/planning">Planning laboratory</a> · <a href="/api/v1/reference/provenance">Reference provenance</a></nav>
    <p>U.S. utility-scale wind and solar, from installed capability to electricity produced. Capacity (GW) is EIA net summer capability; output (TWh) is annual net generation.</p>
    <form method="get"><label>Dataset <select name="dataset">
    <option value="reference" {"selected" if bundled else ""}>Bundled EIA reference</option>
    <option value="current" {"selected" if not bundled else ""}>Current service (live or cache)</option>
    </select></label><label>From year <input name="from_year" type="number" min="1949" max="2100" value="{a}"></label>
    <label>To year <input name="to_year" type="number" min="1949" max="2100" value="{b}"></label><button type="submit">Apply range</button></form>
    <p class="error" role="alert">{warning}</p>{results}
    <p>Sources: <a href="https://www.eia.gov/totalenergy/data/browser/?tbl=T07.02A">EIA generation</a> ·
    <a href="https://www.eia.gov/totalenergy/data/browser/?tbl=T07.07A">EIA capacity</a> · <a href="/docs">API documentation</a>.</p>
    <p>Small-scale rooftop PV is excluded. Changes are descriptive, not manufacturing or causal estimates.</p>
    </main></body></html>"""


def render_planning(values: dict[str, str], result: PlanningResult | None, error: str) -> str:
    labels = {
        "year": "Calendar year",
        "wind_gw": "Wind capacity (GW)",
        "solar_gw": "Solar capacity (GW)",
        "wind_factor_pct": "Wind capacity factor (%)",
        "solar_factor_pct": "Solar capacity factor (%)",
    }
    fields = "".join(
        f'<label>{label}<input required type="number" min="{1949 if name == "year" else 0}" '
        f'max="{2100 if name == "year" else 100 if name.endswith("_pct") else 10000}" '
        f'step="{1 if name == "year" else 0.0001}" name="{name}" value="{escape(values[name], quote=True)}"></label>'
        for name, label in labels.items()
    )
    output = ""
    if result:
        output = (
            f'<section aria-labelledby="estimate"><h2 id="estimate">Scenario output (not observed)</h2>'
            f"<p>{result.calendar_hours:,} calendar hours · wind {result.wind_twh:,.4f} TWh · "
            f"solar {result.solar_twh:,.4f} TWh · total <strong>{result.total_twh:,.4f} TWh</strong></p></section>"
        )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Renewable planning laboratory</title>
    <style>
    body{{margin:auto;max-width:58rem;padding:1.25rem;color:#15271d;background:#f1f6f1;font:16px/1.6 system-ui}}
    h1{{line-height:1.15}}form{{display:grid;grid-template-columns:repeat(auto-fit,minmax(195px,1fr));gap:.75rem}}
    label{{display:grid}} input,button{{font:inherit;box-sizing:border-box;width:100%;min-height:44px;padding:.4rem;border:1px solid #497759}}
    button{{background:#174831;color:white;align-self:end}}a{{color:#185734}}:focus-visible{{outline:3px solid #7a4013;outline-offset:2px}}
    [role=alert]{{color:#791e17}}section{{border-left:4px solid #418e60;padding-left:1rem}}
    </style></head><body><main><nav><a href="/">Observed data</a> · <a href="/docs">API documentation</a></nav>
    <h1>Renewable planning laboratory</h1><p><strong>Hypothetical scenario, not an EIA observation or a forecast.</strong>
    The starting inputs are examples, not historical defaults. Edit each input to examine a different assumption.</p>
    <form method="get">{fields}<button type="submit">Calculate annual energy</button></form>
    <p role="alert">{escape(error)}</p>{output}
    <p>Annual energy (TWh) = GW × calendar-year hours × capacity factor (%) ÷ 100,000.</p>
    <p>Capacity is a level, generation is energy accumulated over the year. This arithmetic does not model storage, hourly supply, dispatch, costs, projects, curtailment or grid reliability.</p>
    </main></body></html>"""


def create_app(
    service: RenewableService | None = None, *, app: FastAPI | None = None, dashboard_path: str = "/"
) -> FastAPI:
    default_dataset = "reference" if service is None else "current"
    service = service or build_service()
    app = app or FastAPI(
        title="icerx U.S. Renewable Build-out Monitor",
        version="2.0.0",
        description="Public-source US EIA utility-scale wind/solar annual research API.",
    )

    async def report_for(years: int, start: int | None, end: int | None, offline: bool) -> Report:
        try:
            method = getattr(service, "async_observations", None)
            if method is not None:
                return cast(Report, await method(years=years, start=start, end=end, offline=offline))
            return await asyncio.to_thread(
                service.observations, years=years, start=start, end=end, offline=offline
            )
        except QueryError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except DataUnavailable as e:
            raise HTTPException(status_code=503, detail=str(e), headers={"Retry-After": "300"}) from e

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok", "note": "process check only; does not contact EIA"}

    @app.get("/api/v1/observations", response_model=Report)
    async def observations(
        years: int = Query(5, ge=1, le=80),
        from_year: int | None = Query(None, ge=1949, le=2100),
        to_year: int | None = Query(None, ge=1949, le=2100),
        offline: bool = False,
    ) -> Report:
        return await report_for(years, from_year, to_year, offline)

    @app.get("/api/v1/observations.csv", response_class=Response)
    async def observations_csv(
        years: int = Query(5, ge=1, le=80),
        from_year: int | None = Query(None, ge=1949, le=2100),
        to_year: int | None = Query(None, ge=1949, le=2100),
        offline: bool = False,
    ) -> Response:
        report = await report_for(years, from_year, to_year, offline)
        return Response(
            csv_export(report),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="renewable-observations.csv"',
                "X-Data-Status": report.delivery.status,
            },
        )

    @app.get("/api/v1/compare", response_model=Comparison)
    async def comparison(
        from_year: int = Query(..., ge=1949, le=2100),
        to_year: int = Query(..., ge=1949, le=2100),
        offline: bool = False,
    ) -> Comparison:
        try:
            method = getattr(service, "async_comparison", None)
            if method is not None:
                return cast(Comparison, await method(from_year, to_year, offline=offline))
            return await asyncio.to_thread(service.comparison, from_year, to_year, offline=offline)
        except QueryError as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
        except DataUnavailable as e:
            raise HTTPException(status_code=503, detail=str(e), headers={"Retry-After": "300"}) from e

    @app.get("/api/v1/compare.csv", response_class=Response)
    async def compare_csv(
        from_year: int = Query(..., ge=1949, le=2100),
        to_year: int = Query(..., ge=1949, le=2100),
        offline: bool = False,
    ) -> Response:
        report = await comparison(from_year, to_year, offline)
        return Response(
            comparison_csv(report),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="renewable-comparison.csv"',
                "X-Data-Status": report.delivery.status,
            },
        )

    @app.get("/api/v1/reference/provenance")
    def reference_provenance() -> dict[str, Any]:
        doc = reference()
        return {
            "mode": "bundled_eia_reference",
            "acquired_utc": doc.acquired_utc,
            "start_year": doc.dataset.observations[0].year,
            "end_year": doc.dataset.observations[-1].year,
            "generation_input": doc.generation_input,
            "capacity_input": doc.capacity_input,
        }

    def bundled_report(years: int, start: int | None, end: int | None) -> Report:
        try:
            return reference().observations(years=years, start=start, end=end)
        except QueryError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.get("/api/v1/reference/observations", response_model=Report)
    def reference_observations(
        years: int = Query(5, ge=1, le=80),
        from_year: int | None = Query(None, ge=1949, le=2100),
        to_year: int | None = Query(None, ge=1949, le=2100),
    ) -> Report:
        return bundled_report(years, from_year, to_year)

    @app.get("/api/v1/reference/observations.csv", response_class=Response)
    def reference_csv(
        years: int = Query(5, ge=1, le=80),
        from_year: int | None = Query(None, ge=1949, le=2100),
        to_year: int | None = Query(None, ge=1949, le=2100),
    ) -> Response:
        return Response(
            csv_export(bundled_report(years, from_year, to_year)),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="renewable-eia-reference.csv"',
                "X-Data-Status": "snapshot",
            },
        )

    def bundled_comparison(from_year: int, to_year: int) -> Comparison:
        try:
            return reference().comparison(from_year, to_year)
        except QueryError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.get("/api/v1/reference/compare", response_model=Comparison)
    def reference_comparison(
        from_year: int = Query(..., ge=1949, le=2100), to_year: int = Query(..., ge=1949, le=2100)
    ) -> Comparison:
        return bundled_comparison(from_year, to_year)

    @app.get("/api/v1/reference/compare.csv", response_class=Response)
    def reference_compare_csv(
        from_year: int = Query(..., ge=1949, le=2100), to_year: int = Query(..., ge=1949, le=2100)
    ) -> Response:
        return Response(
            comparison_csv(bundled_comparison(from_year, to_year)),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="renewable-eia-reference-comparison.csv"',
                "X-Data-Status": "snapshot",
            },
        )

    @app.post("/api/v1/planning", response_model=PlanningResult)
    def plan(inputs: PlanningInputs) -> PlanningResult:
        return calculate(inputs)

    @app.get("/planning", response_class=HTMLResponse, include_in_schema=False)
    def planning_page(
        year: str = "",
        wind_gw: str = "",
        solar_gw: str = "",
        wind_factor_pct: str = "",
        solar_factor_pct: str = "",
    ) -> HTMLResponse:
        fields = dict(
            year=year,
            wind_gw=wind_gw,
            solar_gw=solar_gw,
            wind_factor_pct=wind_factor_pct,
            solar_factor_pct=solar_factor_pct,
        )
        values = {
            "year": "2028",
            "wind_gw": "10",
            "solar_gw": "10",
            "wind_factor_pct": "35",
            "solar_factor_pct": "20",
        }
        result = None
        error = ""
        if any(fields.values()):
            values = fields
            try:
                if any(len(value) > 24 for value in fields.values()):
                    raise ValueError()
                result = calculate(PlanningInputs.model_validate(fields))
            except (ValueError, ValidationError):
                error = "Enter a calendar year and valid nonnegative capacity and factor values."
        return HTMLResponse(render_planning(values, result, error), status_code=422 if error else 200)

    @app.get(dashboard_path, response_class=HTMLResponse, include_in_schema=False)
    def dashboard(
        from_year: str = "", to_year: str = "", dataset: Literal["reference", "current"] | None = None
    ) -> HTMLResponse:
        bundled = (dataset or default_dataset) == "reference"
        try:
            bounds = tuple(int(y) if y else None for y in (from_year, to_year))
            if any(y is not None and not 1949 <= y <= 2100 for y in bounds):
                raise ValueError("Years must be between 1949 and 2100.")
        except ValueError:
            return HTMLResponse(
                render_dashboard(error="Enter valid years between 1949 and 2100.", bundled=bundled),
                status_code=422,
            )
        try:
            source = reference() if bundled else service
            return HTMLResponse(
                render_dashboard(
                    source.observations(start=bounds[0], end=bounds[1]),
                    start=bounds[0],
                    end=bounds[1],
                    bundled=bundled,
                )
            )
        except QueryError as e:
            return HTMLResponse(
                render_dashboard(error=str(e), start=bounds[0], end=bounds[1], bundled=bundled),
                status_code=422,
            )
        except DataUnavailable as e:
            return HTMLResponse(
                render_dashboard(error=str(e), start=bounds[0], end=bounds[1], bundled=bundled),
                status_code=503,
                headers={"Retry-After": "300"},
            )

    return app


@lru_cache(maxsize=1)
def _default_app() -> FastAPI:
    return create_app()


def __getattr__(name: str) -> Any:
    # Preserve `renewable_api.app` / uvicorn module:app without constructing
    # a service or reading environment configuration at module import.
    if name == "app":
        return _default_app()
    raise AttributeError(name)


def serve() -> None:
    import uvicorn

    uvicorn.run("renewable_api:create_app", factory=True, host="127.0.0.1", port=8000)
