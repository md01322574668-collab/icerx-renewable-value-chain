import { useLocale } from '../i18n'
import { type Assumptions, type EconomicsAssumptions, hoursInYear } from '../model'
import { fmt, type Mode, Panel } from '../shared'
type Control = {
  key: Exclude<keyof Assumptions, keyof EconomicsAssumptions>
  label: string
  unit: string
  min: number
  max: number
  step: number
}
const controls: Control[] = [
  { key: 'load_mw', label: 'Continuous IT / campus load', unit: 'MW', min: 10, max: 2000, step: 10 },
  { key: 'target_clean_pct', label: 'Annual clean-energy target', unit: '%', min: 0, max: 100, step: 1 },
  { key: 'solar_share_pct', label: 'Solar share of gross generation', unit: '%', min: 0, max: 100, step: 1 },
  { key: 'solar_cf_pct', label: 'Solar capacity factor', unit: '%', min: 1, max: 50, step: 1 },
  { key: 'wind_cf_pct', label: 'Wind capacity factor', unit: '%', min: 1, max: 70, step: 1 },
  { key: 'bess_hours', label: 'Battery duration', unit: 'h', min: 1, max: 24, step: 1 },
  { key: 'storage_share_pct', label: 'Target energy served through storage', unit: '%', min: 0, max: 100, step: 1 },
  { key: 'roundtrip_efficiency_pct', label: 'Storage round-trip efficiency', unit: '%', min: 1, max: 100, step: 1 },
  { key: 'curtailment_pct', label: 'Assumed gross curtailment', unit: '%', min: 0, max: 80, step: 1 },
]
export function ScenarioControls({
  a,
  change,
  optional,
  mode,
  loading,
  run,
}: {
  a: Assumptions
  change: (key: keyof Assumptions, val: number) => void
  optional: (key: keyof EconomicsAssumptions, value: string) => void
  mode: Mode
  loading: boolean
  run: () => void
}) {
  const { t } = useLocale()
  return (
    <Panel title={t('Assumptions')} kicker={t('Change the inputs')}>
      <div className="sliders">
        {controls.map((c) => (
          <label key={c.key}>
            <span>
              {t(c.label)}
              <b>
                {fmt(a[c.key], 1)} {c.unit}
              </b>
            </span>
            <input
              type="range"
              min={c.min}
              max={c.max}
              step={c.step}
              value={a[c.key]}
              onChange={(e) => change(c.key, Number(e.target.value))}
              aria-label={t(c.label)}
            />
            <span className="range-end">
              <small>
                {c.min} {c.unit}
              </small>
              <small>
                {c.max} {c.unit}
              </small>
            </span>
          </label>
        ))}
      </div>
      <label className="year-label">
        {t('Scenario year')}
        <select value={a.year} onChange={(e) => change('year', Number(e.target.value))}>
          <option>2025</option>
          <option>2026</option>
          <option>2027</option>
          <option>2028</option>
          <option>2030</option>
        </select>
      </label>
      <p className="caption">
        {hoursInYear(a.year).toLocaleString()} {t('hours · Gregorian calendar')}
      </p>
      <details className="economics-form">
        <summary>{t('Optional costs & emissions assumptions')}</summary>
        <p className="caption">
          {t(
            'No defaults: enter low/high pairs for installed cost, finance pair and both emission intensities only if applicable. These are user assumptions, not market data.',
          )}
        </p>
        <div className="form-grid">
          {(
            [
              ['solar_capex_low_usd_per_kw', 'Solar CAPEX low · USD/kW'],
              ['solar_capex_high_usd_per_kw', 'Solar CAPEX high · USD/kW'],
              ['wind_capex_low_usd_per_kw', 'Wind CAPEX low · USD/kW'],
              ['wind_capex_high_usd_per_kw', 'Wind CAPEX high · USD/kW'],
              ['bess_capex_low_usd_per_kwh', 'Battery CAPEX low · USD/kWh'],
              ['bess_capex_high_usd_per_kwh', 'Battery CAPEX high · USD/kWh'],
              ['annual_fixed_opex_usd', 'Fixed OPEX · USD/year'],
              ['variable_opex_usd_per_mwh', 'Variable OPEX · USD/MWh'],
              ['discount_rate_pct', 'Discount rate · %'],
              ['asset_lifetime_years', 'Asset life · years'],
              ['displaced_grid_emissions_kgco2_per_mwh', 'Grid intensity · kg CO₂/MWh'],
              ['renewable_emissions_kgco2_per_mwh', 'Renewable intensity · kg CO₂/MWh'],
            ] as [keyof EconomicsAssumptions, string][]
          ).map(([key, label]) => (
            <label key={key}>
              {label}
              <input
                type="number"
                min="0"
                step="any"
                value={a[key] ?? ''}
                onChange={(e) => optional(key, e.target.value)}
                placeholder={t('Optional')}
              />
            </label>
          ))}
        </div>
      </details>
      {mode === 'connected' && (
        <button className="primary" disabled={loading} onClick={() => run()}>
          {loading ? 'Running…' : 'Run connected scenario'}
        </button>
      )}
    </Panel>
  )
}
