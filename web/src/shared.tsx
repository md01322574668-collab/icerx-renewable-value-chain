import { useLocale } from './i18n'
import React from 'react'
import reference from '../../src/renewable_assets/eia-reference.json'
import { type Envelope, type Reference, type Source, numeric, referenceData } from './model'
export const base = referenceData(reference as Reference)
export const rows = base.data.observations
export const supportedConnected = location.pathname.startsWith('/workbench/') || location.pathname === '/workbench'
export const fmt = (x: unknown, d = 2) =>
  x === null || x === undefined ? '—' : new Intl.NumberFormat('en-US', { minimumFractionDigits: 0, maximumFractionDigits: d }).format(numeric(x))
export const signed = (x: unknown, d = 2) => (x === null || x === undefined ? '—' : (numeric(x) > 0 ? '+' : '') + fmt(x, d))
export const short = (s: string) => s.slice(0, 12) + '…' + s.slice(-6)
export type Mode = 'offline' | 'connected'
export type View = 'pulse' | 'compare' | 'sandbox' | 'audit' | 'research'
export const views: { id: View; title: string; desc: string; no: string }[] = [
  { id: 'pulse', title: 'Value-chain pulse', desc: 'Observe the data', no: '01' },
  { id: 'compare', title: 'Compare editions', desc: 'Track build-out', no: '02' },
  { id: 'sandbox', title: 'AI & BESS sandbox', desc: 'Model annual supply', no: '03' },
  { id: 'audit', title: 'Claim auditor', desc: 'Check a statement', no: '04' },
  { id: 'research', title: 'Research desk', desc: 'Trace source evidence', no: '05' },
]
export const download = (name: string, body: string, type: string) => {
  const url = URL.createObjectURL(new Blob([body], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
export async function copyText(s: string) {
  if (navigator.clipboard) {
    await navigator.clipboard.writeText(s)
    return
  }
  throw new Error('Clipboard is unavailable; download the audit card instead.')
}
export function Icon({ kind }: { kind: View }) {
  return (
    <svg
      className="nav-icon"
      width="20"
      height="20"
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {kind === 'pulse' ? (
        <>
          <path d="M3 18V5m0 13h18M6 13l4-5 4 3 6-7" />
          <circle cx="20" cy="4" r="1.2" />
        </>
      ) : kind === 'compare' ? (
        <>
          <path d="M5 5h5v14H5zm9 0h5v14h-5zM3 21h18" />
          <path d="M7 12h1m8-3h1" />
        </>
      ) : kind === 'sandbox' ? (
        <>
          <path d="M10 2L6 10h6l-1 12 9-14h-7l2-6z" />
        </>
      ) : (
        <>
          <path d="M6 4h9l3 3v13H6zM11 11l2 2 3-4M9 17h6" />
        </>
      )}
    </svg>
  )
}
export function Panel({
  title,
  kicker,
  children,
  extra,
  className = '',
}: {
  title: string
  kicker?: string
  children: React.ReactNode
  extra?: React.ReactNode
  className?: string
}) {
  const { t } = useLocale()
  return (
    <section className={'panel ' + className}>
      <div className="panel-head">
        <div>
          {kicker && <div className="eyebrow">{t(kicker)}</div>}
          <h2>{t(title)}</h2>
        </div>
        {extra}
      </div>
      {children}
    </section>
  )
}
export function Metric({
  title,
  value,
  unit,
  detail,
  accent = '',
}: {
  title: string
  value: string
  unit?: string
  detail: string
  accent?: string
}) {
  const { t } = useLocale()
  return (
    <div className={'metric ' + accent}>
      <div className="metric-label">{t(title)}</div>
      <div className="metric-value">
        {value}
        <span>{unit}</span>
      </div>
      <div className="metric-detail">{t(detail)}</div>
    </div>
  )
}
export function SourceList({ sources }: { sources: Source[] }) {
  const { t } = useLocale()
  return (
    <div className="source-list">
      {sources.map((s, i) => (
        <div className="source-entry" key={s.dataset_id ?? i}>
          <div>
            <span className="source-dot" />
            <strong>{s.dataset_id || s.provider || 'Source'}</strong>
            <span className="chip muted">{s.mode || 'Source'}</span>
          </div>
          <div className="hash-row">
            <code title={s.sha256 || 'Not supplied'}>{s.sha256 ? short(s.sha256) : 'No fingerprint supplied'}</code>
            <span>{s.retrieved_utc?.slice(0, 10) || ''}</span>
          </div>
          <details>
            <summary>{t('View provenance')}</summary>
            <p>
              {t('SHA-256:')}
              <code>{s.sha256 || 'Unavailable'}</code>
            </p>
            <p>
              {t('Retrieved UTC:')}
              {s.retrieved_utc || 'Unavailable'}
            </p>
            {(s.source_url || s.url)?.startsWith('https://www.eia.gov/') ||
            (s.source_url || s.url) === 'https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv' ? (
              <a href={s.source_url || s.url} target="_blank" rel="noreferrer">
                {t('Official source ↗')}
              </a>
            ) : (
              <span>{s.source_url || s.url || 'No source URL supplied'}</span>
            )}
          </details>
        </div>
      ))}
    </div>
  )
}
export function Provenance({ env }: { env: Envelope<unknown> }) {
  return (
    <>
      <div className="provenance">
        <div className="provenance-main">
          <span className="live-dot" />
          <b>{env.kind === 'observed' ? 'Observed history' : env.kind === 'comparison' ? 'Observed comparison' : env.kind}</b>
          <span className="divider" />
          <span>
            {env.region} · {env.scope}
          </span>
        </div>
        <div className="provenance-sign">
          <span>{env.sources[0]?.mode ?? 'Source unavailable'}</span>
          <code>{env.sources[0]?.sha256 ? short(env.sources[0].sha256) : 'No hash'}</code>
        </div>
      </div>
      {env.warnings.length > 0 && <div className="notice">{env.warnings.join(' · ')}</div>}
    </>
  )
}
export function Legend({ items }: { items: { label: string; color: string }[] }) {
  const { t } = useLocale()
  return (
    <div className="legend">
      {items.map((i) => (
        <span key={t(i.label)}>
          <i style={{ background: i.color }} />
          {t(i.label)}
        </span>
      ))}
    </div>
  )
}

export { PulseChart, GenerationFlow } from './components/ObservationCharts'
