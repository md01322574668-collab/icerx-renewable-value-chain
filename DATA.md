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
  This tool therefore does not compute capacity factors, dispatch, trade,
  project stocks, bills of materials, or investment returns.
- Output JSON preserves retrieval time and upstream Last-Modified, which can
  be absent. Retrieval time does not imply recency of observations.
- Test rows are invented numbers solely for offline parser tests. No upstream
  files are redistributed in the repository.

## Bundled reference (terminal default)

`renewable_assets/eia-reference.json` was produced from the two official tables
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
