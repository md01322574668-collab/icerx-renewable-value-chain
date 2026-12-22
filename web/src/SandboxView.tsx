import { ScenarioResults } from './components/ScenarioResults'
import { ScenarioControls } from './components/ScenarioControls'
import { AdvancedScenarios } from './components/AdvancedScenarios'
import { useLocale } from './i18n'
import React, { useEffect, useState, useMemo } from 'react'
import { type Assumptions, type EconomicsAssumptions, type Scenario, numeric, defaults, simulate, fetchEnvelope } from './model'
import { type Mode } from './shared'
export function Sandbox({ mode }: { mode: Mode }) {
  const { t } = useLocale()
  const [a, setA] = useState<Assumptions>(defaults),
    [result, setResult] = useState<Scenario>(() => simulate(defaults)),
    [err, setErr] = useState(''),
    [loading, setLoading] = useState(false),
    [executed, setExecuted] = useState<Assumptions>(defaults),
    [backendReady, setBackendReady] = useState(false),
    [warnings, setWarnings] = useState<string[]>([])
  const local = useMemo(() => {
    try {
      return simulate(a)
    } catch {
      return null
    }
  }, [a])
  useEffect(() => {
    if (mode === 'offline') {
      if (!local) {
        setErr('Incomplete or inconsistent assumptions: fill ordered cost pairs, paired emissions intensities and paired finance inputs.')
        return
      }
      setResult(local)
      setExecuted(a)
      setErr('')
      setLoading(false)
    }
  }, [mode, local, a])
  useEffect(() => {
    setBackendReady(false)
    setWarnings([])
    setErr('')
    setLoading(false)
  }, [mode])
  const run = React.useCallback(
    (signal?: AbortSignal) => {
      setLoading(true)
      setErr('')
      fetchEnvelope<Scenario>('/api/v2/simulate/ai-datacenter', 'scenario', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(a),
        signal,
      })
        .then((env) => {
          if (signal?.aborted) return
          for (const k of [
            'demand_twh',
            'clean_target_twh',
            'gross_generation_twh',
            'solar_capacity_gw',
            'wind_capacity_gw',
            'bess_power_gw',
            'bess_energy_gwh',
          ] as const)
            numeric(env.data[k])
          setResult(env.data)
          setExecuted(a)
          setBackendReady(true)
          setWarnings(env.warnings)
        })
        .catch((e) => {
          if (!signal?.aborted) setErr(e.message)
        })
        .finally(() => {
          if (!signal?.aborted) setLoading(false)
        })
    },
    [a],
  )
  useEffect(() => {
    if (mode !== 'connected') return
    const controller = new AbortController()
    const timer = setTimeout(() => run(controller.signal), 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [mode, run])

  const change = (key: keyof Assumptions, val: number) => setA((prev) => ({ ...prev, [key]: val }))
  const optional = (key: keyof EconomicsAssumptions, value: string) =>
    setA((prev) => {
      const next = { ...prev }
      if (value.trim()) next[key] = Number(value)
      else delete next[key]
      return next
    })
  return (
    <>
      <div className="intro">
        <div>
          <span className="eyebrow">{t('03 / Deterministic scenario')}</span>
          <h1>{t('AI load & battery sandbox')}</h1>
          <p>{t('Model annual renewable energy and storage assumptions for a continuous data-center load.')}</p>
        </div>
        <button className="secondary" onClick={() => setA(defaults)}>
          {t('Reset assumptions')}
        </button>
      </div>
      <div className="scenario-banner">
        <span>{t('△ Scenario simulation — not observed history')}</span>
        <small>
          {mode === 'offline'
            ? t('Offline browser approximation · Decimal annual core, display and economic rounding')
            : t('Connected API · explicit execution')}
        </small>
      </div>
      <div className="sandbox-grid">
        <ScenarioControls a={a} change={change} optional={optional} mode={mode} loading={loading} run={run} />

        <div className="stack">
          {err && (
            <div className="notice error" role="alert">
              {t(err)}
            </div>
          )}
          {mode === 'connected' && JSON.stringify(a) !== JSON.stringify(executed) && (
            <div className="notice">{t('Parameters changed. Run the scenario to update the connected result.')}</div>
          )}
          {(mode === 'connected' && !backendReady) || (mode === 'offline' && !local) ? (
            <div className="notice">
              {mode === 'connected'
                ? t('Run the connected scenario to receive a verified backend response.')
                : t('Complete the paired assumptions to update the calculator.')}
            </div>
          ) : (
            <>
              <ScenarioResults result={result} warnings={warnings} />
            </>
          )}
        </div>
      </div>
      <AdvancedScenarios
        mode={mode}
        assumptions={executed}
        scenario={result}
        ready={mode === 'connected' && backendReady && !loading && !err && JSON.stringify(a) === JSON.stringify(executed)}
      />
    </>
  )
}
