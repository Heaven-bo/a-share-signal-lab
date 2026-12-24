import { useEffect, useRef } from 'react'
import { LineChart, CandlestickChart, BarChart } from 'echarts/charts'
import { DataZoomComponent, MarkPointComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsCoreOption } from 'echarts'

echarts.use([CandlestickChart, BarChart, DataZoomComponent, MarkPointComponent, LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

type TooltipParam = { dataIndex?: number }

export function chartTooltip(formatter: (index: number) => string) {
  return {
    trigger: 'axis' as const,
    triggerOn: 'mousemove|click' as const,
    confine: true,
    backgroundColor: 'rgba(8, 18, 34, 0.96)',
    borderColor: 'rgba(176, 207, 255, 0.28)',
    borderWidth: 1,
    textStyle: { color: '#e6effe', fontSize: 12 },
    axisPointer: {
      type: 'cross' as const,
      lineStyle: { color: 'rgba(255, 196, 94, 0.45)' },
      crossStyle: { color: 'rgba(255, 196, 94, 0.45)' },
      label: { backgroundColor: '#1b3556', color: '#e6effe' },
    },
    formatter: (raw: unknown) => {
      const list = (Array.isArray(raw) ? raw : [raw]) as TooltipParam[]
      return formatter(list[0]?.dataIndex ?? 0)
    },
  }
}

export function tipCard(title: string, rows: Array<[string, string]>) {
  const body = rows.map(([label, value]) => (
    `<div style="display:flex;justify-content:space-between;gap:18px;margin-top:4px;font-size:12px">`
    + `<span style="color:#9cb0ca">${label}</span>`
    + `<b style="color:#e6effe;font-weight:600">${value}</b></div>`
  )).join('')
  return `<div style="min-width:176px"><div style="color:#f6d48a;font-weight:700">${title}</div>${body}</div>`
}

export const axisText = { color: '#7f95b3', fontSize: 10 }
export const splitLine = { lineStyle: { color: 'rgba(151, 177, 218, 0.16)' } }
export const legendText = { color: '#9cb0ca', fontSize: 11 }

export function EChart({ option, height = 220, label }: { option: EChartsCoreOption; height?: number; label: string }) {
  const host = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)

  useEffect(() => {
    const node = host.current
    if (!node) return
    const instance = echarts.init(node, undefined, { renderer: 'canvas' })
    chart.current = instance
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(node)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    chart.current?.setOption(option, true)
  }, [option])

  return <div ref={host} className="echart-host" style={{ height }} role="img" aria-label={label} />
}
