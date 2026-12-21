from html import escape
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response

from renewable_domain import Comparison, QueryError, Report
from renewable_service import DataUnavailable, build_service
from renewable_value_chain import comparison_csv, csv_export


def render_dashboard(report=None, error=None, start=None, end=None):
    warning = escape(error or "")
    source_text=""
    rows=""
    chart=""
    if report:
        d=report.delivery
        note=d.warning or ""
        when=d.fetched_utc.isoformat() if d.fetched_utc else "not fetched live"
        source_text=(f"Provenance: <strong>{escape(d.status)}</strong>. Latest available year: "
                     f"{d.latest_observation_year}. Retrieved {escape(when)}. {escape(note)}")
        values=[r.wind_and_solar_generation_share_pct for r in report.observations]
        peak=max([1,*values])
        bars=[]
        column=680/max(1,len(values))
        for i,(r,value) in enumerate(zip(report.observations,values)):
            x=43+i*column
            h=146*value/peak
            bars.append(f'<rect x="{x:.1f}" y="{174-h:.1f}" width="{max(3,column-5):.1f}" height="{h:.1f}" rx="3"><title>{r.year}: {value:.2f}%</title></rect>')
            stride=max(1,(len(values)+11)//12)
            if i%stride==0 or i==len(values)-1:
                bars.append(f'<text x="{x:.1f}" y="197">{r.year}</text>')
            rows += (f"<tr><th scope='row'>{r.year}</th><td>{r.solar.net_summer_capacity_gw:.3f}</td>"
                     f"<td>{r.solar.generation_twh:.3f}</td><td>{r.wind.net_summer_capacity_gw:.3f}</td>"
                     f"<td>{r.wind.generation_twh:.3f}</td><td>{value:.3f}%</td></tr>")
        chart=('<svg viewBox="0 0 750 205" role="img" aria-label="Annual combined wind and solar share of U.S. utility-scale electricity generation.">'
               f'<text x="4" y="25">{peak:.1f}%</text><text x="4" y="178">0%</text>'
               '<line x1="37" y1="174" x2="732" y2="174"/>'+"".join(bars)+'</svg>')
    params={k:v for k,v in {"from_year":start,"to_year":end}.items() if v is not None}
    csv_url="/api/v1/observations.csv?"+urlencode(params)
    a="" if start is None else str(start)
    b="" if end is None else str(end)
    results=(f"""<p class="notice">{source_text}</p>
        <section><h2>Wind and solar share of utility-scale generation</h2>{chart}</section>
        <div class="table"><table><caption>Calendar-year observations</caption>
        <thead><tr><th>Year</th><th>Solar GW</th><th>Solar TWh</th><th>Wind GW</th><th>Wind TWh</th><th>Share</th></tr></thead>
        <tbody>{rows}</tbody></table></div>
        <p><a href="{escape(csv_url,quote=True)}">Download selected observations (CSV)</a></p>""" if report else "")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>icerx Renewable Build-out</title>
    <style>
    :root{{background:#f1f6f1;color:#15271d;font:16px/1.55 system-ui,sans-serif}}
    main{{max-width:960px;margin:0 auto;padding:clamp(1rem,4vw,3rem)}}
    h1,h2{{line-height:1.15}} h1{{font-size:clamp(1.9rem,5vw,3.1rem);margin:.3em 0}}
    .kicker{{letter-spacing:.12em;text-transform:uppercase;font-weight:bold;color:#216342}}
    form{{display:flex;gap:.8em;flex-wrap:wrap;align-items:end;padding:1rem;background:#dfeee3;border-radius:.65rem}}
    label{{display:grid;font-size:.9rem}}input,button{{font:inherit;padding:.35rem .6rem;border:1px solid #497759;border-radius:.35rem}}
    button{{color:white;background:#174831;cursor:pointer}}
    a{{color:#185734}} .notice{{padding:.7rem 1rem;border-left:4px solid #418e60;background:#e0eee3}}
    .error{{color:#791e17}}.table{{overflow:auto}}table{{border-collapse:collapse;min-width:540px;width:100%}}
    caption{{text-align:left;font-weight:bold}}th,td{{padding:.6rem;text-align:right;border-bottom:1px solid #b5cabb}}th:first-child{{text-align:left}}
    svg{{width:100%;display:block}}svg rect{{fill:#2d7e50}}svg text{{font-size:11px;fill:#263e2e}}svg line{{stroke:#50705c}}
    </style></head>
    <body><main><p class="kicker">icerx research tools</p><h1>Renewable build-out monitor</h1>
    <p>U.S. utility-scale wind and solar, from installed capability to electricity produced. Capacity (GW) is EIA net summer capability; output (TWh) is annual net generation.</p>
    <form method="get"><label>From year <input name="from_year" type="number" min="1949" max="2100" value="{a}"></label>
    <label>To year <input name="to_year" type="number" min="1949" max="2100" value="{b}"></label><button type="submit">Apply range</button></form>
    <p class="error" role="alert">{warning}</p>{results}
    <p>Sources: <a href="https://www.eia.gov/totalenergy/data/browser/?tbl=T07.02A">EIA generation</a> ·
    <a href="https://www.eia.gov/totalenergy/data/browser/?tbl=T07.07A">EIA capacity</a> · <a href="/docs">API documentation</a>.</p>
    <p>Small-scale rooftop PV is excluded. Changes are descriptive, not manufacturing or causal estimates.</p>
    </main></body></html>"""


def create_app(service=None):
    service=service or build_service()
    app=FastAPI(title="icerx U.S. Renewable Build-out Monitor",version="1.0.0",
                description="Public-source US EIA utility-scale wind/solar annual research API.")

    def report_for(years,start,end,offline):
        try:
            return service.observations(years=years,start=start,end=end,offline=offline)
        except QueryError as e:
            raise HTTPException(status_code=422,detail=str(e)) from e
        except DataUnavailable as e:
            raise HTTPException(status_code=503,detail=str(e),headers={"Retry-After":"300"}) from e

    @app.get("/healthz")
    def health():
        return {"status":"ok","note":"process check only; does not contact EIA"}

    @app.get("/api/v1/observations",response_model=Report)
    def observations(years:int=Query(5,ge=1,le=80),
                     from_year:int|None=Query(None,ge=1949,le=2100),
                     to_year:int|None=Query(None,ge=1949,le=2100),
                     offline:bool=False):
        return report_for(years,from_year,to_year,offline)

    @app.get("/api/v1/observations.csv",response_class=Response)
    def observations_csv(years:int=Query(5,ge=1,le=80),
                         from_year:int|None=Query(None,ge=1949,le=2100),
                         to_year:int|None=Query(None,ge=1949,le=2100),
                         offline:bool=False):
        report=report_for(years,from_year,to_year,offline)
        return Response(csv_export(report),media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":'attachment; filename="renewable-observations.csv"',
                                 "X-Data-Status":report.delivery.status})

    @app.get("/api/v1/compare",response_model=Comparison)
    def comparison(from_year:int=Query(...,ge=1949,le=2100),to_year:int=Query(...,ge=1949,le=2100),
                   offline:bool=False):
        try:
            return service.comparison(from_year,to_year,offline=offline)
        except QueryError as e:
            raise HTTPException(status_code=422,detail=str(e)) from e
        except DataUnavailable as e:
            raise HTTPException(status_code=503,detail=str(e),headers={"Retry-After":"300"}) from e

    @app.get("/api/v1/compare.csv",response_class=Response)
    def compare_csv(from_year:int=Query(...,ge=1949,le=2100),
                    to_year:int=Query(...,ge=1949,le=2100),
                    offline:bool=False):
        report=comparison(from_year,to_year,offline)
        return Response(comparison_csv(report),media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":'attachment; filename="renewable-comparison.csv"',
                                 "X-Data-Status":report.delivery.status})

    @app.get("/",response_class=HTMLResponse,include_in_schema=False)
    def dashboard(from_year:str="",to_year:str=""):
        try:
            bounds=tuple(int(y) if y else None for y in (from_year,to_year))
            if any(y is not None and not 1949<=y<=2100 for y in bounds):
                raise ValueError("Years must be between 1949 and 2100.")
        except ValueError:
            return HTMLResponse(render_dashboard(error="Enter valid years between 1949 and 2100."),status_code=422)
        try:
            return HTMLResponse(render_dashboard(service.observations(start=bounds[0],end=bounds[1]),start=bounds[0],end=bounds[1]))
        except QueryError as e:
            return HTMLResponse(render_dashboard(error=str(e),start=bounds[0],end=bounds[1]),status_code=422)
        except DataUnavailable as e:
            return HTMLResponse(render_dashboard(error=str(e),start=bounds[0],end=bounds[1]),status_code=503,
                                headers={"Retry-After":"300"})
    return app


app=create_app()


def serve():
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8000)
