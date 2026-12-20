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
