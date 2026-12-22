import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Source, numeric } from './model'
import { fmt, Panel, Metric, SourceList } from './shared'
type BenchmarkRef = {
  source: Source & { attribution: string; license_url: string }
  records: {
    display_name: string
    parameter: string
    value: string
    unit: string
    year: number
    scenario: string
    currency_basis: string
  }[]
}
type PipelineRef = {
  source: Source & { attribution: string }
  plans_as_of: string
  publication_date: string
  records: { period: string; technology: string; planned_additions_net_summer_gw: string | null }[]
}
export function ReferenceLayers() {
  const { t } = useLocale()
  const [benchmark, setBenchmark] = useState<BenchmarkRef | null>(null),
    [pipeline, setPipeline] = useState<PipelineRef | null>(null),
    [year, setYear] = useState(2025),
    [path, setPath] = useState('Moderate'),
    [err, setErr] = useState('')
  useEffect(() => {
    let alive = true
    Promise.all([import('../../src/icerx_renewable/assets/atb-reference.json'), import('../../src/icerx_renewable/assets/pipeline-reference.json')])
      .then(([a, p]) => {
        if (alive) {
          setBenchmark(a.default as BenchmarkRef)
          setPipeline(p.default as PipelineRef)
        }
      })
      .catch((e) => alive && setErr(e.message))
    return () => {
      alive = false
    }
  }, [])
  if (err)
    return (
      <div role="alert" className="notice error">
        {err}
      </div>
    )
  if (!benchmark || !pipeline) return <div className="loading">{t('Loading separate reference layers…')}</div>
  const capex = benchmark.records.filter((r) => r.year === year && r.scenario === path && r.parameter === 'CAPEX')
  const years = ['2026', '2027', '2028', '2029', '2030'],
    plans = years.map((y) => ({
      year: y,
      wind: pipeline.records.find((r) => r.period === y && r.technology === 'wind')?.planned_additions_net_summer_gw ?? null,
      solar: pipeline.records.find((r) => r.period === y && r.technology === 'solar')?.planned_additions_net_summer_gw ?? null,
    }))
  const sum = plans.every((r) => r.wind !== null && r.solar !== null) ? plans.reduce((n, r) => n + numeric(r.wind) + numeric(r.solar), 0) : null
  return (
    <div className="dashboard-grid">
      <Panel title={t('ATB representative technology benchmarks')} kicker={t('L1 · modeled costs')}>
        <div className="scenario-banner">
          <span>{t('Modeled estimates · not observed prices')}</span>
          <small>{t('Constant 2023 USD')}</small>
        </div>
        <div className="form-grid inline layer-select">
          <label>
            {t('Model year')}
            <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {[2025, 2030, 2040, 2050].map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label>
            {t('Scenario')}
            <select value={path} onChange={(e) => setPath(e.target.value)}>
              {['Conservative', 'Moderate', 'Advanced'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="data-rows">
          {capex.map((r) => (
            <div key={r.display_name}>
              <b>{r.display_name}</b>
              <strong>
                {fmt(r.value)} {r.unit}
              </strong>
            </div>
          ))}
        </div>
        <p className="caption">
          {t('Technology CAPEX in model source units. BESS here is per kW, not per kWh; no automatic substitution into the separate scenario.')}
          {benchmark.source.attribution} ·{' '}
          <a href={benchmark.source.license_url} target="_blank" rel="noreferrer">
            {t('CC BY 4.0')}
          </a>
          .
        </p>
        <SourceList sources={[benchmark.source]} />
      </Panel>
      <Panel title={t('Survey-reported wind + solar additions')} kicker={t('L2 · planned, not actual')}>
        <div className="metrics two">
          <Metric
            title={t('2026–2030 published plans')}
            value={fmt(sum, 4)}
            unit="GW"
            detail={`Survey date ${pipeline.plans_as_of}`}
            accent="amber"
          />
        </div>
        <div className="data-rows">
          {plans.map((p) => (
            <div key={p.year}>
              <b>{p.year}</b>
              <span>
                {t('Wind')}
                {fmt(p.wind)} GW
              </span>
              <span>
                {t('Solar')}
                {fmt(p.solar)} GW
              </span>
            </div>
          ))}
        </div>
        <p className="caption">
          {t(
            'EIA Electric Power Annual Table 4.5. These are survey-reported plans, not construction commitments, measured build-outs or interconnection queue duration. Plans can change.',
          )}
        </p>
        <SourceList sources={[pipeline.source]} />
      </Panel>
    </div>
  )
}
