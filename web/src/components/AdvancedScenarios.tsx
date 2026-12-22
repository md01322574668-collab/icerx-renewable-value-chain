import { useState } from 'react'
import { EChartBox } from './EChartBox'
import { type Mode, Panel } from '../shared'
import { getLocale } from '../i18n'
import fixture from '../advanced-fixture.json'
import { type Assumptions } from '../model'
type Grid = typeof fixture.grid
type Sensitivity = typeof fixture.sensitivity
const text = (en: string, zh: string) => (getLocale() === 'zh' ? zh : en)
export function AdvancedScenarios({ mode, assumptions }: { mode: Mode; assumptions: Assumptions }) {
  const [view, setView] = useState<'sensitivity' | 'grid'>('sensitivity'),
    [sense, setSense] = useState<Sensitivity>(fixture.sensitivity),
    [grid, setGrid] = useState<Grid>(fixture.grid)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [live, setLive] = useState(false)
  async function run() {
    setBusy(true)
    setError('')
    try {
      const endpoint = view === 'sensitivity' ? '/api/v2/sensitivity' : '/api/v2/grid/dispatch'
      const body =
        view === 'sensitivity'
          ? { scenario: assumptions, trials: 200, seed: 42 }
          : {
              load_mw: assumptions.load_mw,
              solar_capacity_mw: 120,
              wind_capacity_mw: 80,
              battery_power_mw: 30,
              battery_energy_mwh: 120,
              roundtrip_efficiency_pct: assumptions.roundtrip_efficiency_pct,
            }
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!response.ok) throw new Error('Configured solver unavailable (' + response.status + ')')
      const data = await response.json()
      if (view === 'sensitivity') setSense(data)
      else setGrid(data)
      setLive(true)
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }
  const keys = ['solar_capacity_gw', 'wind_capacity_gw'] as const
  return (
    <Panel title={text('Advanced scenario engines', '进阶情景引擎')} kicker={text('Hypothetical inputs · not observations', '假设输入 · 非观测值')}>
      <div className="segmented">
        <button
          className={view === 'sensitivity' ? 'selected' : ''}
          onClick={() => {
            setView('sensitivity')
            setLive(false)
          }}
        >
          {text('Sensitivity interval', '敏感性区间')}
        </button>
        <button
          className={view === 'grid' ? 'selected' : ''}
          onClick={() => {
            setView('grid')
            setLive(false)
          }}
        >
          {text('24h synthetic dispatch', '24 小时抽象调度')}
        </button>
      </div>
      <p className="caption">
        {live && mode === 'connected'
          ? text('Connected computed result', '连接模式实时计算结果')
          : text(
              'Bundled precomputed illustrative fixture; connect an installed API to solve current inputs.',
              '内置已预计算的示例；连接本地 API 后可计算当前输入。',
            )}
      </p>
      {mode === 'connected' && (
        <button className="primary" disabled={busy} onClick={run}>
          {busy ? text('Computing…', '计算中…') : text('Run configured engine', '运行配置引擎')}
        </button>
      )}
      {error && <p role="alert">{error}</p>}
      {view === 'sensitivity' ? (
        <EChartBox
          label={text('Capacity factor sensitivity p5 p50 p95', '容量因子敏感性 p5 p50 p95')}
          option={{
            tooltip: { trigger: 'axis' },
            legend: { bottom: 0 },
            grid: { left: 80, right: 30, top: 25, bottom: 55 },
            xAxis: { type: 'value', name: 'GW' },
            yAxis: { type: 'category', data: [text('Solar', '光伏'), text('Wind', '风电')] },
            series: ['p5', 'p50', 'p95'].map((q) => ({
              name: q,
              type: 'bar',
              data: keys.map((k) => Number((sense.data.bands[k] as Record<string, string>)[q])),
            })),
          }}
        />
      ) : (
        <>
          <EChartBox
            label={text('Abstract hourly dispatch', '抽象逐时调度')}
            option={{
              tooltip: { trigger: 'axis' },
              legend: { bottom: 0 },
              grid: { left: 55, right: 30, top: 25, bottom: 55 },
              xAxis: { type: 'category', data: grid.data.hourly.map((r) => r.hour) },
              yAxis: { type: 'value', name: 'MW' },
              series: [
                ['solar_dispatch_mw', text('Solar', '光伏')],
                ['wind_dispatch_mw', text('Wind', '风电')],
                ['battery_discharge_mw', text('Battery discharge', '电池放电')],
                ['backup_mw', text('Backup', '平衡供给')],
                ['battery_charge_mw', text('Battery charge', '电池充电')],
              ].map(([key, name]) => ({
                name,
                type: 'line',
                areaStyle: {},
                data: grid.data.hourly.map((r) => Number(r[key as keyof typeof r]) * (key === 'battery_charge_mw' ? -1 : 1)),
              })),
            }}
          />
          <p>
            {text('Maximum balance error', '最大平衡误差')}: {grid.data.maximum_balance_error_mw} MW
          </p>
        </>
      )}
      {view === 'sensitivity' && sense.data.sensitivity_rank && (
        <EChartBox
          label={text('Parameter swing ranking', '参数变化影响排序')}
          option={{
            tooltip: { trigger: 'axis' },
            grid: { left: 110, right: 45, top: 25, bottom: 30 },
            xAxis: { type: 'value', name: 'GW' },
            yAxis: { type: 'category', data: sense.data.sensitivity_rank.map((r) => r.parameter) },
            series: [{ type: 'bar', data: sense.data.sensitivity_rank.map((r) => Number(r.swing_gw)) }],
          }}
        />
      )}
      <p className="caption">
        {text(
          'Illustrative single bus, not actual electricity network topology or operational reliability. Quantiles are assumption sensitivity, not calibrated forecasts.',
          '抽象单母线示例，不代表实际电网拓扑或运行可靠性。分位数反映参数敏感性，不是校准预测。',
        )}
      </p>
    </Panel>
  )
}
