import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Envelope, type Observation, combined, validatedRows, fetchEnvelope } from './model'
import { base, rows, fmt, type Mode, Panel, Metric, SourceList, Provenance, PulseChart, GenerationFlow } from './shared'
import { ReferenceLayers } from './ReferenceLayers'
export function EiaPulse({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const [opened, setOpened] = useState(false),
    [env, setEnv] = useState<Envelope<{ observations: Observation[] }>>(base),
    [loading, setLoading] = useState(false),
    [err, setErr] = useState(''),
    [year, setYear] = useState(rows.at(-1)!.year),
    [source, setSource] = useState('reference')
  useEffect(() => {
    if (mode === 'offline') {
      setEnv(base)
      setYear(rows.at(-1)!.year)
      setErr('')
      return
    }
    let active = true
    setLoading(true)
    setErr('')
    fetchEnvelope<{ observations: Observation[] }>(`/api/v2/value-chain?region=US&source=${source}&from_year=2006&to_year=2025`, 'observed')
      .then((e) => {
        if (!active) return
        const observed = validatedRows(e.data.observations)
        setEnv({ ...e, data: { ...e.data, observations: observed } })
        setYear(observed.at(-1)!.year)
      })
      .catch((e) => active && setErr(String(e.message || e)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [mode, source])
  const data = env.data.observations,
    row = data.find((o) => o.year === year) || data.at(-1)!,
    c = combined(row)
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('01 / Observed research')}</span>
          <h1>{t('Renewable value-chain pulse')}</h1>
          <p>{t('Trace the build-out of U.S. wind and solar from capacity to annual generation.')}</p>
        </div>
        <div className="side-controls">
          {mode === 'connected' && (
            <label>
              {t('Data source')}
              <select value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="reference">{t('Reference edition')}</option>
                <option value="live">{t('Live/cache')}</option>
                <option value="offline">{t('Offline cache')}</option>
              </select>
            </label>
          )}
          <label>
            {t('Focus year')}
            <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {data.map((d) => (
                <option key={d.year}>{d.year}</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {loading ? (
        <div className="loading">{t('Reading the configured API…')}</div>
      ) : err ? (
        <div role="alert" className="notice error">
          {err}
        </div>
      ) : (
        <>
          <Provenance env={env} />
          <div className="metrics">
            <Metric title={t('Wind + solar capacity')} value={fmt(c.capacity, 2)} unit="GW" detail={t('Net summer capacity')} accent="teal" />
            <Metric title={t('Wind + solar generation')} value={fmt(c.generation, 2)} unit="TWh" detail={t('Annual net generation')} accent="green" />
            <Metric title={t('Renewable share')} value={fmt(c.share, 2)} unit="%" detail={t('Wind + solar only')} accent="amber" />
            <Metric
              title={t('Reference window')}
              value={String(data.length)}
              unit="years"
              detail={`${data[0].year}–${data.at(-1)!.year} · utility-scale`}
            />
          </div>
          <div className="dashboard-grid">
            <Panel title={t('The build-out')} kicker={t('Annual time series')} extra={<span className="chip">{t('EIA · MER')}</span>}>
              <PulseChart data={data} selected={year} onSelect={setYear} />
            </Panel>
            <div className="stack">
              <Panel title={`${year} energy mix`} kicker={t('Observed generation')}>
                <GenerationFlow row={row} />
              </Panel>
              <Panel title={t('Evidence trail')} kicker={t('Source fingerprints')}>
                <SourceList sources={env.sources} />
              </Panel>
            </div>
          </div>
          <Panel
            title={t('Research layers')}
            kicker={t('Value-chain coverage')}
            extra={
              <button className="secondary" aria-expanded={opened} onClick={() => setOpened((x) => !x)}>
                {opened ? 'Hide source panels' : 'Inspect L1 / L2'}
              </button>
            }
          >
            <div className="layers">
              <div className="hyp">
                <b>{t('L1 · MODELED')}</b>
                <strong>{t('Upstream cost')}</strong>
                <span>{t('ATB modeled benchmarks')}</span>
              </div>
              <div className="hyp">
                <b>{t('L2 · PLANNED')}</b>
                <strong>{t('Build-out pipeline')}</strong>
                <span>{t('EIA survey-reported plans')}</span>
              </div>
              <div className="active">
                <b>{t('L3 · PARTIAL')}</b>
                <strong>{t('Capacity')}</strong>
                <span>{t('Verified EIA net summer GW; storage unavailable')}</span>
              </div>
              <div className="active">
                <b>{t('L4 · OBSERVED')}</b>
                <strong>{t('Generation')}</strong>
                <span>{t('Verified annual TWh')}</span>
              </div>
              <div>
                <b>{t('L5 · SCENARIO')}</b>
                <strong>{t('Downstream use')}</strong>
                <span>{t('Separate load scenario')}</span>
              </div>
            </div>
            <p className="caption">
              {t(
                'Wind and utility-scale solar only in the EIA historical chart. Rooftop and other small-scale solar are not included. Modeled costs and survey plans below have separate source editions and are not realized installations or observed project costs.',
              )}
            </p>
          </Panel>
          {opened && <ReferenceLayers />}
        </>
      )}
    </>
  )
}
