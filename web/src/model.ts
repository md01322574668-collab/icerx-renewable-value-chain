import Decimal from 'decimal.js-light'
Decimal.set({ precision: 28 })
export type Numeric = number | string
export type Technology = {
  generation_twh: Numeric
  generation_share_pct: Numeric
  generation_yoy_change_pct: Numeric | null
  net_summer_capacity_gw: Numeric
  net_summer_capacity_change_gw: Numeric | null
}
export type Observation = {
  year: number
  total_generation_twh: Numeric
  wind_and_solar_generation_share_pct: Numeric
  solar: Technology
  wind: Technology
}
export type Source = {
  provider?: string
  dataset_id?: string
  mode?: string
  source_url?: string
  sha256?: string | null
  retrieved_utc?: string | null
  url?: string
  bytes?: number
}
export type Envelope<T> = {
  kind: string
  region: string
  scope: string
  methodology_note: string
  warnings: string[]
  sources: Source[]
  data: T
}
export type Reference = {
  acquired_utc: string
  generation_input: { url: string; sha256: string; bytes: number }
  capacity_input: { url: string; sha256: string; bytes: number }
  dataset: { observations: Observation[] }
}
export const numeric = (x: unknown): number => {
  if ((typeof x !== 'number' && typeof x !== 'string') || (typeof x === 'string' && !x.trim())) throw new Error('Numeric contract mismatch')
  const n = Number(x)
  if (!Number.isFinite(n)) throw new Error('Invalid numeric value')
  return n
}
export function validatedRows(input: unknown): Observation[] {
  if (!Array.isArray(input) || !input.length || input.length > 100) throw new Error('No supported observations returned')
  let last = 0
  return input.map((row) => {
    if (!Number.isInteger(row.year) || row.year <= last || row.year < 1949 || row.year > 2100) throw new Error('Invalid year order')
    last = row.year
    const t = (tech: Technology): Technology => {
      const out = {
        ...tech,
        generation_twh: numeric(tech.generation_twh),
        generation_share_pct: numeric(tech.generation_share_pct),
        net_summer_capacity_gw: numeric(tech.net_summer_capacity_gw),
      }
      if (out.generation_twh < 0 || out.net_summer_capacity_gw < 0 || out.generation_share_pct < 0 || out.generation_share_pct > 100)
        throw new Error('Out-of-range observation')
      return out
    }
    const total = numeric(row.total_generation_twh),
      share = numeric(row.wind_and_solar_generation_share_pct)
    if (total < 0 || share < 0 || share > 100) throw new Error('Out-of-range observation')
    const solar = t(row.solar),
      wind = t(row.wind)
    if (numeric(solar.generation_twh) + numeric(wind.generation_twh) > total + 0.000002) throw new Error('Unbalanced generation')
    return { year: row.year, total_generation_twh: total, wind_and_solar_generation_share_pct: share, solar, wind }
  })
}
export function referenceData(ref: Reference): Envelope<{ observations: Observation[] }> {
  return {
    kind: 'observed',
    region: 'US',
    scope: 'utility-scale',
    methodology_note: 'Net summer capacity (GW) and annual net generation (TWh), U.S. EIA MER. Small-scale rooftop solar is excluded.',
    warnings: [],
    sources: [
      {
        provider: 'U.S. EIA MER',
        dataset_id: 'T07.02A • Generation',
        source_url: ref.generation_input.url,
        sha256: ref.generation_input.sha256,
        retrieved_utc: ref.acquired_utc,
        mode: 'bundled-snapshot',
        bytes: ref.generation_input.bytes,
      },
      {
        provider: 'U.S. EIA MER',
        dataset_id: 'T07.07A • Capacity',
        source_url: ref.capacity_input.url,
        sha256: ref.capacity_input.sha256,
        retrieved_utc: ref.acquired_utc,
        mode: 'bundled-snapshot',
        bytes: ref.capacity_input.bytes,
      },
    ],
    data: { observations: validatedRows(ref.dataset.observations) },
  }
}
export function combined(r: Observation) {
  return {
    capacity: numeric(r.wind.net_summer_capacity_gw) + numeric(r.solar.net_summer_capacity_gw),
    generation: numeric(r.wind.generation_twh) + numeric(r.solar.generation_twh),
    share: numeric(r.wind_and_solar_generation_share_pct),
  }
}
export function compareRows(rows: Observation[], from: number, to: number) {
  const a = rows.find((r) => r.year === from),
    b = rows.find((r) => r.year === to)
  if (!a || !b || to <= from) throw new Error('Choose two available years in ascending order.')
  const m = (x: Technology, y: Technology) => ({
    generation_change_twh: numeric(y.generation_twh) - numeric(x.generation_twh),
    generation_change_pct: numeric(x.generation_twh) !== 0 ? 100 * (numeric(y.generation_twh) / numeric(x.generation_twh) - 1) : null,
    generation_share_change_pp: numeric(y.generation_share_pct) - numeric(x.generation_share_pct),
    net_summer_capacity_change_gw: numeric(y.net_summer_capacity_gw) - numeric(x.net_summer_capacity_gw),
  })
  return {
    from: a,
    to: b,
    wind: m(a.wind, b.wind),
    solar: m(a.solar, b.solar),
    wind_and_solar_share_change_pp: combined(b).share - combined(a).share,
  }
}
export type Comparison = ReturnType<typeof compareRows>
export type EconomicsAssumptions = {
  solar_capex_low_usd_per_kw?: number
  solar_capex_high_usd_per_kw?: number
  wind_capex_low_usd_per_kw?: number
  wind_capex_high_usd_per_kw?: number
  bess_capex_low_usd_per_kwh?: number
  bess_capex_high_usd_per_kwh?: number
  annual_fixed_opex_usd?: number
  variable_opex_usd_per_mwh?: number
  discount_rate_pct?: number
  asset_lifetime_years?: number
  displaced_grid_emissions_kgco2_per_mwh?: number
  renewable_emissions_kgco2_per_mwh?: number
}
export type Assumptions = EconomicsAssumptions & {
  load_mw: number
  target_clean_pct: number
  solar_share_pct: number
  solar_cf_pct: number
  wind_cf_pct: number
  bess_hours: number
  year: number
  roundtrip_efficiency_pct: number
  curtailment_pct: number
  storage_share_pct: number
}
export const defaults: Assumptions = {
  load_mw: 500,
  target_clean_pct: 80,
  solar_share_pct: 60,
  solar_cf_pct: 24,
  wind_cf_pct: 36,
  bess_hours: 4,
  year: 2025,
  roundtrip_efficiency_pct: 85,
  curtailment_pct: 0,
  storage_share_pct: 25,
}
export function hoursInYear(y: number) {
  return 365 * 24 + (y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0) ? 24 : 0)
}
export function simulate(a: Assumptions) {
  for (const x of Object.values(a)) if (!Number.isFinite(x)) throw new Error('All assumptions must be finite.')
  if (
    a.load_mw <= 0 ||
    a.load_mw > 100000 ||
    a.year < 1949 ||
    a.year > 2100 ||
    !Number.isInteger(a.year) ||
    a.solar_cf_pct <= 0 ||
    a.wind_cf_pct <= 0 ||
    a.roundtrip_efficiency_pct <= 0 ||
    a.curtailment_pct < 0 ||
    a.curtailment_pct >= 100 ||
    a.bess_hours < 0 ||
    a.bess_hours > 168
  )
    throw new Error('Assumptions are outside permitted bounds.')
  for (const x of [a.target_clean_pct, a.solar_share_pct, a.solar_cf_pct, a.wind_cf_pct, a.roundtrip_efficiency_pct, a.storage_share_pct])
    if (x < 0 || x > 100) throw new Error('Percentages must be 0–100.')
  if (a.target_clean_pct > 0 && a.storage_share_pct > 0 && a.bess_hours <= 0) throw new Error('Positive storage share requires a positive duration.')
  const h = hoursInYear(a.year),
    dec = (v: number) => new Decimal(v),
    pct = (v: number) => dec(v).div(100)
  const load = dec(a.load_mw).times(h).div(1000000),
    clean = load.times(pct(a.target_clean_pct)),
    deliveredD = clean.times(pct(a.storage_share_pct)),
    directD = clean.minus(deliveredD),
    storageD = deliveredD.div(pct(a.roundtrip_efficiency_pct)),
    afterD = directD.plus(storageD),
    grossD = afterD.div(dec(1).minus(pct(a.curtailment_pct))),
    solarD = grossD.times(pct(a.solar_share_pct)),
    windD = grossD.minus(solarD)
  const demand = load.toNumber(),
    target = clean.toNumber(),
    delivered = deliveredD.toNumber(),
    direct = directD.toNumber(),
    storage = storageD.toNumber(),
    after = afterD.toNumber(),
    gross = grossD.toNumber(),
    power = delivered > 0 ? dec(a.load_mw).times(pct(a.target_clean_pct)).div(1000).toNumber() : 0
  const solarCapacity = solarD
      .times(1000)
      .div(dec(h).times(pct(a.solar_cf_pct)))
      .toNumber(),
    windCapacity = windD
      .times(1000)
      .div(dec(h).times(pct(a.wind_cf_pct)))
      .toNumber(),
    energy = dec(power).times(a.bess_hours).toNumber()
  const pairs: [[number | undefined, number | undefined], string][] = [
    [[a.solar_capex_low_usd_per_kw, a.solar_capex_high_usd_per_kw], 'Solar CAPEX'],
    [[a.wind_capex_low_usd_per_kw, a.wind_capex_high_usd_per_kw], 'Wind CAPEX'],
    [[a.bess_capex_low_usd_per_kwh, a.bess_capex_high_usd_per_kwh], 'BESS CAPEX'],
  ]
  for (const [[low, high], label] of pairs)
    if ((low === undefined) !== (high === undefined) || (low !== undefined && high !== undefined && (low < 0 || high > 1e8 || low > high)))
      throw new Error(label + ' needs an ordered nonnegative pair.')
  for (const n of [
    a.annual_fixed_opex_usd,
    a.variable_opex_usd_per_mwh,
    a.displaced_grid_emissions_kgco2_per_mwh,
    a.renewable_emissions_kgco2_per_mwh,
  ])
    if (n !== undefined && (n < 0 || n > 1e8)) throw new Error('Cost and emissions assumptions must be nonnegative and at most 100 million.')
  if (
    (a.discount_rate_pct === undefined) !== (a.asset_lifetime_years === undefined) ||
    (a.discount_rate_pct !== undefined && (a.discount_rate_pct < 0 || a.discount_rate_pct > 100)) ||
    (a.asset_lifetime_years !== undefined &&
      (!Number.isInteger(a.asset_lifetime_years) || a.asset_lifetime_years < 1 || a.asset_lifetime_years > 100))
  )
    throw new Error('Discount rate (0–100%) and asset lifetime (1–100 years) must form a valid pair.')
  if ((a.displaced_grid_emissions_kgco2_per_mwh === undefined) !== (a.renewable_emissions_kgco2_per_mwh === undefined))
    throw new Error('Supply both emissions intensities or neither.')
  const sizes = [solarCapacity, windCapacity, energy],
    cost = (idx: number) => {
      const rates = pairs.map(([pair]) => pair[idx])
      if (sizes.some((s, i) => s > 0 && rates[i] === undefined)) return null
      return sizes.reduce((sum, s, i) => sum + s * (rates[i] ?? 0) * 1e6, 0)
    }
  const low = cost(0),
    high = cost(1),
    rate = (a.discount_rate_pct ?? 0) / 100,
    years = a.asset_lifetime_years
  const crf = years === undefined ? null : rate === 0 ? 1 / years : (rate * (1 + rate) ** years) / ((1 + rate) ** years - 1)
  const annualOpex =
    a.annual_fixed_opex_usd === undefined || a.variable_opex_usd_per_mwh === undefined
      ? null
      : a.annual_fixed_opex_usd + a.variable_opex_usd_per_mwh * gross * 1e6
  const lcoeLow = low === null || crf === null || annualOpex === null || target === 0 ? null : (low * crf + annualOpex) / (target * 1e6)
  const lcoeHigh = high === null || crf === null || annualOpex === null || target === 0 ? null : (high * crf + annualOpex) / (target * 1e6)
  const avoided =
    a.displaced_grid_emissions_kgco2_per_mwh === undefined || a.renewable_emissions_kgco2_per_mwh === undefined
      ? null
      : (target * a.displaced_grid_emissions_kgco2_per_mwh - gross * a.renewable_emissions_kgco2_per_mwh) / 1000
  return {
    demand_twh: demand,
    clean_target_twh: target,
    gross_generation_twh: gross,
    solar_capacity_gw: solarCapacity,
    wind_capacity_gw: windCapacity,
    bess_power_gw: power,
    bess_energy_gwh: energy,
    bess_equivalent_cycles: energy ? (delivered * 1000) / energy : 0,
    curtailment_twh: gross - after,
    storage_losses_twh: storage - delivered,
    direct_clean_twh: direct,
    bess_delivered_twh: delivered,
    grid_residual_twh: demand - target,
    capex_low_usd: low,
    capex_high_usd: high,
    lcoe_low_usd_per_mwh: lcoeLow,
    lcoe_high_usd_per_mwh: lcoeHigh,
    lcoe_usd_per_mwh: lcoeLow === null || lcoeHigh === null ? null : (lcoeLow + lcoeHigh) / 2,
    emissions_avoided_mtco2: avoided,
  }
}
export type Scenario = { [K in keyof ReturnType<typeof simulate>]: Numeric | null }
export const auditMetrics = [
  ['solar.generation_twh', 'Solar generation', 'TWh'],
  ['wind.generation_twh', 'Wind generation', 'TWh'],
  ['solar.net_summer_capacity_gw', 'Solar summer capacity', 'GW'],
  ['wind.net_summer_capacity_gw', 'Wind summer capacity', 'GW'],
  ['solar.generation_share_pct', 'Solar generation share', '%'],
  ['wind.generation_share_pct', 'Wind generation share', '%'],
  ['wind_and_solar_generation_share_pct', 'Combined generation share', '%'],
  ['total_generation_twh', 'Total generation', 'TWh'],
  ['solar.capacity_gw', 'Solar published capacity', 'GW'],
  ['wind.capacity_gw', 'Wind published capacity', 'GW'],
] as const
export type AuditClaim = { region: string; year: number; metric: string; value: string; unit: string; scope: string }
export type AuditVerdict = 'VERIFIED' | 'PARTIALLY_TRUE' | 'MISLEADING_UNIT' | 'CONTRADICTED' | 'UNVERIFIABLE'
export type AuditResult = {
  verdict: AuditVerdict
  claim: AuditClaim | null
  reason: string
  actual: { value: Numeric; unit: string; scope: string; region: string; year: number; metric: string } | null
  comparison: { normalized_value: Numeric; tolerance: Numeric; absolute_difference: Numeric } | null
  possible_matching_years?: number[]
  markdown: string
}
export function auditClaim(rows: Observation[], c: AuditClaim): AuditResult {
  return auditRows(rows, c, 'utility scale')
}
export function auditRows(rows: unknown[], c: AuditClaim, expectedScope: string): AuditResult {
  const metric = auditMetrics.find((m) => m[0] === c.metric),
    row = rows.find((r) => r && typeof r === 'object' && (r as { year?: number }).year === c.year) as Record<string, unknown> | undefined
  const result = (
    verdict: AuditVerdict,
    reason: string,
    actual: AuditResult['actual'] = null,
    comparison: AuditResult['comparison'] = null,
  ): AuditResult => ({
    verdict,
    claim: c,
    reason,
    actual,
    comparison,
    markdown: [
      '# ICERX structured claim audit',
      verdict,
      reason,
      actual ? `Reference: ${actual.value} ${actual.unit}, ${actual.region} ${actual.year}, ${actual.scope}` : 'Reference unavailable.',
    ].join('\n\n'),
  })
  if (!metric) return result('UNVERIFIABLE', 'The requested metric is not supported.')
  const scales: Record<string, Record<string, number>> = {
    GW: { MW: 0.001, GW: 1, TW: 1000 },
    TWh: { MWh: 0.000001, GWh: 0.001, TWh: 1 },
    '%': { '%': 1 },
  }
  const scale = scales[metric[2]][c.unit]
  if (scale === undefined)
    return result('MISLEADING_UNIT', `A ${metric[1].toLowerCase()} claim requires ${metric[2]} or another unit of the same dimension.`)
  const aliases = expectedScope === 'utility scale' ? ['utility scale', 'utility-scale'] : ['all sectors', 'all-sectors', 'all_sectors']
  if (c.scope.trim() && !aliases.includes(c.scope))
    return result('UNVERIFIABLE', 'The requested scope differs from the available reference. It cannot be adjudicated from this source alone.')
  if (!row || (expectedScope === 'utility scale' && c.region !== 'US'))
    return result('UNVERIFIABLE', 'The requested region, metric or exact year is not present in the bundled reference.')
  let n: number
  try {
    n = numeric(c.value)
  } catch {
    return result('UNVERIFIABLE', 'Claim value must be finite.')
  }
  const [part, field] = c.metric.split('.')
  const raw = field ? (row[part] as Record<string, unknown> | undefined)?.[field] : row[part]
  if (raw === null || raw === undefined)
    return result('UNVERIFIABLE', 'The requested observation is missing in this reference and is not treated as zero.')
  let ref: number
  try {
    ref = numeric(raw)
  } catch {
    return result('UNVERIFIABLE', 'Reference value is invalid.')
  }
  const actual = { value: ref, unit: metric[2], scope: expectedScope, region: c.region, year: c.year, metric: c.metric }
  const normalized = n * scale,
    tolerance = Math.max(0.05, Math.abs(ref) * 0.005),
    difference = Math.abs(normalized - ref)
  const comparison = { normalized_value: normalized, tolerance, absolute_difference: difference }
  if (difference > tolerance && !c.scope.trim())
    return result('UNVERIFIABLE', 'Numeric mismatch without an explicit reference scope cannot contradict a wider claim.', actual, comparison)
  if (difference > tolerance)
    return result(
      'CONTRADICTED',
      'The normalized claim differs from the exact-year reference by more than the numeric tolerance.',
      actual,
      comparison,
    )
  if (!c.scope.trim())
    return result('PARTIALLY_TRUE', 'The numeric value matches within tolerance, but the statistical scope is missing.', actual, comparison)
  return result(
    'VERIFIED',
    'The numeric value, unit, region, year and explicit scope match the bundled reference within tolerance.',
    actual,
    comparison,
  )
}
export const fetchEnvelope = async <T>(url: string, kind: string, init?: RequestInit): Promise<Envelope<T>> => {
  const res = await fetch(url, {
    ...init,
    headers: { Accept: 'application/json', ...init?.headers },
    redirect: 'error',
    signal: AbortSignal.timeout(12000),
  })
  if (!res.ok) throw new Error(`Connected API returned HTTP ${res.status}. No example substituted.`)
  const env = (await res.json()) as Envelope<T>
  if (
    env.kind !== kind ||
    typeof env.region !== 'string' ||
    typeof env.scope !== 'string' ||
    !Array.isArray(env.sources) ||
    !Array.isArray(env.warnings) ||
    typeof env.methodology_note !== 'string' ||
    !env.data
  )
    throw new Error('Connected response does not match the expected evidence contract.')
  return env
}

// Convert the actual annual scenario capacities, not an unrelated illustrative fixture.
export function dispatchInputs(assumptions: Assumptions, scenario: Scenario) {
  const mega = (value: Numeric | null) => new Decimal(numeric(value)).times(1000).toNumber()
  return {
    load_mw: assumptions.load_mw,
    solar_capacity_mw: mega(scenario.solar_capacity_gw),
    wind_capacity_mw: mega(scenario.wind_capacity_gw),
    battery_power_mw: mega(scenario.bess_power_gw),
    battery_energy_mwh: mega(scenario.bess_energy_gwh),
    roundtrip_efficiency_pct: assumptions.roundtrip_efficiency_pct,
  }
}
