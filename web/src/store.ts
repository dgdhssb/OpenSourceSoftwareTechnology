import { computed, ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

export type Resource = 'entries' | 'collections' | 'documents' | 'materials' | 'templates'
export type Item = { id: number; revision: number; updated_at: string; deleted_at: string | null }
export type Library = Item & { name: string; description: string }
export type Notes = { tags: string[]; note: string; favorite: boolean }
export type Entry = Item & {
  title: string
  collection_id: number
  current_version_id: number
  notes: Notes
}
export type Material = Item & {
  title: string
  filename: string
  author: string
  kind: 'pdf' | 'docx' | 'txt' | 'md'
  size: number
}
export type Origin = {
  material_id: number
  page: number
  excerpt: string
  start: number
  rects: number[][]
}
export type Publication = Partial<
  Record<
    | 'kind'
    | 'year'
    | 'journal'
    | 'volume'
    | 'issue'
    | 'pages'
    | 'publisher'
    | 'place'
    | 'doi'
    | 'accessed',
    string
  >
>
export type Source = {
  publication?: Publication
  text: string
  author: string
  source_title: string
  source_ref: string
  locator: string
}
export type Version = Source & {
  origin: Origin | null
  id: number
  entry_id: number
  version_no: number
  created_at: string
  citation: string
}
export type Layout = {
  refStyle?: string
  refPattern?: string
  font: string
  size: number
  heading: string
  headingSize: number
  line: number
  indent: number
  margin: number
  paper: string
  header: string
  footer: string
  pages: boolean
}
export type Preset = {
  name: string
  sections: string[]
  desc: string
  insert: number
  layout: Layout
  levels: number[]
  hints: string[]
  images: number[]
}
export type Stored = Item & { name: string; config: Omit<Preset, 'name'> }
export type Decor = {
  rich?: import('@tiptap/core').JSONContent
  align?: string
  line?: number
  indent?: number
  before?: number
  after?: number
  image?: number
  width?: number
  source?: string
  hint?: string
  refs?: number[]
  generated?: boolean
}
export type Block = {
  meta?: Decor
  kind: 'heading' | 'paragraph' | 'quote' | 'table' | 'image' | 'formula'
  content: string
  heading_level: number
  entry_version_id: number | null
}
export type Doc = Item & { title: string; blocks: Block[]; layout: Layout }
export type State = {
  collections: Library[]
  entries: Entry[]
  versions: Version[]
  documents: Doc[]
  templates: Stored[]
  materials: Material[]
}
export type Preview = {
  title: string
  rows: { kind: string; text: string; number: number | null; level: number }[]
  refs: string[]
}

export const state = shallowRef<State>({
  collections: [],
  entries: [],
  versions: [],
  documents: [],
  templates: [],
  materials: [],
})
export const materials = computed(() => state.value.materials.filter((m) => !m.deleted_at))
export const material = (id: number) => materials.value.find((m) => m.id === id)
export const tags = computed(() =>
  [...new Set(entries.value.flatMap((e) => e.notes.tags))].sort((a, b) => a.localeCompare(b, 'zh')),
)
export const groups = computed(() => state.value.collections.filter((x) => !x.deleted_at))
export const entries = computed(() => state.value.entries.filter((x) => !x.deleted_at))
export const docs = computed(() => state.value.documents.filter((x) => !x.deleted_at))
export const versions = computed(() => new Map(state.value.versions.map((v) => [v.id, v])))
export const version = (id: number) => versions.value.get(id)!
export const current = (e: Entry) => version(e.current_version_id)
export const entry = (id: number) => state.value.entries.find((e) => e.id === id)!
export const group = (id: number) => state.value.collections.find((g) => g.id === id)!
export const references = (b: Block) => (b.entry_version_id ? [b.entry_version_id] : b.meta?.refs || [])
// refs 是去重的版本索引，occurrences 保留实际标记顺序。
export function occurrences(b: Block) {
  const ids = b.meta?.rich?.content?.flatMap((p) =>
    (p.content || []).filter((n) => n.type === 'citation').map((n) => Number(n.attrs!.versionId)),
  )
  return ids?.length ? ids : references(b)
}
export const quotes = (d: Doc) => d.blocks.flatMap(occurrences)
export const sourceKey = (v: Version) =>
  v.origin
    ? 'm' + v.origin.material_id
    : JSON.stringify([v.source_title, v.author, v.source_ref, v.publication?.doi])
export type Location = { doc: Doc; index: number; section: string; v: Version; mark: number }
export const atLocation = (u: Location) =>
  'editor/' + u.doc.id + '/' + u.index + '/' + u.v.id + '/' + u.mark
export const usage = computed(() => {
  const result = new Map<number, Location[]>()
  for (const doc of docs.value) {
    let section = '正文'
    doc.blocks.forEach((b, index) => {
      if (b.kind === 'heading') section = b.content || '未命名章节'
      for (const [mark, id] of occurrences(b).entries()) {
        const v = version(id)
        if (!result.has(v.entry_id)) result.set(v.entry_id, [])
        result.get(v.entry_id)!.push({ doc, index, section, v, mark })
      }
    })
  }
  return result
})
export const uses = (id: number) => usage.value.get(id) || []
export const usedBy = (id: number) => new Set(uses(id).map((x) => x.doc.id)).size
export const colors = ['#4278fc', '#9172f9', '#1bbba0', '#ffa74b', '#ef7095', '#3cb8e6', '#6679a6']
export const color = (id: number) => colors[(id - 1) % colors.length]
export const matches = (word: string, ...args: string[]) =>
  args.join(' ').toLowerCase().includes(word.trim().toLowerCase())
export function searchEntry(e: Entry, word: string) {
  const v = current(e)
  return matches(
    word,
    e.title,
    v.text,
    v.author,
    v.source_title,
    v.source_ref,
    v.locator,
    ...Object.values(v.publication || {}),
    e.notes.note,
    ...e.notes.tags,
    group(e.collection_id).name,
  )
}
export const dateText = (value: string) => new Date(value).toLocaleString('zh-CN', { hour12: false })
export const time = (value: string) => {
  const dt = new Date(value),
    n = (Date.now() - dt.getTime()) / 60000
  if (n < 1) return '刚刚'
  if (n < 60) return Math.floor(n) + ' 分钟前'
  if (n < 1440) return Math.floor(n / 60) + ' 小时前'
  if (n < 10080) return Math.floor(n / 1440) + ' 天前'
  return dt.toLocaleDateString('zh-CN')
}

export const dirty = ref(false)
export const route = ref(location.hash.slice(1) || 'home')
export const parts = computed(() => route.value.split('/'))
export const page = computed(() => parts.value[0])
export function go(path: string) {
  location.hash = path
}
window.addEventListener('hashchange', () => {
  if (dirty.value && !confirm('离开后会丢失尚未保存的修改，确认离开？')) {
    history.replaceState(null, '', '#' + route.value)
    return
  }
  dirty.value = false
  route.value = location.hash.slice(1) || 'home'
  window.scrollTo(0, 0)
})
window.addEventListener('beforeunload', (e) => {
  if (dirty.value) {
    e.preventDefault()
    e.returnValue = true
  }
})

export async function request(path: string, method = 'GET', data?: unknown, file = false) {
  const upload = data instanceof Blob
  const res = await fetch('/api/' + path, {
    method,
    headers: data ? { 'Content-Type': upload ? 'application/octet-stream' : 'application/json' } : {},
    body: upload ? data : data ? JSON.stringify(data) : undefined,
  })
  if (!res.ok) {
    const info = await res.json().catch(() => null)
    throw Error(info?.detail || '请求失败，请检查服务连接')
  }
  return file ? res.blob() : res.json()
}
let refreshId = 0
export const refresh = async () => {
  const id = ++refreshId
  const snapshot = await request('state')
  if (id === refreshId) state.value = snapshot
}
export const busy = ref(false)
export function report(e: unknown) {
  ElMessage.error(e instanceof Error ? e.message : '无法完成操作')
}
export async function mutate(path: string, method: string, body?: unknown) {
  if (busy.value) return
  busy.value = true
  try {
    const result = await request(path, method, body)
    await refresh()
    return result
  } catch (e) {
    report(e)
  } finally {
    busy.value = false
  }
}
export async function trash(type: Resource, obj: Item, label: string) {
  const restore = !!obj.deleted_at
  if (!restore) {
    try {
      await ElMessageBox.confirm(
        '将“' + label + '”移入回收站？可在回收站恢复，已有引用保留。',
        '移入回收站',
        { confirmButtonText: '移入回收站', cancelButtonText: '取消', type: 'warning' },
      )
    } catch {
      return false
    }
  }
  const path = type + '/' + obj.id + (restore ? '/restore' : '') + '?revision=' + obj.revision
  if (await mutate(path, restore ? 'POST' : 'DELETE')) {
    ElMessage.success(restore ? '已恢复' : '已移入回收站')
    return true
  }
  return false
}
export const dialog = ref<'group' | 'entry' | 'document' | 'search' | 'help' | ''>('')
export const formId = ref(0),
  groupId = ref(0)
export const pendingClip = ref<Origin | null>(null)
export const batch = ref<number[]>([])
export function edit(kind: typeof dialog.value, id = 0, library = 0) {
  pendingClip.value = null
  batch.value = []
  formId.value = id
  groupId.value = library
  dialog.value = kind
}
export const detailId = ref(0)
export function inspect(id: number) {
  detailId.value = id
}
export function fromClip(clip: Origin, libraryId: number) {
  edit('entry', 0, libraryId)
  pendingClip.value = clip
}
export function fromSelection(ids: number[]) {
  edit('document')
  batch.value = [...ids]
}
export function viewSource(v: Version) {
  if (!v.origin) return
  const { material_id, page } = v.origin
  if (!material(material_id)) return ElMessage.warning('原文件在回收站，请先恢复')
  // 在新标签核对原文，保留正在编辑的文档及选区。
  window.open('#reader/' + material_id + '/' + page + '/' + v.id, '_blank', 'noopener')
}
export function editNotes(e: Entry, notes: Notes) {
  const { text, source_title, source_ref, locator, author } = current(e)
  return mutate('entries/' + e.id, 'PUT', {
    title: e.title,
    collection_id: e.collection_id,
    revision: e.revision,
    source: { text, source_title, source_ref, locator, author },
    notes,
  })
}
export const audit = computed(() =>
  docs.value.flatMap((doc) =>
    doc.blocks.flatMap((b, index) =>
      references(b).flatMap((id) => {
        const v = version(id),
          e = entry(v.entry_id)
        const reasons: string[] = []
        if (e.deleted_at) reasons.push('语料已删除')
        else if (v.id !== e.current_version_id) reasons.push('有新版')
        if (v.origin && !material(v.origin.material_id)) reasons.push('资料已删除')
        if (!v.author.trim()) reasons.push('缺作者')
        if (!v.source_ref.trim()) reasons.push('缺文件或链接')
        return reasons.length ? [{ doc, index, v, e, reasons }] : []
      }),
    ),
  ),
)
