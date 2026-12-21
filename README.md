# icerx · Renewable Build-out Monitor

A FastAPI dashboard and command-line tool for comparing U.S. utility-scale
wind and solar **capacity (GW)** with **annual net electricity output
(TWh)**. It reads U.S. Energy Information Administration data directly;
no API key, subscriptions, fabricated results, or bundled datasets.

![Bundled EIA reference in the renewable research terminal, 2021–2025](docs/assets/reference-dashboard.jpg)

## Start

Requires Python **3.11+**. In a virtual environment:

```sh
python -m pip install .
renewable-dashboard
```

Open **http://127.0.0.1:8000/**. Change the year range, inspect the generation-share
chart, or export the selected rows. Interactive API documentation is at **/docs**.
For a managed deployment: `uvicorn renewable_api:app --host 0.0.0.0 --port 8000`
behind a TLS reverse proxy, with a writable cache volume. See [CONTRIBUTING.md](CONTRIBUTING.md).

```sh
renewable-value-chain --years 5
renewable-value-chain --compare 2024 2025 --json
renewable-value-chain --compare 2024 2025 --csv > comparison.csv
renewable-value-chain --from-year 2015 --to-year 2025 --csv > renewables.csv
renewable-value-chain --offline --year 2025
```

| HTTP endpoint | Example or purpose |
| --- | --- |
| `GET /api/v1/observations` | `?from_year=2015&to_year=2025`; defaults to latest 5 years |
| `GET /api/v1/compare` | `?from_year=2024&to_year=2025`; changes in GW, TWh, and percentage points |
| `GET /api/v1/compare.csv` | Same filters; downloads one CSV row with deltas and EIA provenance |
| `GET /api/v1/observations.csv` | Same range filters plus provenance columns |
| `GET /healthz` | Process probe only; does not query EIA |

Data routes accept `offline=true` for a cache-only call. Responses include
the delivery state, last usable data age, latest covered year, and source URLs.
Unavailable data return HTTP 503 (CLI exit code 2), not placeholder figures.
Inverted or unavailable date ranges return HTTP 422.

## Cache and reproducibility

The local disk cache stores validated aggregate observations and source
metadata, not raw downloads. A new dataset is fetched and validated as a pair.
Each successful refresh atomically replaces the prior version; malformed,
partial, or older upstream data do not destroy a usable cache.

- Fresh for 24 hours by default; last-known-good data may be served with a
  visible stale warning for up to 14 days after retrieval. The 5-minute
  cooldown applies if a refresh fails.
- `--offline` never calls EIA. It requires a usable cached dataset, and
  cannot ignore the hard maximum age. `--refresh` attempts retrieval even
  when fresh and may still return a labeled stale fallback.
- Configure with `ICERX_RENEWABLE_CACHE_DIR`, `ICERX_RENEWABLE_TTL_SECONDS`
  and `ICERX_RENEWABLE_MAX_STALE_SECONDS`. Default directory:
  `$XDG_CACHE_HOME/icerx/renewable` or `~/.cache/icerx/renewable` on Unix
  and `%LOCALAPPDATA%/icerx/renewable` on Windows.
- For a reproducible archival run use both
  `--generation-snapshot generation.csv --capacity-snapshot capacity.csv`.
  Snapshots are labeled and do not modify the live cache.

## Real case: U.S. utility-scale renewables, 2024–2025

| Metric | 2024 | 2025 |
| --- | ---: | ---: |
| Solar net summer capacity (GW) | 123.452 | 153.350 |
| Solar net generation (TWh) | 219.834 | 295.671 |
| Wind net summer capacity (GW) | 152.097 | 159.032 |
| Wind net generation (TWh) | 451.904 | 464.391 |
| Wind + solar share of generation | 15.591% | 17.159% |

These EIA observations were checked on 2026-12-20 and may be revised.
Wind and solar's combined generation share rose by **1.569 percentage points**.
The capacity increases of **29.898 GW** for solar and **6.935 GW** for wind
describe the change in net summer capability, not equipment orders or the
sum of new installations. Generation changes describe realized output, not
causation or future returns.

Sources: [EIA MER Table 7.2a](https://www.eia.gov/totalenergy/data/browser/?tbl=T07.02A),
[EIA MER Table 7.7a](https://www.eia.gov/totalenergy/data/browser/?tbl=T07.07A),
[EIA scope and units](https://www.eia.gov/totalenergy/data/monthly/pdf/sec7.pdf).
See [DATA.md](DATA.md) for units and limitations. Small-scale rooftop solar PV
is excluded; this is national generation analysis, not plant-level,
manufacturing, or investment advice.

Comparison CSV includes retrieval time, data status, and both EIA source URLs. A blank percentage change means the starting generation was zero; share changes are in percentage points.

## Renewable research terminal / 可再生能源研究台

```sh
python -m pip install .
renewable-dashboard
```

Open <http://127.0.0.1:8000/>. The default page uses a fixed EIA reference acquired
on 2026-12-21, with 20 joined annual U.S. utility-scale observations (2006–2025).
It needs no API key, network, or pre-existing cache after installation. Choose
“Current service” in the dataset selector to use the original live/cache service.
The terminal separates observed year-end net summer capability (GW), annual net
generation (TWh), and generation share (%). The chart plots the share, not capacity.
The table and CSV share the selected date window.

启动后打开上面的本机地址。默认显示项目内置的 EIA 固定资料，不需要 API Key、
网络或预先缓存；选择 “Current service” 可查询原有实时/缓存数据。表格区分容量（GW）、
年发电量（TWh）和发电占比（%）。网页可按年份筛选、查看来源并下载 CSV。

- `GET /api/v1/reference/provenance`: acquisition timestamp, joined year range,
  original input URLs, sizes, and SHA-256 digests.
- `GET /api/v1/reference/observations` (and `.csv`): fixed data with optional
  `from_year` and `to_year`; without bounds the latest five years are selected.
- `/planning` and `POST /api/v1/planning`: separate hypothetical capacity-to-energy
  calculator. This is not EIA history, deployment guidance or a production forecast.
  模型输入由使用者提供，只作敏感性算例；不推断设备商、项目、收益或电网可靠性。

```sh
renewable-planning --year 2028 --wind-gw 10 --solar-gw 10 --wind-factor-pct 35 --solar-factor-pct 20
```

The calculation is capacity in GW × calendar hours × factor as a fraction ÷ 1,000,
yielding TWh. Leap years use 8,784 hours. Existing CLI and `/api/v1/observations`
and `/api/v1/compare` semantics are unchanged. This is national utility-scale supply
and output only; it does not measure equipment supply chains or individual assets.
