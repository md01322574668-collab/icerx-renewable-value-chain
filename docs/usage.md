# Research workbench and developer usage

## Installation

Use Python 3.11 or newer. From a reviewed source checkout:

```bash
python -m pip install .
icerx-renewable --help
icerx-renewable version
```

Install optional integrations only when needed: `python -m pip install '.[mcp]'`; model-assisted tasks use the `agent` extra. These examples install reviewed source, not a claimed PyPI listing. For source development use `uv sync --extra dev`. The browser workbench is bundled in the wheel.

## Research surfaces

```bash
icerx-renewable data --region US
icerx-renewable data --region US --from-year 2020 --to-year 2025
icerx-renewable compare --from-year 2024 --to-year 2025
icerx-renewable simulate --load-mw 500 --target-clean-pct 80 --solar-share-pct 60
icerx-renewable audit --region US --year 2025 \
  --metric solar.generation_twh --value 295.671 --unit TWh --scope 'utility scale'
icerx-renewable research 'Compare renewable electricity evidence'
icerx-renewable serve
```

Data default to a dated reference. `--source live` requests current data, which can be unavailable; `--source offline` selects cached data. Do not interpret fallback data as a fresh observation; consult the delivery and source fields. Cross-country comparison requires a comparable source and scope, not a direct combination of EIA utility-scale and global all-sector statistics.

Open the modern workbench at `http://127.0.0.1:8000/workbench/`. The root retains the compatibility research desk. Web-only static demonstrations perform supported local operations using bundled dated evidence and clearly labeled browser calculations.

## Scenario inputs

The annual-energy model starts from load (MW) and calendar-year hours, then derives a clean-energy target (TWh). Solar/wind generation weights, capacity factors, curtailment and assigned storage losses are assumptions. Storage power (GW) and energy (GWh) remain separate. An energy balance is not time-matched supply, adequacy, optimal dispatch or an actual grid study.

```bash
icerx-renewable simulate --year 2024 --load-mw 500 --target-clean-pct 80 \
  --solar-share-pct 60 --solar-cf-pct 24 --wind-cf-pct 36 \
  --bess-hours 4 --roundtrip-efficiency-pct 85 --storage-share-pct 25
```

Review the returned `kind=scenario`, explicit assumptions, units and warnings before interpreting results.

## Claim auditor

Structured claims should include region, year, metric identifier, number, unit and scope. A bounded text input can be attempted, but ambiguous or unsupported wording must remain unresolved rather than be silently guessed. A compatible value is not proof of every contextual claim.

Example metric identifiers:

- `solar.generation_twh`, `wind.generation_twh`
- `solar.net_summer_capacity_gw`, `wind.net_summer_capacity_gw`
- `solar.generation_share_pct`, `wind.generation_share_pct`
- `wind_and_solar_generation_share_pct`, `total_generation_twh`

## Versioned HTTP API

| Method | Route | Contract |
|---|---|---|
| GET | `/healthz` | Process health only; no source request |
| GET | `/api/v2/value-chain` | Region, optional period, named source |
| GET | `/api/v2/compare` | Period and optional comparable region |
| GET | `/api/v2/cost-benchmarks` | Selected ATB cost and performance assumptions |
| GET | `/api/v2/value-chain.csv` | Evidence and source metadata export |
| GET | `/api/v2/compare.csv` | Comparison and source metadata export |
| POST | `/api/v2/simulate/ai-datacenter` | Hypothetical annual energy model |
| POST | `/api/v2/audit` | Typed claim or bounded text |
| POST | `/api/v2/research` | Bounded research question |
| GET | `/docs` | OpenAPI interactive reference |

Example:

```bash
curl 'http://127.0.0.1:8000/api/v2/value-chain?region=US&from_year=2025&to_year=2025'
curl -X POST 'http://127.0.0.1:8000/api/v2/simulate/ai-datacenter' \
  -H 'Content-Type: application/json' -d '{"load_mw":500,"target_clean_pct":80}'
```

## Compatibility

The existing `renewable-value-chain`, `renewable-dashboard`, and `renewable-planning` commands retain their established interfaces. `/api/v1/observations`, `/api/v1/compare`, reference provenance/observations, CSV exports and `/api/v1/planning` remain available; reference comparison also has JSON and CSV endpoints.

## MCP

For current published tag installation and optional distribution status, see the [registry publishing notes](integrations/registry-publishing.md).

```bash
python -m pip install '.[mcp]'
icerx-renewable mcp --transport stdio
```

Configure your client to start that executable on the same host. For local Streamable HTTP, use `icerx-renewable mcp --transport streamable-http`; the integrated server is also an opt-in through `icerx-renewable serve --mcp-enabled`. Keep services loopback-bound by default. Do not expose an unauthenticated MCP endpoint to the public Internet.

Check the server's discovery list for the exact supported tools, resources and prompts. The API and tool outputs distinguish observed, comparison, scenario and audit evidence. When using an optional external model, configure your own provider under its terms; never place credentials in source, browser assets or request logs.

