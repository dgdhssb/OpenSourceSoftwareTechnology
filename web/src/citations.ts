import type { JSONContent } from '@tiptap/core'
import type { Block } from './store'

export type Sentence = { text: string; ids: number[] }
export type Fragment = Sentence & { nodes: JSONContent[] }

export function markers(ids: number[]): JSONContent[] {
  return ids.map((versionId) => ({ type: 'citation', attrs: { versionId } }))
}

export function inlineIds(doc: JSONContent): number[] {
  const ids = new Set<number>()
  for (const p of doc.content || [])
    for (const n of p.content || []) if (n.type === 'citation') ids.add(n.attrs!.versionId)
  return [...ids]
}

export function draftContent(sentences: Sentence[]): JSONContent {
  return {
    type: 'doc',
    content: [
      {
        type: 'paragraph',
        content: sentences.flatMap(({ text, ids }) => [{ type: 'text', text }, ...markers(ids)]),
      },
    ],
  }
}

function original(b: Block): JSONContent {
  return (
    b.meta?.rich || {
      type: 'doc',
      content: b.content.split('\n').map((text) => ({
        type: 'paragraph',
        content: text ? [{ type: 'text', text }] : [],
      })),
    }
  )
}

// 旧稿没有句内节点，展示时保留原来的段尾引用，不改写已保存的版本。
export function editorContent(b: Block): JSONContent {
  const doc = original(b)
  const ids = b.meta?.refs || []
  if (!ids.length || inlineIds(doc).length) return doc
  const paras = [...doc.content!]
  const last = paras.pop()!
  paras.push({ ...last, content: [...(last.content || []), ...markers(ids)] })
  return { ...doc, content: paras }
}

// 按完整文字断句，再切回原字体片段，避免加粗数字、引号或小数点造成断句错误。
function splitText(nodes: JSONContent[]): Fragment[] {
  const str = nodes.map((n) => (n.type === 'hardBreak' ? '\n' : n.text || '')).join('')
  const parts: string[] = []
  let start = 0
  for (const match of str.matchAll(/[。！？!?；;]+[”’」』）"]*|\.(?=\s)|\n/gu)) {
    const end = match.index! + match[0].length
    parts.push(str.slice(start, end))
    start = end
  }
  if (!parts.length || start < str.length) parts.push(str.slice(start))
  let i = 0,
    offset = 0
  return parts.map((text) => {
    const items: JSONContent[] = []
    let remaining = text.length
    while (remaining > 0) {
      const node = nodes[i]
      const value = node.text ?? '\n'
      const size = Math.min(value.length - offset, remaining)
      items.push(
        node.type === 'hardBreak' ? node : { ...node, text: value.slice(offset, offset + size) },
      )
      offset += size
      remaining -= size
      if (offset === value.length) {
        i++
        offset = 0
      }
    }
    return { nodes: items, text, ids: [] }
  })
}

export function reviewSentences(b: Block): Fragment[][] {
  const groups = original(b).content!.map((p) => {
    const out: Fragment[] = []
    let pending: JSONContent[] = []
    for (const n of p.content || []) {
      if (n.type !== 'citation') {
        pending.push(n)
        continue
      }
      if (pending.length || !out.length) out.push(...splitText(pending))
      pending = []
      const ids = out[out.length - 1].ids
      if (!ids.includes(n.attrs!.versionId)) ids.push(n.attrs!.versionId)
    }
    if (pending.length) out.push(...splitText(pending))
    return out
  })
  const visible = groups.flat().filter((s) => s.text.trim())
  if (visible.length === 1 && !inlineIds(original(b)).length) visible[0].ids = [...(b.meta?.refs || [])]
  return groups
}

export function reviewedContent(groups: Fragment[][]): JSONContent {
  return {
    type: 'doc',
    content: groups.map((sentences) => ({
      type: 'paragraph',
      content: sentences.flatMap((s) => [...s.nodes, ...markers(s.ids)]),
    })),
  }
}
