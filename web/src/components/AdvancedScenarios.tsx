import { useState } from 'react'
import { EChartBox } from './EChartBox'
import { type Mode, Panel } from '../shared'
import { useLocale } from '../i18n'
import fixture from '../advanced-fixture.json'
import { type Assumptions, type Scenario, dispatchInputs } from '../model'
type Grid = typeof fixture.grid
type Sensitivity = typeof fixture.sensitivity
export function AdvancedScenarios({
  mode,
  assumptions,
  scenario,
  ready,
}: {
  mode: Mode
  assumptions: Assumptions
  scenario: Scenario
  ready: boolean
}) {
  const { t } = useLocale()
  const bodyForGrid = dispatchInputs(assumptions, scenario)
  const inputKey = JSON.stringify({ assumptions, bodyForGrid })
  const [view, setView] = useState<'sensitivity' | 'grid'>('sensitivity'),
    [sense, setSense] = useState<Sensitivity>(fixture.sensitivity),
    [grid, setGrid] = useState<Grid>(fixture.grid)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [senseKey, setSenseKey] = useState(''),
    [gridKey, setGridKey] = useState('')
  const currentKey = view === 'sensitivity' ? senseKey : gridKey
  const visibleSense = mode === 'connected' && senseKey ? sense : fixture.sensitivity
  const visibleGrid = mode === 'connected' && gridKey ? grid : fixture.grid
  async function run() {
    if (!ready || mode !== 'connected') return
    setBusy(true)
    setError('')
    try {
      const endpoint = view === 'sensitivity' ? '/api/v2/simulate/sensitivity' : '/api/v2/grid/dispatch'
      const body = view === 'sensitivity' ? { scenario: assumptions, trials: 200, seed: 42 } : bodyForGrid
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!response.ok) throw new Error('Configured solver unavailable')
      const data = await response.json()
      if (view === 'sensitivity') {
        setSense(data)
        setSenseKey(inputKey)
      } else {
        setGrid(data)
        setGridKey(inputKey)
      }
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }
  const keys = ['solar_capacity_gw', 'wind_capacity_gw'] as const
  return (
    <Panel title={t('Advanced scenario engines')} kicker={t('Hypothetical inputs · not observations')}>
      <div className="segmented">
        <button
          className={view === 'sensitivity' ? 'selected' : ''}
          onClick={() => {
            setView('sensitivity')
          }}
        >
          {t('Sensitivity interval')}
        </button>
        <button
          className={view === 'grid' ? 'selected' : ''}
          onClick={() => {
            setView('grid')
          }}
        >
          {t('24h synthetic dispatch')}
        </button>
      </div>
      <p className="caption">
        {mode === 'connected' && currentKey
          ? t(currentKey === inputKey && ready ? 'Connected computed result' : 'Previous connected inputs; rerun to update')
          : t('Bundled precomputed illustrative fixture; connect an installed API to solve current inputs.')}
      </p>
      {mode === 'connected' && (
        <button className="primary" disabled={busy || !ready} onClick={run}>
          {busy ? t('Computing…') : t('Run configured engine')}
        </button>
      )}
      {error && <p role="alert">{t(error.replace(/^Error: /, ''))}</p>}
      {mode === 'connected' && !ready && <p className="caption">{t('Wait for the annual scenario to finish before dispatch.')}</p>}
      {view === 'grid' && (
        <dl className="dispatch-inputs">
          <dt>{t('Chart inputs')}</dt>
          <dd>
            {t('Load')} {visibleGrid.data.assumptions.load_mw} MW · {t('Solar')} {visibleGrid.data.assumptions.solar_capacity_mw} MW · {t('Wind')}{' '}
            {visibleGrid.data.assumptions.wind_capacity_mw} MW · {t('Storage')} {visibleGrid.data.assumptions.battery_power_mw} MW /{' '}
            {visibleGrid.data.assumptions.battery_energy_mwh} MWh
          </dd>
          {mode === 'connected' && ready && (
            <>
              <dt>{t('Next solve inputs')}</dt>
              <dd>
                {t('Load')} {bodyForGrid.load_mw} MW · {t('Solar')} {bodyForGrid.solar_capacity_mw.toFixed(3)} MW · {t('Wind')}{' '}
                {bodyForGrid.wind_capacity_mw.toFixed(3)} MW · {t('Storage')} {bodyForGrid.battery_power_mw.toFixed(3)} MW /{' '}
                {bodyForGrid.battery_energy_mwh.toFixed(3)} MWh
              </dd>
            </>
          )}
        </dl>
      )}
      {view === 'sensitivity' ? (
        <EChartBox
          label={t('Capacity factor sensitivity p5 p50 p95')}
          option={{
            tooltip: { trigger: 'axis' },
            legend: { bottom: 0 },
            grid: { left: 80, right: 30, top: 25, bottom: 55 },
            xAxis: { type: 'value', name: 'GW' },
            yAxis: { type: 'category', data: [t('Solar'), t('Wind')] },
            series: ['p5', 'p50', 'p95'].map((q) => ({
              name: q,
              type: 'bar',
              data: keys.map((k) => Number((visibleSense.data.bands[k] as Record<string, string>)[q])),
            })),
          }}
        />
      ) : (
        <>
          <EChartBox
            label={t('Abstract hourly dispatch')}
            option={{
              tooltip: { trigger: 'axis' },
              legend: { bottom: 0 },
              grid: { left: 55, right: 30, top: 25, bottom: 55 },
              xAxis: { type: 'category', data: visibleGrid.data.hourly.map((r) => r.hour) },
              yAxis: { type: 'value', name: 'MW' },
              series: [
                ['solar_dispatch_mw', t('Solar')],
                ['wind_dispatch_mw', t('Wind')],
                ['battery_discharge_mw', t('Battery discharge')],
                ['backup_mw', t('Backup')],
                ['battery_charge_mw', t('Battery charge')],
              ].map(([key, name]) => ({
                name,
                type: 'line',
                ...(key === 'battery_charge_mw' ? {} : { stack: 'supply' }),
                areaStyle: {},
                data: visibleGrid.data.hourly.map((r) => Number(r[key as keyof typeof r]) * (key === 'battery_charge_mw' ? -1 : 1)),
              })),
            }}
          />
          <p>
            {t('Maximum balance error')}: {visibleGrid.data.maximum_balance_error_mw} MW
          </p>
        </>
      )}
      {view === 'sensitivity' && visibleSense.data.sensitivity_rank && (
        <EChartBox
          label={t('Parameter swing ranking')}
          option={{
            tooltip: { trigger: 'axis' },
            grid: { left: 110, right: 45, top: 25, bottom: 30 },
            xAxis: { type: 'value', name: 'GW' },
            yAxis: { type: 'category', data: visibleSense.data.sensitivity_rank.map((r) => t(r.parameter)) },
            series: [{ type: 'bar', data: visibleSense.data.sensitivity_rank.map((r) => Number(r.swing_gw)) }],
          }}
        />
      )}
      <p className="caption">
        {t(
          'Illustrative single bus, not actual electricity network topology or operational reliability. Quantiles are assumption sensitivity, not calibrated forecasts.',
        )}
      </p>
    </Panel>
  )
}