## Optional analytics, grid demonstration and model assistance

```bash
icerx-renewable costs --year 2025 --scenario Moderate
python -m pip install '.[analytics]'
icerx-renewable analytics --region US --from-year 2020 --to-year 2025
python -m pip install '.[grid]'
icerx-renewable grid
```

ATB values are separately attributed representative cost/performance
benchmarks, not actual project quotations or observed history. The financial
scenario can use an explicit JSON object of optional cost, financing and
emissions inputs with `--assumptions-json`; inspect `simulate --help` and
the API's typed request in `/docs`. Missing prices or intensities are never
replaced with a fabricated number. The DuckDB module performs bounded
analytics on already validated observations. The optional PyPSA example
solves an abstract synthetic single-bus representative-period experiment; it
is not a model of real infrastructure or a reliable 24/7 supply prescription.

Only `icerx-renewable research --mode model 'your question'` invokes a
configured model (after installing the `agent` extra). Configure the operator's
own `ICERX_RENEWABLE_AGENT_MODEL`, `ICERX_RENEWABLE_AGENT_API_KEY` and optional
`ICERX_RENEWABLE_AGENT_BASE_URL` outside the repository, using a supported
OpenAI-compatible endpoint. The bounded structured context contains evidence
identifiers and measured fields; a model selects existing evidence and the
application verifies returned source/value/unit references. Unknown or invalid
results fail explicitly. The deterministic default and MCP tools do not invoke
that provider. Check model cost terms before opting in.

## Weekly source check

The read-only weekly source workflow retrieves bounded official EIA/Ember
responses, validates the current schema and selected coverage, compares
normalized observations with the pinned reference, and records source
fingerprints and validation status in a short-lived workflow artifact. It
never overwrites the bundled data or publishes an unreviewed data edition.
A maintainer should independently inspect dataset scope, licensing and
regenerate/test both reference and browser assets before a candidate update
is published in a reviewed pull request.

### Additional source and sensitivity commands

```bash
icerx-renewable planned
icerx-renewable costs --year 2030 --scenario Moderate
icerx-renewable sensitivity --trials 200 --seed 42
icerx-renewable analytics --region US --from-year 2020 --to-year 2025
icerx-renewable grid
```

The `planned` and `costs` commands expose source-dated national plans and representative modeled technology benchmarks, separate from observations. The sensitivity runner repeats the annual-energy calculation for independent uniform draws from explicit capacity-factor ranges; its quantiles are sample summaries, not calibrated probabilities. The optional `analytics` and `grid` commands require their respective extras. Grid dispatch uses only a synthetic abstract aggregate example, not actual topology or operational data.

Corresponding REST endpoints include `GET /api/v2/planned-capacity`, `GET /api/v2/cost-benchmarks`, and `POST /api/v2/simulate/sensitivity` (default JSON body `{}`; accepts a nested `scenario`, factor-range bounds, trials and seed).


## V4 research extensions

`POST /api/v2/audit` accepts structured comparison operators `exact`, `approx`, `at_least`, `at_most`, or bounded Chinese/English text (one supported region, year, metric and number). US uses the utility-scale reference; other supported areas use Ember's all-sector reference. An unstated scope outside the US is interpreted as the selected Ember edition, never a wider population. The compatibility verdict VERIFIED maps to status SUPPORTED.

`POST /api/v2/audit/card.svg` returns a source-bound SVG, with client-side PNG export.

`POST /api/v2/research` accepts up to four regions and a ten-year range. Cross-region comparisons use a single Ember edition. Optional explicit model mode supports operator-configured `ICERX_MODEL` identifiers for supported PydanticAI providers; numeric narrative citations are checked against the evidence catalogue. No configured model is called by default.

`POST /api/v2/simulate/sensitivity` (legacy alias `/api/v2/sensitivity`) accepts bounded seeded assumption ranges. `POST /api/v2/grid/dispatch` invokes PyPSA/HiGHS on a synthetic representative day with no actual grid topology; install the `grid` extra for the latter. Both are exposed as read-only MCP tools. Missing optional dependencies return a service error, not a fabricated result.

Install the `all` extra to enable optional integrations. No PyPI listing or external registry is implied by the repository command.

### V4.1 connected model and chart interaction

In local Connected mode, choose Deterministic (default) or Model-assisted (BYOK). The latter requires an operator-configured model/provider; it may use the operator’s external API entitlement. No keys are entered in the workbench and a failed model request is not replaced with an offline answer. Numeric narrative citations link to the checked evidence table; strict source claims retain exact values, while display rounding is limited and unit/region/year checks remain enforced.

The representative-day dispatch uses current completed annual scenario capacity values converted from GW/GWh to MW/MWh. The panel labels actual chart inputs and next solve inputs; if an annual recalculation is pending or inputs have changed, prior results are explicitly marked. Offline fixed examples never initiate a provider request.
