import { Cite, plugins } from '@citation-js/core'
import '@citation-js/plugin-bibtex'
import '@citation-js/plugin-ris'
import type { Version, Publication } from './store'
// 默认 ASCII 转义会丢失中文题名，自动生成的英文键也可能重复。
Object.assign(plugins.config.get('@bibtex').format, { asciiOnly: false, useIdAsLabel: true })
const types: Record<string, string> = {
  journal: 'article-journal',
  book: 'book',
  web: 'webpage',
  conference: 'paper-conference',
  thesis: 'thesis',
  report: 'report',
}
export function readRecords(raw: string) {
  const data = new Cite(raw.trim()).data
  return data
    .filter((r) => r.title)
    .map((r) => {
      const p: Publication = {
        kind: Object.keys(types).find((k) => types[k] === r.type) || 'auto',
        year: String(r.issued?.['date-parts']?.[0]?.[0] || ''),
        journal: r['container-title'] || '',
        volume: String(r.volume || ''),
        issue: String(r.issue || ''),
        pages: String(r.page || ''),
        publisher: r.publisher || '',
        place: r['publisher-place'] || '',
        doi: r.DOI || '',
      }
      return {
        source_title: String(r.title),
        source_ref: String(r.URL || ''),
        publication: p,
        author: (r.author || [])
          .map((a: any) => a.literal || [a.family, a.given].filter(Boolean).join(', '))
          .join('；'),
      }
    })
}
export function exportRecords(versions: Version[], format: 'bibtex' | 'ris') {
  const data = versions.map((v) => {
    const p = v.publication || {}
    const item = {
      id: 'trace' + v.id,
      type: types[p.kind || ''] || (p.journal ? 'article-journal' : 'report'),
      title: v.source_title,
      author: v.author
        ? v.author.split(/[；;]/).map((literal) => ({ literal: literal.trim() }))
        : undefined,
      issued: p.year ? { 'date-parts': [[Number(p.year)]] } : undefined,
      DOI: p.doi,
      URL: /^https?:\/\//i.test(v.source_ref) ? v.source_ref : undefined,
      'publisher-place': p.place,
      publisher: p.publisher,
      'container-title': p.journal,
      volume: p.volume,
      issue: p.issue,
      page: p.pages,
      note: v.locator,
    }
    return Object.fromEntries(Object.entries(item).filter(([, value]) => value))
  })
  return new Cite(data).format(format)
}
