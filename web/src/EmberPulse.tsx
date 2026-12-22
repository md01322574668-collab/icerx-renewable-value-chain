import { EChartBox } from './components/EChartBox'
import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Envelope, fetchEnvelope } from './model'
import { getEmber, rowMetrics, type EmberReference, type EmberRow } from './ember'
import { fmt, short, type Mode, Panel, Metric, SourceList, Provenance } from './shared'
export function useEmber() {
  const [data, setData] = useState<EmberReference | null>(null),
    [error, setError] = useState('')
  useEffect(() => {
    let active = true
    getEmber()
      .then((r) => active && setData(r))
      .catch((e) => active && setError(e.message))
    return () => {
      active = false
    }
  }, [])
  return { data, error }
}
export function EmberAttribution({ data }: { data: EmberReference }) {
  const { t } = useLocale()
  return (
    <>
      <div className="source-attribution">
        {t('Ember, Yearly Electricity Data · selected and normalized by ICERX ·')}
        <a href={data.source.license_url} target="_blank" rel="noreferrer">
          {t('CC BY 4.0 ↗')}
        </a>
        {t('. Published source definitions and missing values are retained. World is supplied by Ember.')}
      </div>
      <SourceList sources={[data.source]} />
    </>
  )
}
function EmberChart({ data, year, onSelect }: { data: EmberRow[]; year: number; onSelect: (v: number) => void }) {
  const { t } = useLocale()
  return (
    <EChartBox
      label={t('Ember all-sector annual solar and wind generation in TWh') + ' · ' + year}
      onSelect={(i) => onSelect(data[i].year)}
      option={{
        tooltip: { trigger: 'axis' },
        legend: { bottom: 0 },
        grid: { left: 55, right: 25, bottom: 60, top: 35 },
        toolbox: { feature: { saveAsImage: {} } },
        xAxis: { type: 'category', data: data.map((r) => String(r.year)) },
        yAxis: { type: 'value', name: 'TWh' },
        dataZoom: [{ type: 'inside' }],
        series: [
          {
            name: t('Wind'),
            type: 'bar',
            stack: 'gen',
            data: data.map((r) => (r.wind.generation_twh === null ? null : Number(r.wind.generation_twh))),
          },
          {
            name: t('Solar'),
            type: 'bar',
            stack: 'gen',
            data: data.map((r) => (r.solar.generation_twh === null ? null : Number(r.solar.generation_twh))),
          },
        ],
      }}
    />
  )
}
export function EmberPulse({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const { data, error } = useEmber(),
    [region, setRegion] = useState('US'),
    [year, setYear] = useState(2025)
  const [connected, setConnected] = useState<Envelope<{ area: string; observations: EmberRow[] }> | null>(null),
    [remoteError, setRemoteError] = useState('')
  useEffect(() => {
    setConnected(null)
    setRemoteError('')
    if (mode === 'offline') return
    let active = true
    fetchEnvelope<{ area: string; observations: EmberRow[] }>(`/api/v2/value-chain?region=${region}&source=ember`, 'observed')
      .then((v) => active && setConnected(v))
      .catch((e) => active && setRemoteError(String(e.message || e)))
    return () => {
      active = false
    }
  }, [mode, region])
  if (error)
    return (
      <div role="alert" className="notice error">
        {t('Ember edition unavailable:')}
        {error}
      </div>
    )
  if (!data) return <div className="loading">{t('Loading bundled Ember edition…')}</div>
  const area = mode === 'connected' && connected ? { area: connected.data.area, observations: connected.data.observations } : data.regions[region],
    current = area.observations.find((r) => r.year === year),
    v = rowMetrics(current)
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('Observed / Global scope')}</span>
          <h1>{t('Global electricity pulse')}</h1>
          <p>{t("Explore published annual observations across 23 areas in Ember's all-sector edition.")}</p>
        </div>
        <div className="side-controls">
          <label>
            {t('Area')}
            <select
              aria-label={t('Area')}
              value={region}
              onChange={(e) => {
                setRegion(e.target.value)
              }}
            >
              {Object.entries(data.regions).map(([code, r]) => (
                <option key={code} value={code}>
                  {t(r.area)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t('Year')}
            <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
              {area.observations.map((r) => (
                <option key={r.year}>{r.year}</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {mode === 'connected' &&
        (remoteError ? (
          <p role="alert">{remoteError}</p>
        ) : !connected ? (
          <p>{t('Reading connected Ember reference…')}</p>
        ) : (
          <Provenance env={connected} />
        ))}
      <div className="provenance">
        <div className="provenance-main">
          <span className="live-dot" />
          <b>{t('Observed history')}</b>
          <span className="divider" />
          <span>
            {region} {t('· All-sector Ember')}
          </span>
        </div>
        <div className="provenance-sign">
          <span>{t('Bundled snapshot')}</span>
          <code>{short(data.source.sha256 || '')}</code>
        </div>
      </div>
      <div className="metrics">
        <Metric
          title={t('Wind + solar capacity')}
          value={fmt(v.capacity)}
          unit="GW"
          detail={t('Published capacity · not net summer')}
          accent="teal"
        />
        <Metric
          title={t('Wind + solar generation')}
          value={fmt(v.generation)}
          unit="TWh"
          detail={t('Published all-sector generation')}
          accent="green"
        />
        <Metric title={t('Wind + solar share')} value={fmt(v.share)} unit="%" detail={t('Published source share')} accent="amber" />
        <Metric title={t('Area demand')} value={fmt(current?.electricity_demand_twh)} unit="TWh" detail={t('Published demand if available')} />
      </div>
      <div className="dashboard-grid">
        <Panel title={area.area + ' · Wind and solar history'} kicker={t('Ember all-sector')}>
          <EmberChart data={area.observations} year={year} onSelect={setYear} />
          <p className="caption">
            {t(
              "Absent values remain unavailable; they are not inserted as zero. Capacity is Ember's published capacity field, not EIA net summer capacity.",
            )}
          </p>
        </Panel>
        <Panel title={t('Source attribution')} kicker={t('Verified source edition')}>
          <EmberAttribution data={data} />
        </Panel>
      </div>
      <Panel title={t('Available published context')} kicker={year + ' · Source observations'}>
        <div className="metrics two">
          <Metric title={t('Total generation')} value={fmt(current?.total_generation_twh)} unit="TWh" detail={t('Published across all sources')} />
          <Metric
            title={t('Emissions intensity')}
            value={fmt(current?.emissions_intensity_gco2e_per_kwh)}
            unit="gCO₂e/kWh"
            detail={t('Published · separate from scenarios')}
          />
        </div>
      </Panel>
    </>
  )
}
