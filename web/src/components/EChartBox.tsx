import { useEffect, useRef } from 'react'
import { init, use, type EChartsCoreOption } from 'echarts/core'
import { LineChart, BarChart, SankeyChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, ToolboxComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([LineChart, BarChart, SankeyChart, GridComponent, LegendComponent, TooltipComponent, DataZoomComponent, ToolboxComponent, CanvasRenderer])
export function EChartBox({ option, label, onSelect }: { option: EChartsCoreOption; label: string; onSelect?: (index: number) => void }) {
  const element = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!element.current) return
    const chart = init(element.current, undefined, { renderer: 'canvas' })
    chart.setOption({ animation: false, color: ['#155b72', '#94c790', '#1c916d', '#dcaa64'], ...option })
    if (onSelect)
      chart.on('click', (p) => {
        if (typeof p.dataIndex === 'number') onSelect(p.dataIndex)
      })
    const resize = new ResizeObserver(() => chart.resize())
    resize.observe(element.current)
    return () => {
      resize.disconnect()
      chart.dispose()
    }
  }, [option, onSelect])
  return <div role="img" aria-label={label} ref={element} style={{ width: '100%', height: 300, minWidth: 0 }} />
}
