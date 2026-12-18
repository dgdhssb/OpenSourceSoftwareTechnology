// A candidate always points at one particular occurrence in an immutable version.
// The model may annotate that occurrence. It never supplies the plotted value.
import type { Datum } from './evidence'
import type { Version } from './store'

export type Axis = 'object' | 'period' | 'matrix'
export type Point = {
  id: number
  token: string
  raw: string
  value: number
  offset: number
  suffix: string
  source: number
}
export type Marked = { id: number; text: string; annotated: string; points: Point[] }
export type Dimensions = {
  metric: string
  unit: string
  scope: string
  object: string
  period: string
}
export type Candidate = Point & Dimensions & { manual: boolean }
export type ChartRow = Datum & { raw: string; object: string; period: string; token: string }
export const unknown = '未注明'
const numeric = /[+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?/g
const decimals = (s: string) => Number(s.replaceAll(',', '').replace('−', '-'))
const compact = (s: string) => s.trim().normalize('NFKC').replace(/\s+/g, '')
const unitStart =
  /^(个百分点|万亿元|亿元|万元|元|万人|万家|万吨|千米|公里|吨|人|家|倍|[%％]|mph\b|km\/h\b|m\/s\b|ms\b|MB\b|GB\b)/
const identifier =
  /(?:第|表|图|页码?|编号|公式|式|文献|附录|章节|Table|Fig(?:ure)?|Page|Eq|p{1,2})[.、\s:：#（(]*$/i
const metadata =
  /^(?:年份?|年度|月份?|日|季[度]?(?!节)|小时|分钟|秒钟?|天|周|步(?:长)?|页|章|节|表|图|期|卷|点钟|years?\b|months?\b|hours?\b|mins?\b|minutes?\b|sec(?:onds?)?\b|days?\b|h\b)/i
export function markSources(versions: Pick<Version, 'id' | 'text'>[]): Marked[] {
  let serial = 0
  return versions.map(({ id, text }, i) => {
    const points: Point[] = []
    // Do not label identifiers, reference indices, horizons, big integer IDs or parts of ranges.
    const exclude = [
      ...text.matchAll(
        /https?:\/\/\S+|10\.\d{4,9}\/[^\s，。；]+|\[[\d,\s–-]+\]|【[\d,\s–-]+】|\b(?:19|20)\d{2}\s*[-~—至–]\s*(?:19|20)\d{2}/gi,
      ),
    ]
    let next = 0
    const annotated = text.replace(numeric, (raw: string, offset: number) => {
      const left = text.slice(Math.max(0, offset - 26), offset)
      const right = text.slice(offset + raw.length, offset + raw.length + 20).trimStart()
      while (next < exclude.length && exclude[next].index! + exclude[next][0].length <= offset)
        next++
      if (next < exclude.length && exclude[next].index! <= offset) return raw
      const value = decimals(raw)
      if (
        !Number.isFinite(value) ||
        Math.abs(value) > 1e15 ||
        (value !== 0 && Math.abs(value) < 1e-12) ||
        (value === 0 && /[1-9]/.test(raw.split(/[Ee]/)[0])) ||
        /[A-Za-z_@#\d.\/]$/.test(left) ||
        identifier.test(left) ||
        metadata.test(right) ||
        /^(?:[.\/]\d|[~～—–-]\s*\d|,\d{3}\b)/.test(right) ||
        /\d\s*[-~～–—/]\s*$/.test(left) ||
        (/^\-\d/.test(raw) && /\d\s*$/.test(left)) ||
        (/[\(（]\s*$/.test(left) && /^[)）]/.test(right) && Number.isInteger(value)) ||
        (/^(?:19|20)\d{2}$/.test(raw) && !unitStart.test(right))
      )
        return raw
      const token = 'D' + ++serial
      const suffix = right.match(unitStart)?.[1]?.replace('％', '%') || ''
      points.push({ id, source: i + 1, token, offset, raw, value, suffix })
      return '〔' + token + '〕' + raw
    })
    return { id, text, annotated, points }
  })
}

export function chartQuestion(goal: string) {
  return [
    '请为图表标注可比较的原始观测值。' + (goal || '找出最适合作比较的一组数据。'),
    '只选与目标有关且原文明确的〔D编号〕，每个标记只用一次。忽略页码、年份、编号、样本量和预测步数等背景数字。不得计算、换算、补值或使用材料外信息。',
    '回答的 text 每行严格写八列，用 | 分隔，不写表头或解释。依次是材料序号、标记（如 D1）、原数字（不含单位）、指标、单位、范围、对象、时间。refs 列出用到的材料序号。',
    '范围写明数据集、任务与其余实验条件，保留数据集后缀。对象填模型名或比较项。时间填年份或预测时长，不适用填“不适用”。单位缺失填“未注明”。同义字段保持一致，百分比用 %，区分总量、占比、增速和百分点。',
    '联系前文辨明“分别”“两者”的顺序，逐项对应模型和时间。不同条件保持分开。证据不足时省略，全部不足则回答“无可比数据”。',
  ].join('\n')
}

export function annotate(point: Point, fields: Dimensions, manual = true): Candidate {
  return { ...point, ...fields, manual }
}

export function parseAnnotations(answer: { text: string; refs: number[] }, inputs: Marked[]) {
  const tokens = new Map(inputs.flatMap((s) => s.points).map((p) => [p.token, p]))
  const candidates = new Map<string, Candidate>()
  const conflict = new Set<string>()
  let rejected = 0
  for (const line of answer.text.split(/\r?\n/).filter((x) => x.trim())) {
    const fields = line
      .trim()
      .replace(/^\||\|$/g, '')
      .split('|')
      .map((s) => s.trim())
    const [source, mark, raw, metric, unit, scope, object, period] = fields
    const token = mark?.replace(/^〔|〕$/g, '')
    const p = tokens.get(token)
    if (
      !p ||
      fields.length !== 8 ||
      fields.some((f) => !f || f.length > 100) ||
      source !== String(p.source) ||
      !answer.refs.includes(p.source) ||
      (raw !== p.raw && raw !== String(p.value)) ||
      conflict.has(token) ||
      (p.suffix && compact(unit) !== compact(p.suffix))
    ) {
      rejected++
      continue
    }
    // An inferred unit must be stated in the source (e.g. a header). Unspecified
    // units can still be reviewed, but only within their original version.
    const evidencedUnit =
      !missing(unit) && compact(inputs[p.source - 1].text).includes(compact(unit))
    const row = annotate(
      p,
      { metric, unit: evidencedUnit ? compact(unit) : unknown, scope, object, period },
      false,
    )
    if (candidates.has(token)) {
      // Conflicting interpretations of one occurrence cannot be silently resolved.
      if (JSON.stringify(row) !== JSON.stringify(candidates.get(token))) {
        conflict.add(token)
        candidates.delete(token)
        rejected += 2
      }
    } else candidates.set(token, row)
  }
  return { rows: [...candidates.values()], rejected }
}

// Deliberately narrow offline shortcut for complete annual financial statements.
// Never infer the indicator from the title of a note or from a common unit.
export function annualAmounts(inputs: Marked[]) {
  return inputs.flatMap(({ text, points }) => {
    const m = text
      .trim()
      .match(
        /^((?:19|20)\d{2}年)[，,]\s*([\u4e00-\u9fff]{2,30}经费)(?:为|达到|达)\s*([\d,.]+)\s*(万亿元|亿元|万元|元)(?:[，,。]|$)/,
      )
    const p = points[0]
    if (!m || !p || p.raw !== m[3] || p.suffix !== m[4]) return []
    return [
      annotate(
        p,
        { metric: m[2], unit: m[4], scope: '年度经费', object: '年度总额', period: m[1] },
        false,
      ),
    ]
  })
}

const missing = (s: string) =>
  /^(?:|无|未注明|未知|未提供|未说明|未提及|不详|不明|不确定|未标明|未给出|无单位|N\/A|NA|[-—])$/i.test(
    compact(s),
  )
export function needsEdit(r: Candidate) {
  if (
    [r.scope, r.object, r.metric].some((s) => missing(s) || compact(s) === '不适用') ||
    !r.unit.trim() ||
    !r.period.trim()
  )
    return '请补全指标、单位、范围、对象和时间。'
  if (r.suffix && compact(r.unit) !== compact(r.suffix)) return '单位与原文不符。'
  return ''
}
function periodKey(s: string) {
  const t = compact(s)
  if (/^(?:19|20)\d{2}$/.test(t)) return t + '年'
  const match = t.match(/^(\d+(?:\.\d+)?)(小时|分钟|秒|min|h|s)$/i)
  if (!match) return t
  return (
    Number(match[1]) *
      (/^(小时|h)$/i.test(match[2]) ? 3600 : /^(分钟|min)$/i.test(match[2]) ? 60 : 1) +
    '秒'
  )
}
function periodType(period: string) {
  const key = periodKey(period)
  if (/^\d{4}年$/.test(key)) return '年份'
  if (/^\d+(\.\d+)?秒$/.test(key)) return '时长'
  return key.replace(/\d+(\.\d+)?/g, '#')
}
export function groupKey(r: Candidate, axis: Axis) {
  const limited = missing(r.unit) || missing(r.period)
  return JSON.stringify([
    compact(r.metric),
    compact(r.unit),
    compact(r.scope),
    periodType(r.period),
    axis === 'object' ? periodKey(r.period) : axis === 'period' ? compact(r.object) : '',
    limited ? r.id : null,
  ])
}
export function groupTitle(r: Candidate, axis: Axis) {
  if (axis === 'period' && r.scope === '年度经费' && r.object === '年度总额') return r.metric
  const fixed = axis === 'object' ? r.period : axis === 'period' ? r.object : ''
  return [r.scope, r.metric, fixed === '不适用' ? '' : fixed].filter(Boolean).join(' · ')
}
export function groupsOf(rows: Candidate[], axis: Axis) {
  const map = new Map<string, Candidate[]>()
  for (const r of rows) {
    const key = groupKey(r, axis)
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(r)
  }
  return [...map].sort((a, b) => b[1].length - a[1].length)
}

export function toRows(input: Candidate[], axis: Axis): ChartRow[] {
  const rows = input.map((r) => ({
    id: r.id,
    token: r.token,
    value: r.value,
    raw: r.raw,
    label: axis === 'object' ? r.object : r.period,
    metric: groupTitle(r, axis),
    unit: missing(r.unit) ? '' : r.unit,
    period: r.period,
    object: r.object,
    year: Number(r.period.match(/^(\d{4})年?$/)?.[1] || 0),
  }))
  return axis === 'object'
    ? rows
    : rows.sort((a, b) =>
        periodKey(a.period).localeCompare(periodKey(b.period), 'zh', { numeric: true }),
      )
}
export function compareError(rows: Candidate[], axis: Axis) {
  if (rows.length < 2) return '至少选两项可比的数据。可以切换比较方式或补充语料。'
  if (rows.some(needsEdit)) return '请先补齐每项的比较条件。'
  if (groupsOf(rows, axis).length !== 1) return '指标、单位、范围或固定条件不同，请分开比较。'
  if (rows.length > 30) return '最多保留 30 项数据，请缩小范围。'
  if (axis !== 'object' && rows.some((r) => missing(r.period) || r.period === '不适用'))
    return '按时间比较需要明确的年份或预测时长。'
  if (new Set(rows.map((r) => r.token)).size !== rows.length) return '同一个原文数字只能使用一次。'
  const keys = rows.map((r) => JSON.stringify([compact(r.object), periodKey(r.period)]))
  if (new Set(keys).size !== rows.length)
    return '同一对象和时间有多条结果，请核对条件，每组只保留一条。'
  if (axis === 'matrix') {
    const objects = new Set(rows.map((r) => r.object)),
      periods = new Set(rows.map((r) => r.period))
    if (objects.size < 2 || periods.size < 2 || objects.size > 5 || periods.size > 12)
      return '交叉表需要 2 至 5 个对象和 2 至 12 个时间点。'
    if (
      objects.size * periods.size !== rows.length ||
      new Set(rows.map((r) => periodKey(r.period))).size !== periods.size ||
      new Set(rows.map((r) => compact(r.object))).size !== objects.size
    )
      return '每个对象在每个时间都需要一条数据。请检查缺项或名称，系统不会补零。'
  }
  return ''
}
export function pieError(rows: Candidate[], axis: Axis) {
  const first = rows[0]
  if (
    !first ||
    axis !== 'object' ||
    missing(first.unit) ||
    /MAE|RMSE|MSE|准确|误差|平均|变化|增速|增幅|增长|同比|环比|率|得分|百分点|指数|中位/i.test(
      first.metric,
    ) ||
    rows.some((r) => r.value < 0) ||
    !rows.some((r) => r.value > 0)
  )
    return '饼图只适合相同时间、同一总体的非负组成项，不能展示误差或趋势。'
  if (first.unit === '%' && Math.abs(rows.reduce((s, r) => s + r.value, 0) - 100) > 0.01)
    return '百分比组成项合计应为 100%。'
  return ''
}
