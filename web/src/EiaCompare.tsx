import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Envelope, type Observation, type Comparison, numeric, combined, validatedRows, compareRows, fetchEnvelope } from './model'
import { base, rows, fmt, signed, type Mode, download, Panel, Metric, SourceList, Provenance } from './shared'
export function EiaCompare({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const [from, setFrom] = useState(2020),
    [to, setTo] = useState(2025),
    [source, setSource] = useState('reference'),
    [res, setRes] = useState<Comparison>(() => compareRows(rows, 2020, 2025)),
    [evidence, setEvidence] = useState<Envelope<unknown>>({ ...base, kind: 'comparison' }),
    [err, setErr] = useState(''),
    [busy, setBusy] = useState(false)
  function run(a = from, b = to) {
    setErr('')
    if (b <= a) {
      setErr('Choose two supported years in ascending order.')
      return
    }
    if (mode === 'offline') {
      try {
        setRes(compareRows(rows, a, b))
        setEvidence({ ...base, kind: 'comparison' })
      } catch (e) {
        setErr(String(e))
      }
      return
    }
    setBusy(true)
    fetchEnvelope<{ from: Observation; to: Observation }>(`/api/v2/compare?region=US&source=${source}&from_year=${a}&to_year=${b}`, 'comparison')
      .then((r) => {
        setRes(compareRows(validatedRows([r.data.from, r.data.to]), a, b))
        setEvidence(r)
      })
      .catch((e) => setErr(e.message))
      .finally(() => setBusy(false))
  }
  useEffect(() => {
    run()
  }, [mode, source, from, to])
  const a = combined(res.from),
    b = combined(res.to)
  const lines = [
    {
      label: 'Wind capacity',
      unit: 'GW',
      from: numeric(res.from.wind.net_summer_capacity_gw),
      to: numeric(res.to.wind.net_summer_capacity_gw),
    },
    {
      label: 'Solar capacity',
      unit: 'GW',
      from: numeric(res.from.solar.net_summer_capacity_gw),
      to: numeric(res.to.solar.net_summer_capacity_gw),
    },
    {
      label: 'Wind generation',
      unit: 'TWh',
      from: numeric(res.from.wind.generation_twh),
      to: numeric(res.to.wind.generation_twh),
    },
    {
      label: 'Solar generation',
      unit: 'TWh',
      from: numeric(res.from.solar.generation_twh),
      to: numeric(res.to.solar.generation_twh),
    },
    { label: 'Wind + solar share', unit: '%', from: a.share, to: b.share },
  ]
  const exportResult = (format: 'csv' | 'json' | 'md') => {
    const payload = { ...evidence, data: res }
    if (format === 'json') {
      download('icerx-renewable-compare.json', JSON.stringify(payload, null, 2), 'application/json')
      return
    }
    const columns = ['Metric', 'Unit', String(res.from.year), String(res.to.year), 'Absolute change', 'Source SHA-256', 'Acquired UTC', 'Scope']
    const sourceStr = evidence.sources.map((s) => s.sha256 || 'Unavailable').join('; '),
      dates = evidence.sources.map((s) => s.retrieved_utc || 'Unavailable').join('; ')
    const items = lines.map((l) => [l.label, l.unit, String(l.from), String(l.to), String(l.to - l.from), sourceStr, dates, evidence.scope])
    if (format === 'csv')
      download(
        'icerx-renewable-compare.csv',
        [columns, ...items].map((r) => r.map((x) => '"' + x.replaceAll('"', '""') + '"').join(',')).join('\n'),
        'text/csv',
      )
    else
      download(
        'icerx-renewable-compare.md',
        [
          '# ICERX renewable comparison',
          evidence.methodology_note,
          '',
          `| ${columns.join(' | ')} |`,
          `| ${columns.map(() => ':--').join(' | ')} |`,
          ...items.map((r) => `| ${r.join(' | ')} |`),
          '',
          ...evidence.warnings,
        ].join('\n'),
        'text/markdown',
      )
  }
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('02 / Observed comparison')}</span>
          <h1>{t('Compare renewable build-out')}</h1>
          <p>{t('Two years. One consistent scope. Power and energy remain distinct.')}</p>
        </div>
      </div>
      <Panel title={t('Comparison selection')} kicker={t('Same-source bounds')}>
        <div className="form-grid inline">
          <label>
            {t('Region')}
            <select aria-label={t('Comparison region')}>
              <option value="US">{t('United States · EIA')}</option>
            </select>
          </label>
          <label>
            {t('From year')}
            <select value={from} onChange={(e) => setFrom(Number(e.target.value))}>
              {rows.map((r) => (
                <option key={r.year}>{r.year}</option>
              ))}
            </select>
          </label>
          <label>
            {t('To year')}
            <select value={to} onChange={(e) => setTo(Number(e.target.value))}>
              {rows.map((r) => (
                <option key={r.year}>{r.year}</option>
              ))}
            </select>
          </label>
          {mode === 'connected' && (
            <label>
              {t('Source')}
              <select value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="reference">{t('Reference edition')}</option>
                <option value="live">{t('Live/cache')}</option>
                <option value="offline">{t('Offline cache')}</option>
              </select>
            </label>
          )}
        </div>
        <p className="caption">
          {t(
            'This view compares the same EIA utility-scale scope. For cross-country comparisons, select the separate Global Ember edition in offline mode.',
          )}
        </p>
      </Panel>
      {busy ? (
        <div className="loading">{t('Reading connected comparison…')}</div>
      ) : err ? (
        <div className="notice error" role="alert">
          {err}
        </div>
      ) : (
        <>
          <Provenance env={evidence} />
          <div className="metrics three">
            <Metric
              title={t('Capacity build-out')}
              value={signed(b.capacity - a.capacity, 2)}
              unit="GW"
              detail={`${res.from.year} → ${res.to.year} · wind + solar`}
              accent="teal"
            />
            <Metric
              title={t('Generation change')}
              value={signed(b.generation - a.generation, 2)}
              unit="TWh"
              detail={t('Wind + solar net generation')}
              accent="green"
            />
            <Metric title={t('Share change')} value={signed(b.share - a.share, 2)} unit="pp" detail={t('Percentage points')} accent="amber" />
          </div>
          <div className="dashboard-grid">
            <Panel title={t('Metric by metric')} kicker={t('Matched observations')}>
              <div className="comparison-list">
                {lines.map((l) => {
                  const mx = Math.max(l.from, l.to, 1)
                  return (
                    <div className="compare-row" key={l.label}>
                      <div>
                        <strong>{l.label}</strong>
                        <span>
                          {signed(l.to - l.from)} {l.unit === '%' ? 'pp' : l.unit}
                        </span>
                      </div>
                      <div className="compare-bar">
                        <i>{res.from.year}</i>
                        <span style={{ width: (100 * l.from) / mx + '%' }} />
                        <b>
                          {fmt(l.from)} {l.unit}
                        </b>
                      </div>
                      <div className="compare-bar new">
                        <i>{res.to.year}</i>
                        <span style={{ width: (100 * l.to) / mx + '%' }} />
                        <b>
                          {fmt(l.to)} {l.unit}
                        </b>
                      </div>
                    </div>
                  )
                })}
              </div>
            </Panel>
            <div className="stack">
              <Panel title={t('Export your analysis')} kicker={t('Retain source hashes')}>
                <p className="caption">
                  {t(
                    'Download the selected observations and derived comparison with source provenance. CSV includes the hashes and retrieval dates.',
                  )}
                </p>
                <div className="button-stack">
                  <button onClick={() => exportResult('csv')}>
                    {t('Download CSV')}
                    <span>↗</span>
                  </button>
                  <button onClick={() => exportResult('json')}>
                    {t('Download JSON')}
                    <span>↗</span>
                  </button>
                  <button onClick={() => exportResult('md')}>
                    {t('Download Markdown')}
                    <span>↗</span>
                  </button>
                </div>
              </Panel>
              <Panel title={t('Evidence trail')} kicker={t('Edition metadata')}>
                <SourceList sources={evidence.sources} />
              </Panel>
            </div>
          </div>
        </>
      )}
    </>
  )
}
