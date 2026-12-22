import { EChartBox } from './EChartBox'
import { useLocale } from '../i18n'
import { type Observation, numeric, combined } from '../model'
import { fmt } from '../shared'
export function PulseChart({ data, selected, onSelect }: { data: Observation[]; selected: number; onSelect: (n: number) => void }) {
  const { t } = useLocale()
  const option = {
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0 },
    grid: { left: 55, right: 55, bottom: 62, top: 38 },
    toolbox: { feature: { saveAsImage: {} } },
    xAxis: { type: 'category', data: data.map((d) => String(d.year)) },
    yAxis: [
      { type: 'value', name: 'GW' },
      { type: 'value', name: 'TWh' },
    ],
    dataZoom: [{ type: 'inside' }],
    series: [
      {
        name: t('Wind'),
        type: 'bar',
        stack: 'capacity',
        data: data.map((d) => numeric(d.wind.net_summer_capacity_gw)),
      },
      {
        name: t('Solar'),
        type: 'bar',
        stack: 'capacity',
        data: data.map((d) => numeric(d.solar.net_summer_capacity_gw)),
      },
      {
        name: t('Wind + solar generation'),
        type: 'line',
        yAxisIndex: 1,
        data: data.map((d) => combined(d).generation),
      },
    ],
  }
  return (
    <>
      <div className="chart-title-row">
        <span>{t('Installed capacity & annual generation')}</span>
        <small>
          {t('Separate GW and TWh axes')} · {selected}
        </small>
      </div>
      <EChartBox option={option} label={t('Installed capacity & annual generation')} onSelect={(i) => onSelect(data[i].year)} />
      <EChartBox
        label={t('Share of total net generation')}
        option={{
          tooltip: { trigger: 'axis' },
          grid: { left: 55, right: 30, bottom: 40, top: 25 },
          xAxis: { type: 'category', data: data.map((d) => String(d.year)) },
          yAxis: { type: 'value', name: '%' },
          series: [{ name: t('Wind + solar share'), type: 'line', data: data.map((d) => combined(d).share), smooth: true }],
        }}
      />
    </>
  )
}
export function GenerationFlow({ row }: { row: Observation }) {
  const { t } = useLocale()
  const total = numeric(row.total_generation_twh),
    solar = numeric(row.solar.generation_twh),
    wind = numeric(row.wind.generation_twh),
    other = total - solar - wind
  const source = t('Total generation'),
    labels = [t('Solar'), t('Wind'), t('Other generation')]
  return (
    <>
      <div className="flow-total">
        <strong>{fmt(total, 2)}</strong> <span>{t('TWh total net generation')}</span>
      </div>
      <EChartBox
        label={t('Observed annual electricity generation partition, wind, solar and all other generation')}
        option={{
          tooltip: { trigger: 'item', valueFormatter: (v: unknown) => String(v) + ' TWh' },
          series: [
            {
              type: 'sankey',
              top: 15,
              left: 12,
              right: 110,
              bottom: 15,
              nodeAlign: 'justify',
              nodeWidth: 10,
              nodeGap: 15,
              emphasis: { focus: 'adjacency' },
              label: { fontSize: 10 },
              data: [{ name: source }, ...labels.map((name) => ({ name }))],
              links: labels.map((target, i) => ({ source, target, value: [solar, wind, other][i] })),
            },
          ],
        }}
      />
      <p className="caption">
        {t('Observed energy partition, not a power-flow or capacity-conversion model. “Other” is the residual of total net generation.')}
      </p>
    </>
  )
}
