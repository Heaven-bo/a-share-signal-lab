import { LineChart, CandlestickChart, BarChart } from 'echarts/charts'
import {
  DataZoomComponent,
  MarkPointComponent,
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  CandlestickChart,
  BarChart,
  DataZoomComponent,
  MarkPointComponent,
  LineChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  CanvasRenderer,
])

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

function escapeText(s: string) {
  return s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

export function tipCard(title: string, rows: Array<[string, string]>) {
  const body = rows
    .map(
      ([label, value]) =>
        `<div style="display:flex;justify-content:space-between;gap:18px;margin-top:4px;font-size:12px">` +
        `<span style="color:#9cb0ca">${escapeText(label)}</span>` +
        `<b style="color:#e6effe;font-weight:600">${escapeText(value)}</b></div>`,
    )
    .join('')
  return `<div style="min-width:176px"><div style="color:#f6d48a;font-weight:700">${escapeText(title)}</div>${body}</div>`
}

export const axisText = { color: '#7f95b3', fontSize: 10 }
export const splitLine = { lineStyle: { color: 'rgba(151, 177, 218, 0.16)' } }
export const legendText = { color: '#9cb0ca', fontSize: 11 }
export { echarts }
