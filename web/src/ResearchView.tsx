import { useEffect, useRef, useState } from 'react'
import { getEmber } from './ember'
import { defaults, simulate } from './model'
import { type Mode, Panel, SourceList, download } from './shared'
import { useLocale } from './i18n'
type Evidence = {
  source_id: string
  region: string
  year: number | null
  metric: string
  value: string
  unit: string
  scope: string
  sources: { sha256?: string; provider?: string; dataset_id?: string }[]
}
type Result = {
  report: string
  narrative_summary?: string
  evidence: Evidence[]
  stages: { role: string; status: string }[]
  mode?: 'model' | 'deterministic'
}
const presets = [
  'Compare China, US, and Germany solar generation 2020-2025',
  'Model a hypothetical 500 MW AI data center wind, solar and storage scenario',
  'Global 2025 wind and solar generation share and emissions intensity',
] as const
const reports = [
  'Frozen preset: solar electricity generation in CN, US, DE during 2020–2025. Same Ember all-sector edition.',
  'Frozen scenario: 500 MW continuous load, default annual assumptions. Hypothetical browser calculation, not an observation.',
  'Frozen preset: Global 2025 wind/solar generation shares and reported electricity emissions intensity. Ember all-sector edition.',
] as const
async function offlinePreset(preset: number): Promise<Result> {
  const evidence: Evidence[] = []
  const add = (record: Omit<Evidence, 'source_id'>) => evidence.push({ ...record, source_id: 'E' + (evidence.length + 1) })
  if (preset === 1) {
    const calc = simulate(defaults)
    for (const [metric, unit] of [
      ['demand_twh', 'TWh'],
      ['clean_target_twh', 'TWh'],
      ['solar_capacity_gw', 'GW'],
      ['wind_capacity_gw', 'GW'],
      ['bess_power_gw', 'GW'],
      ['bess_energy_gwh', 'GWh'],
    ] as const)
      add({ region: 'hypothetical', year: null, metric, value: String(calc[metric]), unit, scope: 'ASSUMPTION / NOT OBSERVED', sources: [] })
  } else {
    const snapshot = await getEmber(),
      sources = [{ ...snapshot.source, sha256: snapshot.source.sha256 ?? undefined }]
    if (preset === 0) {
      for (const region of ['CN', 'US', 'DE'])
        for (const row of snapshot.regions[region].observations.filter((r) => r.year >= 2020 && r.year <= 2025)) {
          if (row.solar.generation_twh !== null)
            add({
              region,
              year: row.year,
              metric: 'solar.generation_twh',
              value: String(row.solar.generation_twh),
              unit: 'TWh',
              scope: 'all-sectors',
              sources,
            })
        }
    } else {
      const row = snapshot.regions.GLOBAL.observations.find((r) => r.year === 2025)
      if (row)
        for (const [metric, value, unit] of [
          ['wind.generation_share_pct', row.wind.generation_share_pct, '%'],
          ['solar.generation_share_pct', row.solar.generation_share_pct, '%'],
          ['wind_and_solar_generation_share_pct', row.wind_and_solar_generation_share_pct, '%'],
          ['emissions_intensity_gco2e_per_kwh', row.emissions_intensity_gco2e_per_kwh, 'gCO2e/kWh'],
        ] as const)
          if (value !== null) add({ region: 'GLOBAL', year: 2025, metric, value: String(value), unit, scope: 'all-sectors', sources })
    }
  }
  return {
    report: reports[preset],
    evidence,
    stages: [
      { role: 'preset', status: 'complete' },
      { role: 'evidence', status: evidence.length ? 'complete' : 'no_evidence' },
    ],
    mode: 'deterministic',
  }
}
export function ResearchView({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const [preset, setPreset] = useState(0),
    [question, setQuestion] = useState<string>(presets[0]),
    [modelMode, setModelMode] = useState<'deterministic' | 'model'>('deterministic'),
    [result, setResult] = useState<Result | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [analytics, setAnalytics] = useState<unknown>(null),
    [highlight, setHighlight] = useState('')
  const request = useRef<AbortController | null>(null),
    rowsRef = useRef(new Map<string, HTMLTableRowElement>())
  useEffect(() => {
    request.current?.abort()
    setResult(null)
    setModelMode('deterministic')
    setError('')
    setBusy(false)
    setAnalytics(null)
    return () => request.current?.abort()
  }, [mode])
  async function aggregate() {
    setError('')
    try {
      const response = await fetch('/api/v2/analytics/summary', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ regions: ['CN', 'US', 'DE'], from_year: 2020, to_year: 2025 }),
        redirect: 'error',
        signal: AbortSignal.timeout(30000),
      })
      if (!response.ok) throw new Error('Optional analytics integration unavailable')
      setAnalytics(await response.json())
    } catch {
      setError('Optional analytics integration unavailable')
    }
  }
  async function run() {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    setResult(null)
    setHighlight('')
    try {
      const next =
        mode === 'offline'
          ? await offlinePreset(preset)
          : await (async () => {
              const response = await fetch('/api/v2/research', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question, mode: modelMode }),
                redirect: 'error',
                signal: AbortSignal.any([controller.signal, AbortSignal.timeout(120000)]),
              })
              if (!response.ok) throw new Error('Research request failed; no alternate answer substituted.')
              const data = (await response.json()) as Result
              if (!Array.isArray(data.evidence) || !Array.isArray(data.stages) || typeof data.report !== 'string')
                throw new Error('Invalid research result contract')
              return data
            })()
      if (!controller.signal.aborted) setResult(next)
    } catch {
      if (!controller.signal.aborted) setError('Research request failed; no alternate answer substituted.')
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  function choose(i: number) {
    request.current?.abort()
    setBusy(false)
    setPreset(i)
    setQuestion(t(presets[i]))
    setResult(null)
    setHighlight('')
    setError('')
  }
  function cite(id: string) {
    setHighlight(id)
    rowsRef.current.get(id)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    rowsRef.current.get(id)?.focus({ preventScroll: true })
  }
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">05 / {t('Evidence research')}</span>
          <h1>{t('Source-grounded research desk')}</h1>
          <p>{t('Research questions are resolved against bounded reference evidence; offline mode uses fixed, labelled demonstrations.')}</p>
        </div>
      </div>
      <Panel title={t('Research query')}>
        <div className="sample-row">
          {presets.map((q, i) => (
            <button key={q} className={preset === i ? 'selected' : ''} onClick={() => choose(i)}>
              {t(q)}
            </button>
          ))}
        </div>
        <textarea
          aria-label={t('Research question')}
          rows={3}
          value={mode === 'offline' ? t(presets[preset]) : question}
          disabled={mode === 'offline'}
          onChange={(e) => {
            setQuestion(e.target.value)
            setResult(null)
          }}
          maxLength={2000}
        />
        {mode === 'connected' && (
          <div className="research-mode">
            <label>
              {t('Research mode')}{' '}
              <select
                aria-label={t('Research mode')}
                value={modelMode}
                onChange={(e) => {
                  request.current?.abort()
                  setBusy(false)
                  setResult(null)
                  setModelMode(e.target.value === 'model' ? 'model' : 'deterministic')
                }}
              >
                <option value="deterministic">{t('Deterministic')}</option>
                <option value="model">{t('Model-assisted (BYOK)')}</option>
              </select>
            </label>
            <p className="caption">{t('Model mode uses the operator-configured provider only when explicitly selected.')}</p>
          </div>
        )}
        <button className="primary" onClick={run} disabled={busy || !question.trim()}>
          {busy ? t('Computing…') : mode === 'offline' ? t('Run frozen example') : t('Run research')}
        </button>
        {error && <p role="alert">{t(error)}</p>}
      </Panel>
      {mode === 'connected' && (
        <Panel title={t('Reported-year DuckDB summary')}>
          <button onClick={aggregate}>{t('Aggregate comparable 2020–2025 references')}</button>
          {analytics ? (
            <button onClick={() => download('icerx-analytics.json', JSON.stringify(analytics, null, 2), 'application/json')}>
              {t('Download summary with coverage')}
            </button>
          ) : null}
        </Panel>
      )}
      {result && (
        <Panel title={t('Evidence and workflow')}>
          <div className="sample-row">
            {result.stages.map((s) => (
              <span className="chip" key={s.role}>
                {t(s.role)}: {t(s.status)}
              </span>
            ))}
          </div>
          {result.narrative_summary && (
            <div className="narrative-summary">
              <h3>{t('Model-assisted narrative · numeric citations checked')}</h3>
              <p>
                {result.narrative_summary.split(/(\[E\d{1,3}\])/g).map((part, i) => {
                  const id = part.match(/^\[(E\d{1,3})\]$/)?.[1]
                  return id && result.evidence.some((e) => e.source_id === id) ? (
                    <button className="evidence-link" key={i} onClick={() => cite(id)} aria-label={t('Show evidence') + ' ' + id}>
                      {part}
                    </button>
                  ) : (
                    <span key={i}>{part}</span>
                  )
                })}
              </p>
            </div>
          )}
          <p style={{ whiteSpace: 'pre-wrap' }}>{mode === 'offline' ? t(result.report) : result.report}</p>
          <div style={{ overflow: 'auto', maxHeight: 340 }}>
            <table>
              <thead>
                <tr>
                  {['ID', 'Region', 'Year', 'Metric', 'Value', 'Unit', 'Scope', 'SHA-256'].map((k) => (
                    <th key={k}>{t(k)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.evidence.map((e) => (
                  <tr
                    key={e.source_id}
                    ref={(node) => {
                      if (node) rowsRef.current.set(e.source_id, node)
                      else rowsRef.current.delete(e.source_id)
                    }}
                    tabIndex={-1}
                    className={highlight === e.source_id ? 'evidence-highlight' : undefined}
                  >
                    <td>{e.source_id}</td>
                    <td>{t(e.region)}</td>
                    <td>{e.year ?? '—'}</td>
                    <td>{t(e.metric)}</td>
                    <td>{e.value}</td>
                    <td>{e.unit}</td>
                    <td>{t(e.scope)}</td>
                    <td>
                      <code>{e.sources[0]?.sha256?.slice(0, 12) ?? '—'}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceList sources={result.evidence.find((e) => e.sources.length)?.sources ?? []} />
          <button onClick={() => download('icerx-research.json', JSON.stringify(result, null, 2), 'application/json')}>
            {t('Download evidence JSON')}
          </button>
        </Panel>
      )}
    </>
  )
}
