import { ClaimForm } from './components/ClaimForm'
import { AuditCard } from './components/AuditCard'
import { useLocale } from './i18n'
import React, { useEffect, useState } from 'react'
import { type Source, type AuditClaim, type AuditResult, auditClaim, auditRows, auditMetrics } from './model'
import { getEmber } from './ember'
import { base, rows, type Mode, Panel, SourceList } from './shared'
export function Audit({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const [claim, setClaim] = useState<AuditClaim>({
      region: 'US',
      year: 2025,
      metric: 'solar.generation_twh',
      value: '295.67',
      unit: 'GW',
      scope: 'utility scale',
    }),
    [result, setResult] = useState<AuditResult | null>(null),
    [sources, setSources] = useState<Source[]>(base.sources),
    [entry, setEntry] = useState<'structured' | 'text'>('structured'),
    [extractionMode, setExtractionMode] = useState<'deterministic' | 'model'>('deterministic'),
    [raw, setRaw] = useState(''),
    [err, setErr] = useState(''),
    [status, setStatus] = useState(''),
    [busy, setBusy] = useState(false)
  const update = (key: keyof AuditClaim, value: string | number) => {
    setClaim((prev) => ({ ...prev, [key]: value }))
    setResult(null)
    setErr('')
  }
  useEffect(() => {
    setResult(null)
    setErr('')
    setEntry('structured')
    setExtractionMode('deterministic')
  }, [mode])
  const chooseSample = (type: 'unit' | 'match' | 'scope') => {
    setClaim({
      region: 'US',
      year: 2025,
      metric: 'solar.generation_twh',
      value: '295.67',
      unit: type === 'unit' ? 'GW' : 'TWh',
      scope: type === 'scope' ? '' : 'utility scale',
    })
    setResult(null)
    setErr('')
  }
  const run = async () => {
    setErr('')
    setStatus('')
    setResult(null)
    if (entry === 'structured' && !claim.value.trim()) {
      setErr('Enter a numeric claim.')
      return
    }
    if (mode === 'offline') {
      if (claim.region === 'US') {
        setResult(auditClaim(rows, claim))
        setSources(base.sources)
        return
      }
      setBusy(true)
      try {
        const e = await getEmber(),
          region = e.regions[claim.region]
        setResult(auditRows(region?.observations ?? [], claim, 'all-sectors'))
        setSources([e.source])
      } catch (e) {
        setErr((e as Error).message)
      } finally {
        setBusy(false)
      }
      return
    }
    setBusy(true)
    try {
      const response = await fetch('/api/v2/audit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        redirect: 'error',
        signal: AbortSignal.timeout(12000),
        body: JSON.stringify(
          entry === 'structured'
            ? Object.fromEntries(Object.entries(claim).filter(([k, v]) => k !== 'scope' || v !== ''))
            : { claim_text: raw, extraction_mode: extractionMode },
        ),
      })
      if (!response.ok) throw new Error(`Audit API returned HTTP ${response.status}. No offline answer substituted.`)
      const wire = await response.json(),
        rawResult = (wire.kind === 'audit' && wire.data ? wire.data : wire) as AuditResult & {
          evidence?: { sources?: Source[] } | null
        }
      if (
        !['VERIFIED', 'PARTIALLY_TRUE', 'MISLEADING_UNIT', 'CONTRADICTED', 'UNVERIFIABLE'].includes(rawResult.verdict) ||
        typeof rawResult.reason !== 'string' ||
        typeof rawResult.markdown !== 'string'
      )
        throw new Error('Invalid audit result contract')
      setResult(rawResult)
      setSources(Array.isArray(rawResult.evidence?.sources) ? rawResult.evidence!.sources! : Array.isArray(wire.sources) ? wire.sources : [])
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const metric = auditMetrics.find((m) => m[0] === claim.metric)!
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('04 / Claim validation')}</span>
          <h1>{t('Evidence-backed claim auditor')}</h1>
          <p>{t('Do the year, unit, metric, number and statistical scope align with a verified record?')}</p>
        </div>
      </div>
      <div className="sandbox-grid audit-grid">
        <ClaimForm
          mode={mode}
          entry={entry}
          setEntry={setEntry}
          setResult={setResult}
          claim={claim}
          update={update}
          metric={metric}
          raw={raw}
          setRaw={setRaw}
          chooseSample={chooseSample}
          run={run}
          busy={busy}
        />

        <div className="stack">
          {mode === 'connected' && entry === 'text' && (
            <label>
              {t('Claim extraction')}{' '}
              <select value={extractionMode} onChange={(e) => setExtractionMode(e.target.value === 'model' ? 'model' : 'deterministic')}>
                <option value="deterministic">{t('Deterministic')}</option>
                <option value="model">{t('Model-assisted (BYOK)')}</option>
              </select>
              <small>{t('Model mode uses the operator-configured provider only when explicitly selected.')}</small>
            </label>
          )}
          {err && (
            <div role="alert" className="notice error">
              {t(err)}
            </div>
          )}
          <AuditCard result={result} sources={sources} status={status} setStatus={setStatus} setErr={setErr} />
          <Panel title={t('Evidence trail')} kicker={t('Reference sources')}>
            <SourceList sources={sources} />
            <p className="caption">
              {t(
                'Numeric tolerance: max(0.05 canonical units, 0.5% of reference). It is an engineering matching threshold, not statistical uncertainty.',
              )}
            </p>
          </Panel>
        </div>
      </div>
    </>
  )
}
