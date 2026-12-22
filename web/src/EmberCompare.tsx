import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Envelope, fetchEnvelope } from './model'
import { rowMetrics, difference, type EmberRow } from './ember'
import { fmt, signed, type Mode, download, Panel, Metric, Provenance } from './shared'
import { useEmber, EmberAttribution } from './PulseView'
export function EmberCompare({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const { data, error } = useEmber(),
    [region, setRegion] = useState('US'),
    [other, setOther] = useState('CN'),
    [year, setYear] = useState(2025),
    [from, setFrom] = useState(2020),
    [kind, setKind] = useState<'country' | 'years'>('country')
  const [remote, setRemote] = useState<Envelope<{ from: EmberRow; to: EmberRow }> | null>(null),
    [remoteError, setRemoteError] = useState('')
  useEffect(() => {
    setRemote(null)
    setRemoteError('')
    if (mode === 'offline' || (kind === 'years' && from >= year) || (kind === 'country' && region === other)) return
    let active = true
    const query = new URLSearchParams({
      region,
      source: 'ember',
      from_year: String(kind === 'years' ? from : year),
      to_year: String(year),
      ...(kind === 'country' ? { compare_region: other } : {}),
    })
    fetchEnvelope<{ from: EmberRow; to: EmberRow }>('/api/v2/compare?' + query, 'comparison')
      .then((v) => active && setRemote(v))
      .catch((e) => active && setRemoteError(String(e.message || e)))
    return () => {
      active = false
    }
  }, [mode, region, other, year, from, kind])
  if (error)
    return (
      <div role="alert" className="notice error">
        {t('Ember edition unavailable:')}
        {error}
      </div>
    )
  if (!data) return <div className="loading">{t('Loading bundled Ember edition…')}</div>
  const a =
      mode === 'connected' && remote ? remote.data.from : data.regions[region].observations.find((r) => r.year === (kind === 'years' ? from : year)),
    b = mode === 'connected' && remote ? remote.data.to : data.regions[kind === 'years' ? region : other].observations.find((r) => r.year === year)
  const av = rowMetrics(a),
    bv = rowMetrics(b),
    alabel = kind === 'years' ? String(from) : data.regions[region].area,
    blabel = kind === 'years' ? String(year) : data.regions[other].area
  const metrics = [
    { label: 'Wind generation', unit: 'TWh', a: a?.wind.generation_twh ?? null, b: b?.wind.generation_twh ?? null },
    { label: 'Solar generation', unit: 'TWh', a: a?.solar.generation_twh ?? null, b: b?.solar.generation_twh ?? null },
    { label: 'Wind capacity', unit: 'GW', a: a?.wind.capacity_gw ?? null, b: b?.wind.capacity_gw ?? null },
    { label: 'Solar capacity', unit: 'GW', a: a?.solar.capacity_gw ?? null, b: b?.solar.capacity_gw ?? null },
    { label: 'Wind + solar share', unit: '%', a: av.share, b: bv.share },
  ]
  const valid = kind === 'years' ? from < year && a && b : region !== other && a && b
  const exportResult = (ext: 'json' | 'csv' | 'md') => {
    const payload = {
      kind: 'comparison',
      scope: 'all-sectors',
      source: data.source,
      from: { region, year: kind === 'years' ? from : year, observation: a },
      to: { region: kind === 'years' ? region : other, year, observation: b },
      metrics: metrics.map((m) => ({ ...m, delta: difference(m.a, m.b) })),
    }
    if (ext === 'json') {
      download('icerx-ember-compare.json', JSON.stringify(payload, null, 2), 'application/json')
      return
    }
    const head = ['Metric', 'Unit', alabel, blabel, 'Difference', 'Scope', 'Source SHA-256', 'Retrieved UTC']
    const lines = metrics.map((m) =>
      [
        m.label,
        m.unit,
        m.a ?? '',
        m.b ?? '',
        difference(m.a, m.b) ?? '',
        'all-sectors',
        data.source.sha256 ?? '',
        data.source.retrieved_utc ?? '',
      ].map(String),
    )
    if (ext === 'csv')
      download(
        'icerx-ember-compare.csv',
        [head, ...lines].map((r) => r.map((t) => '"' + t.replaceAll('"', '""') + '"').join(',')).join('\n'),
        'text/csv',
      )
    else
      download(
        'icerx-ember-compare.md',
        [
          '# Ember comparison · ICERX',
          'Ember, Yearly Electricity Data · CC BY 4.0',
          `| ${head.join(' | ')} |`,
          `| ${head.map(() => ':--').join(' | ')} |`,
          ...lines.map((r) => `| ${r.join(' | ')} |`),
        ].join('\n'),
        'text/markdown',
      )
  }
  const areaOptions = Object.entries(data.regions).map(([code, r]) => (
    <option key={code} value={code}>
      {t(r.area)}
    </option>
  ))
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('Observed / Same-source comparison')}</span>
          <h1>{t('Global comparison lab')}</h1>
          <p>{t('Contrast countries or years without mixing the EIA utility-scale and Ember all-sector scopes.')}</p>
        </div>
      </div>
      {mode === 'connected' &&
        (remoteError ? <p role="alert">{remoteError}</p> : remote ? <Provenance env={remote} /> : <p>{t('Reading same-edition API comparison…')}</p>)}
      <Panel
        title={t('Match the observations')}
        extra={
          <div className="segmented">
            <button className={kind === 'country' ? 'selected' : ''} onClick={() => setKind('country')}>
              {t('Across areas')}
            </button>
            <button className={kind === 'years' ? 'selected' : ''} onClick={() => setKind('years')}>
              {t('Across years')}
            </button>
          </div>
        }
      >
        <div className="form-grid inline">
          <label>
            {t('Area A')}
            <select aria-label={t('Area A')} value={region} onChange={(e) => setRegion(e.target.value)}>
              {areaOptions}
            </select>
          </label>
          {kind === 'country' ? (
            <label>
              {t('Area B')}
              <select aria-label={t('Area B')} value={other} onChange={(e) => setOther(e.target.value)}>
                {areaOptions}
              </select>
            </label>
          ) : (
            <label>
              {t('From year')}
              <select value={from} onChange={(e) => setFrom(Number(e.target.value))}>
                {Array.from({ length: 26 }, (_, i) => 2000 + i).map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
          )}
          <label>
            {kind === 'country' ? 'Year' : 'To year'}
            <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {Array.from({ length: 26 }, (_, i) => 2000 + i).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
        </div>
      </Panel>
      {!valid ? (
        <div role="alert" className="notice error">
          {t('Choose distinct areas or available years in chronological order.')}
        </div>
      ) : (
        <>
          <div className="metrics three">
            <Metric
              title={t('Generation differential')}
              value={signed(difference(av.generation, bv.generation))}
              unit="TWh"
              detail={`${blabel} minus ${alabel}`}
              accent="green"
            />
            <Metric
              title={t('Capacity differential')}
              value={signed(difference(av.capacity, bv.capacity))}
              unit="GW"
              detail={`${blabel} minus ${alabel}`}
              accent="teal"
            />
            <Metric
              title={t('Share differential')}
              value={signed(difference(av.share, bv.share))}
              unit="pp"
              detail={t('Same-scope percentage points')}
              accent="amber"
            />
          </div>
          <div className="dashboard-grid">
            <Panel title={t('Matched metrics')} kicker={`${alabel} / ${blabel}`}>
              <div className="comparison-list">
                {metrics.map((m) => {
                  const cap = Math.max(Number(m.a ?? 0), Number(m.b ?? 0), 1)
                  return (
                    <div className="compare-row" key={m.label}>
                      <div>
                        <strong>{m.label}</strong>
                        <span>
                          {signed(difference(m.a, m.b))} {m.unit === '%' ? 'pp' : m.unit}
                        </span>
                      </div>
                      {[m.a, m.b].map((val, i) => (
                        <div className={'compare-bar ' + (i === 1 ? 'new' : '')} key={i}>
                          <i title={i ? blabel : alabel}>{i ? 'B' : 'A'}</i>
                          <span style={{ width: val === null ? '0%' : (100 * Number(val)) / cap + '%' }} />
                          <b>{val === null ? 'Unavailable' : fmt(val) + ' ' + m.unit}</b>
                        </div>
                      ))}
                    </div>
                  )
                })}
              </div>
              <p className="caption">
                {t(
                  'Differences are unavailable where either source value is missing. All quantities are from the same Ember edition and retain its units.',
                )}
              </p>
            </Panel>
            <div className="stack">
              <Panel title={t('Evidence & export')} kicker={t('Same-source comparison')}>
                <EmberAttribution data={data} />
                <div className="button-stack">
                  <button onClick={() => exportResult('csv')}>{t('Download CSV ↗')}</button>
                  <button onClick={() => exportResult('json')}>{t('Download JSON ↗')}</button>
                  <button onClick={() => exportResult('md')}>{t('Download Markdown ↗')}</button>
                </div>
              </Panel>
            </div>
          </div>
        </>
      )}
    </>
  )
}
