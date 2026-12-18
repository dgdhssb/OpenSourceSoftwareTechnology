import { rounded } from './evidence'
import type { Axis, ChartRow } from './chartData'
const palette = [
  '#3566d9',
  '#10958b',
  '#e28b38',
  '#8462ca',
  '#c85d7e',
  '#268bad',
  '#508344',
  '#996d50',
  '#8b92af',
  '#3b4264',
  '#c24830',
  '#6b71ba',
]
export type Kind = 'line' | 'bar' | 'pie' | 'table'
export function draw(canvas: HTMLCanvasElement, rows: ChartRow[], kind: Kind, axis: Axis) {
  const periods = [...new Set(rows.map((r) => r.period))]
  const matrix = axis === 'matrix'
  const w = 900,
    h = matrix
      ? 90 + periods.length * 42
      : kind === 'table'
        ? 90 + rows.length * 42
        : kind === 'pie'
          ? 440
          : 420
  canvas.width = w * 2
  canvas.height = h * 2
  const ctx = canvas.getContext('2d')!
  ctx.scale(2, 2)
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, w, h)
  function label(
    s: string,
    x: number,
    y: number,
    align: CanvasTextAlign = 'center',
    color = '#344967',
    size = 16,
    max = 210,
  ) {
    ctx.fillStyle = color
    ctx.font = size + 'px "Microsoft YaHei", sans-serif'
    ctx.textAlign = align
    ctx.textBaseline = 'middle'
    ctx.fillText(s, x, y, max)
  }
  if (!rows.length) return
  const vals = rows.map((r) => r.value)
  const unit = rows[0].unit
  const metric = rows[0].metric
  label(
    metric + (unit ? '（' + unit + '）' : '（原文未注明单位）'),
    28,
    24,
    'left',
    '#243d68',
    19,
    830,
  )
  if (matrix) {
    const objects = [...new Set(rows.map((r) => r.object))]
    const width = (w - 44) / (objects.length + 1)
    for (const [i, period] of ['时间', ...periods].entries()) {
      const y = 48 + i * 42
      ctx.fillStyle = !i ? '#e2ebfc' : i % 2 ? '#f6f8fd' : '#fff'
      ctx.fillRect(22, y, w - 44, 42)
      label(period, 22 + width / 2, y + 21, 'center', '#354c70', 17, width - 12)
      objects.forEach((name, j) => {
        const row = rows.find((r) => r.period === period && r.object === name)
        label(
          i ? (row?.raw ?? '—') : name,
          22 + (j + 1.5) * width,
          y + 21,
          'center',
          i ? '#164994' : '#354c70',
          17,
          width - 12,
        )
      })
    }
    return
  }
  if (kind === 'table') {
    for (let i = 0; i <= rows.length; i++) {
      const y = 48 + i * 42
      ctx.fillStyle = i === 0 ? '#e2ebfc' : i % 2 ? '#f6f8fd' : '#fff'
      ctx.fillRect(22, y, w - 44, 42)
      const prev = i > 1 ? rows[i - 2].value : null,
        v = rows[i - 1]?.value
      label(i ? rows[i - 1].label : '类别', 52, y + 21, 'left', '#354c70', 17, 300)
      label(i ? rows[i - 1].raw : '数值', 540, y + 21, 'right')
      label(
        !i
          ? axis === 'object'
            ? '单位'
            : '较上一项变化'
          : axis === 'object'
            ? unit || '未注明'
            : prev == null
              ? '—'
              : unit === '%'
                ? rounded(v - prev) + ' 个百分点'
                : prev <= 0
                  ? '—'
                  : rounded(((v - prev) / prev) * 100) + '%',
        835,
        y + 21,
        'right',
      )
    }
    return
  }
  if (kind === 'pie') {
    const total = vals.reduce((x, y) => x + y, 0)
    if (total <= 0 || vals.some((v) => v < 0)) return
    let angle = -Math.PI / 2
    rows.forEach((row, i) => {
      const end = angle + (row.value / total) * Math.PI * 2
      ctx.beginPath()
      ctx.moveTo(240, 236)
      ctx.arc(240, 236, 178, angle, end)
      ctx.closePath()
      ctx.fillStyle = palette[i % palette.length]
      ctx.fill()
      ctx.strokeStyle = '#fff'
      ctx.lineWidth = 2
      ctx.stroke()
      const y = 68 + i * 30
      ctx.fillRect(470, y - 6, 12, 12)
      label(row.label, 496, y, 'left', '#253957', 16, 160)
      label(row.raw, 752, y, 'right', '#35516e', 16, 95)
      label(rounded((row.value / total) * 100) + '%', 872, y, 'right', '#35516e', 16, 106)
      angle = end
    })
    return
  }
  const min = Math.min(...vals, 0),
    max = Math.max(...vals, 0)
  const raw = (max - min || 1) / 5
  const base = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((n) => n * base >= raw) || 10) * base
  const bottom = Math.floor(min / step)
  const ticks = Math.ceil(max / step) - bottom || 5
  const lo = bottom * step,
    range = ticks * step
  const x = (i: number) => 104 + ((i + 0.5) * 760) / rows.length
  const y = (n: number) => 338 - (260 * (n - lo)) / range
  for (let i = 0; i <= ticks; i++) {
    const tick = (bottom + i) * step,
      ty = y(tick)
    ctx.fillStyle = '#dee6f2'
    ctx.fillRect(104, ty, 760, 1)
    label(String(+tick.toPrecision(6)), 90, ty, 'right', '#687f9e', 15, 88)
  }
  ctx.fillStyle = '#adbcd4'
  ctx.fillRect(104, y(0), 760, 1.4)
  if (kind === 'line') {
    ctx.beginPath()
    vals.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))))
    ctx.strokeStyle = palette[0]
    ctx.lineWidth = 4
    ctx.stroke()
  }
  const bw = Math.min(64, 440 / vals.length)
  rows.forEach((r, i) => {
    const px = x(i),
      py = y(r.value)
    ctx.fillStyle = palette[0]
    if (kind === 'bar') ctx.fillRect(px - bw / 2, y(0), bw, py - y(0))
    else {
      ctx.beginPath()
      ctx.arc(px, py, 6, 0, 2 * Math.PI)
      ctx.fill()
    }
    label(r.label, px, 389, 'center', '#516482', 16, 730 / rows.length)
    label(r.raw, px, py + (r.value >= 0 ? -21 : 20), 'center', '#164994', 16, 730 / rows.length)
  })
}
