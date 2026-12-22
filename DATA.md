# Provenance and transformations

- U.S. EIA Monthly Energy Review Table 7.2a: utility-scale wind net generation
  (WYETPUS), solar net generation (SOETPUS), and all-source utility-scale
  total net generation (ELETPUS). Million kWh ÷ 1,000 = TWh.
- U.S. EIA Monthly Energy Review Table 7.7a: wind net summer capacity
  (WYGBPUS) and solar net summer capacity (SOGBPUS). Million kW = GW.
- The CSV suffix 13 is the EIA annual record, distinct from January–December
  monthly records. The report joins calendar years with all required numeric
  observations; percentage share uses EIA total for the same year. Growth is
  compared to the preceding calendar year when available.
- Utility-scale means facilities with combined nameplate capacity at least
  1 MW; small-scale solar PV is excluded. EIA may revise source values.
- Net summer capacity is EIA-rated available summer capability, not net
  installations, annual mean equipment availability, or electricity output.
  The EIA observational table therefore does not infer actual capacity factors,
  dispatch, trade, project stocks, bills of materials, or investment returns.
  Separate scenario calculations use explicit operator assumptions.
- Output JSON preserves retrieval time and upstream Last-Modified, which can
  be absent. Retrieval time does not imply recency of observations.
- Test rows are invented numbers solely for offline parser tests. No upstream
  files are redistributed in the repository.

## Bundled reference (terminal default)

`src/renewable_assets/eia-reference.json` was produced from the two official tables
acquired on 2026-12-21 at 10:17:41 UTC, using the existing annual aggregation parser
and retaining the last 20 joined years, 2006–2025. The source response URLs and
SHA-256/byte counts describe the downloaded source CSVs, not the bundled JSON.
The source CSVs are not redistributed; the normalized aggregate is. These are
snapshot observations, not live results, historical revisions, or a claim that
acquisition time is the observation date. Select the current service to refresh
from the public EIA endpoints.

To reproduce from the same verified source downloads, run
`python tools/freeze_reference.py --generation T07.02A.csv --capacity T07.07A.csv --acquired-utc 2026-12-21T10:17:41Z --output eia-reference-check.json`.
The generator never fetches or overwrites files. Compare the original input hashes
and the generated JSON before replacing a published reference.

## V3 evidence and scenario contracts

The new package retains the existing EIA fixed reference and v1 contracts.
V2 interfaces distinguish observed records, compatible comparisons, hypothetical
scenarios and audits. Quantitative records preserve their source identity,
statistical scope, source acquisition and unit information; missing data are
explicit and never silently filled with zero.

A raw-source SHA-256 identifies retrieved bytes; a normalized artifact needs its
own integrity check. These are data-lineage checks, not signatures from the
provider. JSON numbers from the legacy v1 contract remain compatible; the v2
research domain uses Decimal arithmetic and serializes high-precision values
as strings. Use the source's underlying precision when comparing results.

The scenario model estimates annual energy from an operator-defined demand,
target renewable fraction, wind/solar weights and capacity-factor assumptions.
Storage energy/power, curtailment and efficiency assumptions are modeled
separately. Estimated financial and emissions values require explicit input
assumptions or clearly attributed supported benchmarks. No actual hourly
dispatch, facility-level data, grid reliability guarantee or investment result
is inferred from an annual aggregate.

### Ember global electricity reference

Attribution: **Ember — Yearly Electricity Data**, selected and normalized by
icerx. [Dataset](https://ember-energy.org/data/yearly-electricity-data/) ·
[Data Explorer and license notice](https://ember-energy.org/data/electricity-data-explorer/) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The 2026-07 wide-schema source response was retrieved on 2026-12-22 at
08:39:57 UTC:
`https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv`,
16,149,413 bytes, SHA-256
`130295933e12e7918c64a998b71aef07e7c139d470b1c0f520a937a1767b3f81`.
The repository contains a transformed subset
`src/icerx_renewable/assets/ember-reference.json`, not the original CSV.

Scope: 22 selected reported countries/economies (20 ranked by their supplied
2025 total generation plus Italy and Poland), and Ember's own World aggregate.
The 23 areas cover 2000–2025. The World total is supplied by Ember, not
computed by adding the selected countries. Selected records preserve the
reported Wind, Solar, Wind and solar, Total generation and Demand rows.
Included columns retain the provider's TWh, generation-share %, reported
capacity GW, annual change, total emissions MtCO2e, emissions intensity
gCO2e/kWh and electricity demand definition. Missing or unavailable fields
are null. No EIA net summer capacity aliases are assigned to Ember's capacity
measure. Country comparisons use the same Ember statistical scope and units.
The transformation is selection and normalization, not independent
reconstruction or verification of the provider's original statistics.

### 2025 Annual Technology Baseline (ATB)

Attribution: National Laboratory of the Rockies (NLR, formerly NREL),
2025 Annual Technology Baseline, U.S. DOE open-data catalog.
[Documentation and 2023 USD basis](https://atb.nlr.gov/electricity/2025/index) ·
[DOI/data catalog](https://catalog.data.gov/dataset/2025-annual-technology-baseline-atb-cost-and-performance-data-for-electricity-generation-t) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The source Parquet file
`https://oedi-data-lake.s3.amazonaws.com/ATB/electricity/parquet/2025/v2.0.0/ATBe.parquet`
was acquired 2026-12-22 at 08:40:40 UTC, 9,193,709 bytes,
SHA-256 `c380220b472b7832d864afe9dd15d6c748aee0a7f58a6ffc26d89261413502b4`.
The transformed reference `src/icerx_renewable/assets/atb-reference.json`
contains 168 selected source records for representative utility PV class 5
tracking, land wind class 4 tech 1, offshore wind class 3 fixed-bottom (30-year),
and 4h BESS lithium-ion (20-year); R&D case, three advancement scenarios, and
2025/2030/2040/2050. Metrics preserve source units (BESS CAPEX per kW,
not per kWh) and missing metrics. These are published model assumptions or
estimates/projections, not observed construction prices or project outcomes.

### EIA planned utility-scale additions and retirements

Source: [Electric Power Annual Table 4.5](https://www.eia.gov/electricity/annual/html/epa_04_05.html)
and [EIA reuse terms](https://www.eia.gov/about/copyrights_reuse.php).
The captured national wind/solar planned additions/retirements for 2026–2030
refer to plans as of December 31, 2025, published October 21, 2026. The official
HTML (50,332 B, captured 2026-12-22 at 08:43:47 UTC) has SHA-256
`d335f444d0374fa2bbe968c690f9bcebb04348c42c40febfcd3be36651c38566`.
The normalized `src/icerx_renewable/assets/pipeline-reference.json` selects
12 national rows, converts MW to GW, preserves “--” as unavailable, and
explicitly labels the records as planned. The 2026–2030 published planned
additions total 25.9166 GW wind and 137.9253 GW solar. These are plans, not
realized additions, observed generation, individual site data, construction
progress, queue duration, or inferred BESS projects.
