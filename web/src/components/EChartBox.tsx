import { useEffect, useRef } from 'react'
import { init, use, type EChartsCoreOption } from 'echarts/core'
import { LineChart, BarChart, SankeyChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, ToolboxComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([LineChart, BarChart, SankeyChart, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, ToolboxComponent, CanvasRenderer])
type OptionPart = Record<string, unknown>
const parts = (v: unknown): OptionPart[] => (Array.isArray(v) ? v : v && typeof v === 'object' ? [v as OptionPart] : [])
export function EChartBox({ option, label, onSelect }: { option: EChartsCoreOption; label: string; onSelect?: (index: number) => void }) {
  const element = useRef<HTMLDivElement>(null)
  const chartRef = useRef<ReturnType<typeof init> | null>(null)
  const selectRef = useRef(onSelect)
  useEffect(() => {
    selectRef.current = onSelect
  }, [onSelect])
  useEffect(() => {
    if (!element.current) return
    const chart = init(element.current, undefined, { renderer: 'canvas' })
    chartRef.current = chart
    chart.on('click', (p) => {
      if (typeof p.dataIndex === 'number') selectRef.current?.(p.dataIndex)
    })
    const resize = new ResizeObserver(() => chart.resize())
    resize.observe(element.current)
    return () => {
      resize.disconnect()
      chart.dispose()
      chartRef.current = null
    }
  }, [])
  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return
    const previous = chart.getOption() ?? {}
    const next: EChartsCoreOption = { animation: false, color: ['#155b72', '#94c790', '#1c916d', '#dcaa64'], ...option }
    // Replace obsolete series/ranges without losing the current user interaction.
    // Legend selections are keyed by visible series names; obsolete names are ignored by ECharts.
    if (option.legend) next.legend = parts(option.legend).map((v, i) => ({ ...v, selected: parts(previous.legend)[i]?.selected ?? v.selected }))
    if (option.dataZoom)
      next.dataZoom = parts(option.dataZoom).map((v, i) => {
        const old = parts(previous.dataZoom)[i]
        return { ...v, ...(typeof old?.start === 'number' && typeof old?.end === 'number' ? { start: old.start, end: old.end } : {}) }
      })
    chart.setOption(next, { notMerge: true, lazyUpdate: true })
  }, [option])
  return <div role="img" aria-label={label} ref={element} style={{ width: '100%', height: 300, minWidth: 0 }} />
}
