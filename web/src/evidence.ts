import { reviewSentences, inlineIds } from './citations'
import { version, entry, type Block, type Version } from './store'

export type Datum = {
  id: number
  label: string
  metric: string
  value: number
  unit: string
  year: number
}
const money: Record<string, number> = { 万亿元: 10000, 亿元: 1, 万元: 0.0001, 元: 1e-8 }
function quantities(text: string) {
  const clean = text
    .replace(/(?<=\d)[,，](?=\d{3}(?!\d))/g, '')
    .replaceAll('％', '%')
    .replace(/(?<=[\d%])[-–—~～](?=\d)/g, '至')
  return Array.from(
    clean.matchAll(
      /([+-]?\d+(?:\.\d+)?)\s*(个百分点|万亿元|亿元|万元|元|万人|万家|万吨|千米|公里|小时|分钟|个|项|次|吨|人|家|米|年|倍|%|[a-zA-Z]{1,5}\b)?/g,
    ),
    (m) => ({
      value: +m[1],
      unit: m[2] || '',
      raw: m[0].trim(),
      index: m.index!,
      precision: m[1].split('.')[1]?.length || 0,
      prefix: clean.slice(Math.max(0, m.index! - 24), m.index),
    }),
  )
}
export function measurements(v: Version): Datum[] {
  const title = entry(v.entry_id).title
  const topic = title.replace(/(?:19|20)\d{2}年?/g, '').trim()
  let year = Number((title + ' ' + v.text).match(/(?:19|20)\d{2}(?=年)/)?.[0] || 0)
  const data: Datum[] = []
  for (const q of quantities(v.text).slice(0, 500)) {
    if (q.unit === '年' && q.value >= 1900 && q.value <= 2100) {
      year = q.value
      continue
    }
    if (!q.unit && Number.isInteger(q.value) && q.value >= 1900 && q.value <= 2100) continue
    const label = year ? year + '年' : title
    const name =
      topic ||
      q.prefix
        .split(/[，。；、：\n]/)
        .pop()
        ?.replace(/(为|达|达到|是|约)$/, '') ||
      '数值'
    const kind =
      q.unit === '%'
        ? /增长|同比|增速|下降/.test(q.prefix)
          ? '增速'
          : /占|比重/.test(q.prefix)
            ? '占比'
            : ''
        : ''
    const explicit = q.prefix
      .split(/[，。；、：\n]/)
      .pop()
      ?.match(/^(.{1,20}经费)(?:为|达|达到|是|约)?$/)?.[1]
    const metric = money[q.unit] && explicit ? explicit : name + kind
    data.push({ id: v.id, label, year, metric, value: q.value, unit: q.unit })
  }
  return data
}
export function rounded(n: number) {
  return Number(n.toFixed(2)).toString()
}
export function summary(rows: Datum[]) {
  const a = rows[0],
    b = rows[rows.length - 1]
  if (rows.length < 2) return ''
  const delta = b.value - a.value
  const change =
    delta === 0
      ? '持平'
      : (delta > 0 ? '增加' : '减少') + rounded(Math.abs(delta)) + (a.unit === '%' ? '个百分点' : a.unit)
  return (
    a.label +
    '至' +
    b.label +
    '，' +
    a.metric +
    '从' +
    a.value +
    a.unit +
    '变为' +
    b.value +
    b.unit +
    '，' +
    change +
    (a.unit !== '%' && a.value > 0 && delta !== 0
      ? '，' + (delta > 0 ? '增长' : '下降') + rounded(Math.abs((delta / a.value) * 100)) + '%'
      : '') +
    '。'
  )
}
export type Claim = {
  block: number
  seq: number
  from: number
  to: number
  text: string
  ids: number[]
  legacy: boolean
}
export type Finding = { topic: string; reason: string; suggestion?: string }
export function claims(blocks: Block[]) {
  const rows: Claim[] = []
  blocks.forEach((b, block) => {
    if (b.kind !== 'paragraph' || !b.content.trim()) return
    const legacy = !!b.meta?.refs?.length && !(b.meta.rich && inlineIds(b.meta.rich).length)
    let from = 1,
      seq = 0
    for (const group of reviewSentences(b)) {
      for (const f of group) {
        const to = from + f.text.length
        if (f.text.trim())
          rows.push({
            block,
            seq: ++seq,
            from,
            to,
            text: f.text,
            ids: legacy ? b.meta!.refs! : f.ids,
            legacy,
          })
        from = to + (legacy ? 0 : f.ids.length)
      }
      from += 2
    }
  })
  return rows
}
export function inspectClaim(line: Claim): Finding[] {
  const { text, ids } = line
  const issues: Finding[] = []
  const values = quantities(text)
  if (!ids.length) {
    if (values.length || /研究表明|据统计|调查显示|数据显示|证实|显著|翻倍/.test(text))
      issues.push({
        topic: '缺少引用',
        reason: '这句话包含数据或研究结论，未找到句内依据。请补充出处。',
      })
    return issues
  }
  if (line.legacy) {
    if (line.seq === 1)
      issues.push({
        topic: '段落引用',
        reason: '本段仅记录了整段来源。请先使用“逐句标注引用”，再核对每句的证据。',
      })
    return issues
  }
  const refs = ids.map(version)
  const missing = refs.filter(
    (v) =>
      !v.origin &&
      !v.source_ref.trim() &&
      !v.publication?.doi &&
      !v.publication?.journal &&
      !v.publication?.publisher &&
      !v.locator.trim(),
  )
  if (missing.length)
    issues.push({
      topic: '出处待补',
      reason:
        missing.map((v) => '《' + v.source_title + '》').join('、') +
        '缺少可追查的原件、链接、出版信息或原文位置。请核实出处并补录。',
    })
  const evidence = refs.flatMap((v) => quantities(v.text))
  const facts = refs.flatMap(measurements).sort((a, b) => a.year - b.year)
  const computed: { value: number; unit: string; why: string }[] = []
  for (const unit of new Set(facts.map((x) => x.unit))) {
    const group = facts.filter((r) => r.unit === unit)
    if (group.length !== 2 || !group[0].year || group[0].year === group[1].year) continue
    const [a, b] = group
    if (a.metric !== b.metric) continue
    const diff = b.value - a.value
    computed.push({
      value: diff,
      unit: unit === '%' ? '个百分点' : unit,
      why: b.value + ' − ' + a.value + ' = ' + rounded(diff),
    })
    if (a.value <= 0) continue
    const growth = (diff / a.value) * 100
    const calc =
      '（' + b.value + ' − ' + a.value + '）÷ ' + a.value + ' × 100% = ' + rounded(growth) + '%'
    if (unit !== '%') computed.push({ value: growth, unit: '%', why: calc })
    if (
      unit !== '%' &&
      /翻倍|翻一番|增长一倍/.test(text) &&
      !/未|接近|几乎|近乎|将近|尚差|不到|不足/.test(text) &&
      b.value < 2 * a.value
    ) {
      issues.push({
        topic: '计算不符',
        reason: calc + '，没有达到翻倍所需的 ' + rounded(2 * a.value) + unit + '。',
        suggestion: summary(group),
      })
    }
  }
  const absent: string[] = []
  for (const q of values) {
    if (q.unit === '年' && q.value < 100) continue
    const matches = (e: { unit: string; value: number }) => {
      if (e.unit !== q.unit && !(money[e.unit] && money[q.unit])) return false
      const n = (e.value * (money[e.unit] || 1)) / (money[q.unit] || 1)
      return Math.abs(n - q.value) <= (q.unit !== e.unit ? 0.5 * Math.pow(10, -q.precision) : 1e-7)
    }
    if (evidence.some(matches)) continue
    const calc = computed.filter((c) => c.unit === q.unit)
    if (
      calc.some(
        (c) =>
          Math.abs((/减少|下降|降低|低于/.test(q.prefix) ? -c.value : c.value) - q.value) <
          0.5 * Math.pow(10, -q.precision) + 1e-7,
      )
    )
      continue
    if (
      calc.length === 1 &&
      (q.unit === '个百分点' || (q.unit === '%' && /增幅|累计增长|同比增长|增长率|下降/.test(q.prefix)))
    ) {
      issues.push({
        topic: '复核计算',
        reason:
          q.raw + ' 与两条依据的计算结果不同。按起止年份计算，' + calc[0].why + '。请核对比较口径。',
      })
    } else absent.push(q.raw)
  }
  if (absent.length)
    issues.push({
      topic: '数字待核',
      reason:
        '未在本句依据中直接匹配到 ' +
        [...new Set(absent)].join('、') +
        '。请核对单位、取整、推算过程或补充来源。',
    })
  if (
    /证实|必然|导致|决定性|驱动力|高质量|历史高位|线性增长|可持续|显著性|充分说明|毫无疑问/.test(text) &&
    !refs.some((v) => v.text.includes(text.trim()))
  ) {
    issues.push({
      topic: '推断待核',
      reason: '本句包含因果、极值或较强的判断。请核实所引材料能否支持这一推断，必要时改成直接描述数据。',
    })
  }
  return issues
}
