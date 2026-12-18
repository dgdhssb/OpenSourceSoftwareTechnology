import type { Sentence } from './citations'

export type ReviewLine = Sentence & {
  issues?: string[]
  reasons?: Record<number, string>
  accepted?: number[]
  suggested?: number[]
}
export type Draft = { sentences: ReviewLine[]; keep: boolean }
export type RangeMode = 'strict' | 'expand' | 'none'
export type Previous = { position: number; title: string; text: string; pending: boolean }
export type Section = {
  title: string
  hint: string
  ids: number[]
  paragraphs: Draft[]
  mode: RangeMode
  limit: number
}
export type Chapter = {
  position: number
  title: string
  hint: string
  refs: number[]
  mode: RangeMode
  extra: number[]
  limit: number
}
export type ResponseLine = {
  text: string
  refs: number[]
  issues?: string[]
  reasons?: Record<number, string>
}
export type ResponseSection = { paragraphs: { sentences: ResponseLine[] }[]; skipped?: number }

export const unique = (ids: number[]) => Array.from(new Set(ids))
export const nonempty = (p: Draft) => p.sentences.filter((s) => s.text.trim())
export const retained = (p: Draft) => p.keep && nonempty(p).length > 0
export const candidates = (s: Section, picked: number[]) =>
  s.mode === 'expand' ? picked.filter((id) => !s.ids.includes(id)) : []
// 旧草稿和仍在运行的旧服务会把空 refs 保存成问题。只消除旧规则，保留编号异常等提示。
function citationIssues(issues: string[] = []) {
  return issues.filter((issue) => issue !== '本句缺少引用，请选择依据' && issue !== '本句缺少引用')
}
export function restoreSection(s: Section): Section {
  return {
    ...s,
    paragraphs: s.paragraphs.map((p) => ({
      ...p,
      sentences: p.sentences.map((line) => ({ ...line, issues: citationIssues(line.issues) })),
    })),
    mode: s.mode === 'expand' || s.mode === 'none' ? s.mode : 'strict',
    limit: [1, 2, 3, 4, 5].includes(s.limit) ? s.limit : 3,
  }
}

// 材料在一次请求内只出现一次。前端的语料版本 ID 与请求内的顺序编号分开维护。
export const readyForDraft = (s: Section) => s.mode === 'none' || s.ids.length > 0
export function outputLines(s: Section, p: Draft) {
  return nonempty(p).map((line) => ({ text: line.text, ids: s.mode === 'none' ? [] : line.ids }))
}
export function preceding(plan: Section[], picked: number[], before: number): Previous[] {
  return plan.slice(0, before).flatMap((s, i) => {
    const text = s.paragraphs
      .filter(retained)
      .map((p) =>
        nonempty(p)
          .map((l) => l.text)
          .join('')
          .trim(),
      )
      .join('\n\n')
    return text
      ? [{ position: i + 1, title: s.title, text, pending: stats(s, picked).errors.length > 0 }]
      : []
  })
}
export function allocation(
  sections: Section[],
  picked: number[],
  plan: Section[] = sections,
  combine = false,
) {
  const ids = unique([
    ...sections.flatMap((s) => (s.mode === 'none' ? [] : s.ids)),
    ...sections.flatMap((s) => candidates(s, picked)),
  ])
  const position = (id: number) => ids.indexOf(id) + 1
  const chapters: Chapter[] = sections.map((s) => ({
    position: plan.indexOf(s) + 1,
    title: s.title,
    hint: s.hint,
    refs: s.mode === 'none' ? [] : s.ids.map(position),
    mode: s.mode,
    extra: candidates(s, picked).map(position),
    limit: s.mode === 'expand' ? s.limit : 0,
  }))
  const previous = combine
    ? preceding(plan, picked, chapters.at(-1)!.position - 1).filter(
        (p) => !chapters.some((c) => c.position === p.position),
      )
    : undefined
  return { ids, chapters, previous }
}

export function unpack(line: ResponseLine, ids: number[], chapter: Chapter): ReviewLine {
  if (chapter.mode === 'none')
    return { text: line.text, ids: [], issues: [], reasons: {}, accepted: [], suggested: [] }
  const issues = citationIssues(line.issues),
    reasons: Record<number, string> = {}
  const versions: number[] = []
  for (const n of line.refs) {
    if (
      !Number.isInteger(n) ||
      !ids[n - 1] ||
      (!chapter.refs.includes(n) && !chapter.extra.includes(n))
    ) {
      issues.push('未识别的来源已移除')
      continue
    }
    if (chapter.extra.includes(n)) reasons[ids[n - 1]] = line.reasons?.[n] || ''
    versions.push(ids[n - 1])
  }
  return {
    text: line.text,
    ids: unique(versions),
    issues,
    reasons,
    accepted: [],
    suggested: Object.keys(reasons).map(Number),
  }
}

export function allowed(s: Section, picked: number[], id: number) {
  return s.mode !== 'none' && picked.includes(id) && (s.ids.includes(id) || s.mode === 'expand')
}
export function pending(s: Section, line: ReviewLine, picked: number[]) {
  if (!line.text.trim()) return []
  if (s.mode === 'none') return []
  const reasons = [...(line.issues || [])]
  if (line.ids.some((id) => !allowed(s, picked, id))) reasons.push('有来源超出当前范围，请更换或移除')
  if (
    line.ids.some((id) => allowed(s, picked, id) && !s.ids.includes(id) && !line.accepted?.includes(id))
  )
    reasons.push('补充引用待确认')
  if (/[\[【［]\s*(?:材料\s*)?\d+(?:\s*[,，、–\-]\s*\d+)*\s*[\]】］]/.test(line.text))
    reasons.push('请删除手写编号，用下方的依据选择器添加引用')
  return reasons
}
export function stats(s: Section, picked: number[]) {
  const lines = s.paragraphs.filter(retained).flatMap(nonempty)
  const refs = unique(lines.flatMap((line) => line.ids)).filter((id) => allowed(s, picked, id))
  const core = refs.filter((id) => s.ids.includes(id))
  const extra = refs.filter((id) => !s.ids.includes(id))
  const suggested = extra.filter((id) =>
    lines.some((t) => t.ids.includes(id) && t.suggested?.includes(id)),
  )
  const unused = s.mode === 'none' ? [] : s.ids.filter((id) => !core.includes(id))
  const unresolved = lines.filter((line) => pending(s, line, picked).length).length
  const errors: string[] = []
  if (s.mode !== 'none' && lines.length && !core.length)
    errors.push('本节至少需要引用一条核心依据，整节不引用可改选“无需引用”')
  if (s.mode === 'expand' && extra.length > s.limit)
    errors.push('补充引用超过本节上限，请移除部分来源或调整上限')
  if (unresolved) errors.push('还有 ' + unresolved + ' 句待核实')
  return { core, extra, suggested, unused, unresolved, errors, lines: lines.length }
}
