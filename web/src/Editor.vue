<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  nextTick,
  onMounted,
  onUnmounted,
  ref,
  shallowRef,
  watch,
} from 'vue'
import {
  ElDialog,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElMessage,
  ElMessageBox,
} from 'element-plus'
import {
  ArrowLeft,
  ChartNoAxesCombined,
  ShieldCheck,
  ArrowUp,
  ArrowDown,
  Download,
  Eye,
  Save,
  Search,
  Plus,
  Heading,
  Pilcrow,
  Trash2,
  ChevronDown,
  TextQuote,
  History,
  Quote,
  Check,
  FileSearch,
  ImagePlus,
  Table2,
  Sigma,
  Undo2,
  Redo2,
  Settings2,
  ListTree,
  Sparkles,
  LayoutTemplate,
  PanelLeftClose,
  PanelRightClose,
  BookOpen,
} from 'lucide-vue-next'
import type { Editor, JSONContent } from '@tiptap/core'
import {
  type Doc,
  type Block,
  type Layout,
  go,
  dirty,
  request,
  report,
  edit,
  version,
  current,
  entry,
  entries,
  groups,
  parts,
  inspect,
  searchEntry,
  viewSource,
  tags,
  busy,
  mutate,
  detailId,
  dialog,
  references,
  route,
} from './store'
import { block, templates, defaults, paragraphStyle, normalize } from './writing'
import { cloud, prefs } from './cloud'
import RichText from './RichText.vue'
import SentenceRefs from './SentenceRefs.vue'
import type { Claim } from './evidence'
import { occurrences, sourceKey } from './store'
const FactCheck = defineAsyncComponent(() => import('./FactCheck.vue'))
const ChartBuilder = defineAsyncComponent(() => import('./ChartBuilder.vue'))
import { inlineIds, editorContent } from './citations'
import FormatBar from './FormatBar.vue'
import LayoutForm from './LayoutForm.vue'
const Equation = defineAsyncComponent(() => import('./Equation.vue'))
const props = defineProps<{ doc: Doc }>()
const title = ref(''),
  blocks = ref<Block[]>([]),
  revision = ref(0),
  layout = ref<Layout>({ ...defaults })
const index = ref(-1),
  q = ref(''),
  filter = ref(0),
  starOnly = ref(false),
  tag = ref(''),
  saving = ref(false),
  preview = ref(false)
const pane = ref<'sources' | 'paper' | 'info'>('paper'),
  tab = ref<'library' | 'outline'>('library'),
  right = ref<'ref' | 'ai'>('ref')
const hideLeft = ref(false),
  hideRight = ref(false),
  layoutDraft = ref<Layout>(),
  layoutKey = ref(''),
  historyOpen = ref(false),
  history = ref<{ title: string; count: number; revision: number; saved_at: string }[]>([])
const chosen = computed(() => blocks.value[index.value])
const refs = computed(() => (chosen.value ? references(chosen.value) : []))
const selectedRef = ref(0)
const original = computed(() =>
  version(refs.value.includes(selectedRef.value) ? selectedRef.value : refs.value[0]),
)
const target = computed(() => (original.value ? entry(original.value.entry_id) : undefined)),
  latest = computed(() => (target.value ? current(target.value) : undefined))
const citations = computed(() => Array.from(new Set(blocks.value.flatMap(references))))
const numbers = computed(() => new Map(citations.value.map((id, i) => [id, i + 1])))
const numberOf = (id: number) => numbers.value.get(id)
const reviewing = shallowRef<Block>()
const checking = ref(false),
  charting = ref(false)
const counts = computed(
  () =>
    new Set(citations.value.map((id) => sourceKey(version(id)))).size +
    ' 份资料 · ' +
    citations.value.length +
    ' 条语料 · ' +
    blocks.value.flatMap(occurrences).length +
    ' 处引用',
)
const bibliography = ref<Record<number, string>>({})
let formatSeq = 0
watch(
  () => JSON.stringify([citations.value, layout.value.refStyle, layout.value.refPattern]),
  async () => {
    const seq = ++formatSeq
    bibliography.value = {}
    if (!citations.value.length || !layout.value.refStyle || layout.value.refStyle === 'trace') return
    try {
      const response = await request('references', 'POST', {
        ids: citations.value,
        layout: layout.value,
      })
      if (seq === formatSeq) bibliography.value = response
    } catch (err) {
      if (seq === formatSeq) report(err)
    }
  },
  { immediate: true },
)
function refText(id: number) {
  return bibliography.value[id] || version(id).citation
}
function insertChart(items: Block[]) {
  const pos = index.value < 0 ? blocks.value.length : index.value + 1
  capture()
  blocks.value.splice(pos, 0, ...items)
  charting.value = false
  capture()
  openChapter(pos)
}
function findClaim(line: Claim, replacement?: string) {
  const b = blocks.value[line.block]
  const e = b && editors.get(keyFor(b))?.instance()
  if (
    !e ||
    line.to > e.state.doc.content.size ||
    e.state.doc.textBetween(line.from, line.to, '', '\n') !== line.text
  ) {
    ElMessage.warning('正文已变化，请重新核查')
    checking.value = false
    return
  }
  checking.value = false
  openChapter(line.block)
  if (replacement) {
    capture()
    e.view.dispatch(e.state.tr.insertText(replacement, line.from, line.to))
    capture()
  }
  nextTick(() => {
    e.commands.setTextSelection({
      from: line.from,
      to: replacement ? line.from + replacement.length : line.to,
    })
    e.commands.focus()
    e.commands.scrollIntoView()
  })
}
let lastLink: { id: number; from: HTMLElement } | undefined
function jump(id: number, from: HTMLElement, i?: number) {
  lastLink = { id, from }
  if (i !== undefined) {
    activate(i)
    selectedRef.value = id
    right.value = 'ref'
  }
  // 路由使用 URL 片段，原生锚点会使编辑器离开当前文档。
  const target = document.getElementById((preview.value ? 'preview-ref-' : 'paper-ref-') + id)
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'center' })
}
function returnToText(id: number) {
  const root = document.querySelector(preview.value ? '.live-preview' : '.sheet')
  if (lastLink?.id === id && root?.contains(lastLink.from)) {
    lastLink.from.focus({ preventScroll: true })
    lastLink.from.scrollIntoView({ block: 'center' })
  } else if (!preview.value) {
    explain(
      blocks.value.findIndex((b) => references(b).includes(id)),
      id,
    )
  } else {
    root
      ?.querySelector<HTMLElement>('[aria-label="跳转到参考文献 [' + numberOf(id) + ']"]')
      ?.scrollIntoView({ block: 'center' })
  }
}
const sources = computed(() =>
  entries.value.filter(
    (e) =>
      (!filter.value || e.collection_id === filter.value) &&
      (!starOnly.value || e.notes.favorite) &&
      (!tag.value || e.notes.tags.includes(tag.value)) &&
      searchEntry(e, q.value),
  ),
)
const headings = computed(() => blocks.value.flatMap((b, i) => (b.kind === 'heading' ? [{ b, i }] : [])))
const wordCount = computed(() =>
  blocks.value.reduce(
    (n, b) =>
      n + (b.entry_version_id ? version(b.entry_version_id).text : b.content).replace(/\s/g, '').length,
    0,
  ),
)
const active = shallowRef<Editor>()
const tick = ref(0)
const editors = new Map<number, { instance: () => Editor }>(),
  keys = new WeakMap<Block, number>()
let seq = 0
function keyFor(b: Block) {
  if (!keys.has(b)) keys.set(b, ++seq)
  return keys.get(b)!
}
function bind(b: Block, x: any) {
  const k = keyFor(b)
  if (x) editors.set(k, x)
  else editors.delete(k)
}
function activate(i: number, e?: Editor) {
  index.value = i
  const b = blocks.value[i]
  active.value = e || (b ? editors.get(keyFor(b))?.instance() : undefined)
  tick.value++
}
function changed(b: Block, r: JSONContent, t: string) {
  b.meta!.rich = r
  if (b.kind === 'paragraph') {
    const ids = inlineIds(r)
    if (ids.length || b.meta!.refs?.length) b.meta!.refs = ids
  }
  b.content = t
  tick.value++
}
function applySentences(rich: JSONContent) {
  const b = reviewing.value!
  capture()
  changed(b, rich, b.content)
  capture()
}
function locate(i: number, focus = false) {
  if (i < 0 || !blocks.value[i]) return
  index.value = i
  nextTick(() => {
    const node = document.getElementById('block-' + i)
    node?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    activate(i)
    if (focus) active.value?.commands.focus('end')
  })
}
function openChapter(i: number) {
  pane.value = 'paper'
  locate(i)
}
function explain(i: number, id = 0) {
  selectedRef.value = id
  locate(i)
  right.value = 'ref'
  hideRight.value = false
  pane.value = 'info'
}
function updateRef() {
  const b = chosen.value,
    v = original.value
  if (!b || !v || !latest.value) return
  if (b.entry_version_id) b.entry_version_id = latest.value.id
  else {
    const rich: JSONContent = JSON.parse(JSON.stringify(editorContent(b)))
    for (const p of rich.content!) {
      const seen = new Set<number>()
      p.content = (p.content || []).filter((node) => {
        if (node.type !== 'citation') {
          seen.clear()
          return true
        }
        if (node.attrs!.versionId === v.id) node.attrs!.versionId = latest.value!.id
        if (seen.has(node.attrs!.versionId)) return false
        seen.add(node.attrs!.versionId)
        return true
      })
    }
    changed(b, rich, b.content)
  }
  selectedRef.value = latest.value.id
}
function insert(b: Block) {
  const pos = index.value < 0 ? blocks.value.length : index.value + 1
  blocks.value.splice(pos, 0, b)
  pane.value = 'paper'
  locate(pos, !b.entry_version_id)
  if (b.entry_version_id) right.value = 'ref'
}
function add(kind: Block['kind'], id: number | null = null) {
  const b = block(kind)
  b.entry_version_id = id
  if (kind === 'table') {
    b.meta!.rich = {
      type: 'doc',
      content: [
        {
          type: 'table',
          content: Array.from({ length: 3 }, (_, i) => ({
            type: 'tableRow',
            content: Array.from({ length: 3 }, () => ({
              type: i ? 'tableCell' : 'tableHeader',
              attrs: { colspan: 1, rowspan: 1 },
              content: [{ type: 'paragraph' }],
            })),
          })),
        },
      ],
    }
  }
  insert(b)
}
function move(i: number, d: number) {
  if (!blocks.value[i + d]) return
  const [b] = blocks.value.splice(i, 1)
  blocks.value.splice(i + d, 0, b)
  locate(i + d)
}
function remove(i: number) {
  blocks.value.splice(i, 1)
  index.value = Math.min(i, blocks.value.length - 1)
  active.value = undefined
  locate(index.value)
}
const picker = ref<HTMLInputElement>()
let replace: Block | undefined
function pick(b?: Block) {
  replace = b
  picker.value?.click()
}
function chooseImage() {
  const f = picker.value!.files?.[0]
  picker.value!.value = ''
  if (f) upload(f, replace)
  replace = undefined
}
async function upload(f: File, existing?: Block) {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(f.type) || f.size > 10485760)
    return ElMessage.warning('请选择 10 MB 以内的 PNG、JPEG 或 WebP 图片')
  try {
    const r = await request('pictures', 'POST', f)
    if (disposed) return
    if (existing && blocks.value.includes(existing)) {
      existing.meta!.image = r.id
      if (existing.meta!.refs?.length) {
        existing.meta!.refs = []
        existing.meta!.source = ''
        ElMessage.info('已更换图片，原图表的数据来源已解除')
      }
    } else insert(block('image', '', { image: r.id, width: 80 }))
  } catch (e) {
    report(e)
  }
}
function figure(i: number) {
  return blocks.value.slice(0, i + 1).filter((b) => b.kind === 'image' && b.meta?.image).length
}
const encode = () => JSON.stringify({ title: title.value, blocks: blocks.value, layout: layout.value })
let stored = '',
  restoring = false,
  disposed = false,
  auto: ReturnType<typeof setTimeout> | undefined,
  group: ReturnType<typeof setTimeout> | undefined
const timeline = shallowRef<string[]>([]),
  cursor = ref(0)
function populate(data: any) {
  restoring = true
  title.value = data.title
  blocks.value = data.blocks.map((b: Block) => ({ ...b, meta: b.meta || {} }))
  layout.value = { ...defaults, ...data.layout }
  active.value = undefined
  restoring = false
  index.value = Math.min(index.value, blocks.value.length - 1)
  dirty.value = encode() !== stored
}
function load() {
  clearTimeout(group)
  revision.value = props.doc.revision
  populate(JSON.parse(JSON.stringify(props.doc)))
  stored = encode()
  timeline.value = [stored]
  cursor.value = 0
  dirty.value = false
}
load()
watch(
  () => props.doc.revision,
  () => {
    if (!dirty.value && !saving.value) load()
  },
)
function capture() {
  clearTimeout(group)
  const frame = encode()
  if (timeline.value[cursor.value] === frame) return
  timeline.value = [...timeline.value.slice(0, cursor.value + 1), frame].slice(-60)
  cursor.value = timeline.value.length - 1
}
function schedule() {
  clearTimeout(auto)
  if (!prefs.auto || !dirty.value || disposed) return
  auto = setTimeout(() => {
    if (busy.value || saving.value) schedule()
    else if (title.value.trim()) save(true)
  }, 2500)
}
function step(d: number) {
  capture()
  if (!timeline.value[cursor.value + d]) return
  cursor.value += d
  populate(JSON.parse(timeline.value[cursor.value]))
  locate(index.value)
  schedule()
}
watch(
  [title, blocks, layout],
  () => {
    if (restoring || disposed) return
    dirty.value = true
    clearTimeout(group)
    group = setTimeout(capture, 420)
    schedule()
  },
  { deep: true, flush: 'sync' },
)
async function save(silent = false) {
  if (!title.value.trim()) {
    ElMessage.warning('请填写文档名称')
    return false
  }
  if (busy.value || saving.value) return false
  if (!dirty.value) return true
  clearTimeout(auto)
  const frame = encode()
  saving.value = true
  try {
    const r = await mutate('documents/' + props.doc.id, 'PUT', {
      ...JSON.parse(frame),
      revision: revision.value,
    })
    if (!r || disposed) return false
    stored = frame
    revision.value = r.revision
    dirty.value = encode() !== frame
    if (dirty.value) {
      schedule()
      return false
    }
    if (!silent) ElMessage.success('文档已保存')
    return true
  } finally {
    saving.value = false
  }
}
async function show(fmt?: string) {
  if (!(await save(true))) return
  if (!fmt) {
    preview.value = true
    return
  }
  try {
    if (fmt === 'bib' || fmt === 'ris') {
      const { exportRecords } = await import('./biblio')
      const value = exportRecords(citations.value.map(version), fmt === 'bib' ? 'bibtex' : 'ris')
      const a = document.createElement('a')
      a.href = URL.createObjectURL(new Blob(['\uFEFF' + value], { type: 'text/plain;charset=utf-8' }))
      a.download = title.value.replace(/[\\/:*?"<>|\r\n]/g, '_') + '.' + fmt
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 10000)
      return
    }
    const data = await request(
      'documents/' + props.doc.id + '/export/' + fmt + '?revision=' + revision.value,
      'GET',
      undefined,
      true,
    )
    const a = document.createElement('a')
    a.download =
      Array.from(title.value.replace(/[\\/:*?"<>|\r\n]/g, '_'))
        .slice(0, 75)
        .join('') +
      '.' +
      fmt +
      (data.type === 'application/zip' ? '.zip' : '')
    a.href = URL.createObjectURL(data)
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 10000)
  } catch (e) {
    report(e)
  }
}
async function openHistory() {
  if (!(await save(true))) return
  try {
    history.value = await request('documents/' + props.doc.id + '/history')
    historyOpen.value = true
  } catch (e) {
    report(e)
  }
}
async function restore(n: number) {
  try {
    const data = await request('documents/' + props.doc.id + '/history/' + n)
    await ElMessageBox.confirm(
      '将第 ' + n + ' 版恢复为当前草稿？当前内容保留在历史中。',
      '恢复历史版本',
      { confirmButtonText: '恢复', cancelButtonText: '取消' },
    )
    capture()
    populate(data)
    locate(index.value)
    capture()
    historyOpen.value = false
    schedule()
  } catch (e) {
    if (e instanceof Error) report(e)
  }
}
async function makeTemplate() {
  try {
    const r = await ElMessageBox.prompt(
      '提取标题层级、排版和插图占位，不保存正文及原图。',
      '另存为模板',
      {
        inputValue: title.value + ' 模板',
        inputPattern: /\S/,
        confirmButtonText: '保存',
        cancelButtonText: '取消',
      },
    )
    const t = normalize({
      name: r.value,
      layout: layout.value,
      sections: headings.value.map((x) => x.b.content.slice(0, 200) || '未命名章节'),
      levels: headings.value.map((x) => x.b.heading_level),
      images: headings.value.map(
        ({ i }, j) =>
          blocks.value.slice(i + 1, headings.value[j + 1]?.i).filter((b) => b.kind === 'image').length,
      ),
    })
    if (await mutate('templates', 'POST', t)) ElMessage.success('已保存到我的模板')
  } catch (e) {
    if (e instanceof Error) report(e)
  }
}
function pageSettings() {
  layoutKey.value = ''
  layoutDraft.value = { ...layout.value }
}
function applyStyle() {
  const t = templates.value.find((t) => t.key === layoutKey.value)
  if (t) layoutDraft.value = { ...t.layout }
}
function doneStyle() {
  layout.value = { ...layoutDraft.value! }
  layoutDraft.value = undefined
}
const instruction = ref('润色文字，保持原意'),
  suggestion = ref<{
    before: string
    after: string
    block: Block
    frame: string
    review: boolean
    start: number
    end: number
  }>()
async function assist(review: boolean, whole = false) {
  const b = chosen.value
  if (!b && !whole) return ElMessage.warning('请先选择正文段落')
  const e = active.value,
    selection = e?.state.selection
  const range = !whole && !review && e && selection && !selection.empty ? selection : undefined
  let start = range?.from || 1
  let end = range?.to || (e ? e.state.doc.content.size - 1 : 0)
  if (!review && e && b.meta?.refs?.length) {
    const doc = e.state.doc
    while (end > start && doc.resolve(end).nodeBefore?.type.name === 'citation') end--
    while (start < end && doc.nodeAt(start)?.type.name === 'citation') start++
    let crosses = false
    doc.nodesBetween(start, end, (node) => {
      if (node.type.name === 'citation') crosses = true
    })
    if (crosses) return ElMessage.warning('为保留句间引用，请选中同一处引用前的文字单独改写')
  }
  const before = whole
    ? blocks.value
        .map((b) => (b.entry_version_id ? version(b.entry_version_id).text : b.content))
        .join('\n')
    : range
      ? e!.state.doc.textBetween(range.from, range.to, '\n')
      : b.entry_version_id
        ? version(b.entry_version_id).text
        : b.content
  if (!before.trim()) return ElMessage.warning('请选中有文字的段落')
  const frame = JSON.stringify(b)
  const r = await cloud(
    review ? 'review' : 'rewrite',
    review ? '请检查下列文字，后续材料为引用依据。' : instruction.value,
    [before, ...(review ? (whole ? citations.value : refs.value).map((v) => version(v).text) : [])],
  )
  if (r)
    suggestion.value = {
      before,
      after: r.text,
      block: b,
      frame,
      review,
      start,
      end,
    }
}
async function accept() {
  const s = suggestion.value
  if (!s || s.review || s.block !== chosen.value || s.frame !== JSON.stringify(chosen.value))
    return ElMessage.warning('原文或选区已切换，请重新生成')
  if (!(await save(true))) return
  if (s.frame !== JSON.stringify(chosen.value)) return
  capture()
  const e = active.value || editors.get(keyFor(s.block))?.instance()
  if (!e) return ElMessage.warning('请重新选择要修改的段落')
  const start = s.start || 1,
    end = s.end || e.state.doc.content.size - 1
  e.view.dispatch(e.state.tr.insertText(s.after, start, end))
  capture()
  suggestion.value = undefined
}
function shortcut(e: KeyboardEvent) {
  if (
    dialog.value ||
    detailId.value ||
    document.querySelector('.el-overlay:not([style*="display: none"])')
  )
    return
  if (!(e.metaKey || e.ctrlKey)) return
  const k = e.key.toLowerCase()
  if (k === 's') {
    e.preventDefault()
    save()
  }
  if (
    (k === 'z' || k === 'y') &&
    !(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)
  ) {
    e.preventDefault()
    step(k === 'y' || e.shiftKey ? 1 : -1)
  }
}
onMounted(() => {
  window.addEventListener('keydown', shortcut)
  const deep = Number(parts.value[2])
  selectedRef.value = Number(parts.value[3]) || 0
  const old = blocks.value.findIndex((b) =>
    references(b).some((id) => entry(version(id).entry_id).current_version_id !== id),
  )
  const first = blocks.value.findIndex((b) => references(b).length)
  const mark = Number(parts.value[4])
  if (
    blocks.value[deep] &&
    Number.isInteger(mark) &&
    occurrences(blocks.value[deep])[mark] === selectedRef.value
  ) {
    activate(deep)
    nextTick(() => {
      const el = document
        .getElementById('block-' + deep)
        ?.querySelectorAll<HTMLElement>('.citation-link')[mark]
      if (!el) return locate(deep)
      el.focus({ preventScroll: true })
      el.scrollIntoView({ block: 'center' })
    })
  } else locate(blocks.value[deep] ? deep : old >= 0 ? old : first >= 0 ? first : 0)
})
onUnmounted(() => {
  disposed = true
  clearTimeout(auto)
  clearTimeout(group)
  window.removeEventListener('keydown', shortcut)
})
</script>
<template>
  <div class="editor" :class="{ 'hide-left': hideLeft, 'hide-right': hideRight }">
    <div class="edit-bar">
      <button class="icon" title="返回我的文档" @click="go('docs')"><ArrowLeft /></button>
      <input aria-label="文档名称" maxlength="200" v-model="title" placeholder="请输入文档名称" />
      <small>{{ saving ? '正在保存' : dirty ? '尚未保存' : '已保存' }}</small>
      <div class="spacer"></div>
      <div class="editor-options">
        <small :title="counts">{{ wordCount }} 字 · {{ citations.length }} 条来源</small>
        <button class="icon desktop" title="切换语料库" @click="hideLeft = !hideLeft">
          <PanelLeftClose />
        </button>
        <button class="icon desktop" title="切换辅助栏" @click="hideRight = !hideRight">
          <PanelRightClose />
        </button>
        <button class="icon" title="页面与默认样式" @click="pageSettings"><Settings2 /></button>
        <button class="icon" title="另存为模板" @click="makeTemplate"><LayoutTemplate /></button>
        <button class="icon" title="文档历史" @click="openHistory"><History /></button>
      </div>
      <button class="btn" @click="save()" :disabled="saving"><Save />保存</button>
      <button class="btn" @click="show()"><Eye />预览</button>
      <ElDropdown trigger="click" @command="show">
        <button class="btn primary"><Download />导出<ChevronDown /></button>
        <template #dropdown
          ><ElDropdownMenu>
            <ElDropdownItem command="docx"><strong>WPS / Word 文档 (.docx)</strong></ElDropdownItem>
            <ElDropdownItem command="md" divided>Markdown 源文件 (.md)</ElDropdownItem>
            <ElDropdownItem command="tex">LaTeX 源文件 (.tex)</ElDropdownItem>
            <ElDropdownItem command="bib" divided :disabled="!citations.length"
              >BibTeX 题录 (.bib)</ElDropdownItem
            >
            <ElDropdownItem command="ris" :disabled="!citations.length">RIS 题录 (.ris)</ElDropdownItem>
            <li
              style="
                padding: 8px 16px;
                font-size: 12px;
                line-height: 1.6;
                color: var(--muted);
                list-style: none;
              "
              role="presentation"
            >
              在 WPS 或 Word 中按住 Ctrl 点击编号可跳转。<br />源文件简化字体与颜色，含图时打包为 ZIP。
            </li>
          </ElDropdownMenu></template
        >
      </ElDropdown>
    </div>
    <div class="tabs">
      <button :class="{ chosen: pane === 'sources' }" @click="pane = 'sources'">语料库</button>
      <button :class="{ chosen: pane === 'paper' }" @click="pane = 'paper'">文档正文</button>
      <button :class="{ chosen: pane === 'info' }" @click="pane = 'info'">引用与 AI</button>
    </div>
    <div class="columns" :class="'tab-' + pane">
      <section class="source-pane">
        <div class="segments source-switch">
          <button :class="{ chosen: tab === 'library' }" @click="tab = 'library'">
            <BookOpen />语料库</button
          ><button :class="{ chosen: tab === 'outline' }" @click="tab = 'outline'">
            <ListTree />大纲
          </button>
        </div>
        <template v-if="tab === 'outline'"
          ><div v-if="!headings.length" class="empty">添加小节标题后自动生成大纲</div>
          <button
            class="outline-link"
            :class="{ on: index === i }"
            v-for="{ b, i } in headings"
            :key="i"
            @click="openChapter(i)"
            :style="{ paddingLeft: 12 * b.heading_level + 'px' }"
          >
            {{ b.content || '未命名章节' }}
          </button></template
        >
        <template v-else>
          <div class="between">
            <small>选择原文插入到当前块之后</small>
            <button class="icon" title="录入语料" @click="edit('entry', 0, filter)"><Plus /></button>
          </div>
          <select v-model="filter" aria-label="筛选语料库">
            <option :value="0">全部语料库</option>
            <option v-for="g in groups" :value="g.id" :key="g.id">{{ g.name }}</option>
          </select>
          <label class="search"
            ><Search /><input type="search" v-model="q" placeholder="搜索语料、标签或笔记"
          /></label>
          <div class="source-filter">
            <select v-model="tag" aria-label="筛选标签">
              <option value="">全部标签</option>
              <option v-for="t in tags" :key="t">{{ t }}</option></select
            ><label class="check"><input type="checkbox" v-model="starOnly" />收藏</label>
          </div>
          <div v-for="e in sources" class="source" :key="e.id">
            <button class="name" @click="inspect(e.id)">
              <TextQuote /><span class="truncate">{{ e.title }}</span>
            </button>
            <p>{{ current(e).text }}</p>
            <div class="between">
              <small>v{{ current(e).version_no }}</small
              ><button class="link" @click="add('quote', e.current_version_id)"><Plus />插入引用</button>
            </div>
          </div>
          <div v-if="!sources.length" class="empty">没有可用语料</div></template
        >
      </section>
      <section class="paper">
        <div class="editor-tools">
          <div class="paper-tools">
            <button class="icon" title="撤销" @click="step(-1)"><Undo2 /></button>
            <button class="icon" title="重做" @click="step(1)"><Redo2 /></button>
            <span class="vertical"></span>
            <button @click="add('heading')"><Heading />标题</button>
            <button @click="add('paragraph')"><Pilcrow />段落</button>
            <button @click="pick()"><ImagePlus />图片</button>
            <input
              ref="picker"
              type="file"
              hidden
              accept="image/png,image/jpeg,image/webp"
              @change="chooseImage"
            />
            <button @click="add('table')"><Table2 />表格</button>
            <button @click="add('formula')"><Sigma />公式</button>
            <button @click="charting = true"><ChartNoAxesCombined />图表</button>
            <button @click="checking = true"><ShieldCheck />事实核查</button>
            <div class="spacer"></div>
            <div class="block-actions" v-if="chosen">
              <select
                v-if="chosen.kind === 'heading'"
                v-model="chosen.heading_level"
                aria-label="标题层级"
              >
                <option v-for="n in 3" :value="n" :key="n">H{{ n }}</option>
              </select>
              <button class="icon" title="上移" :disabled="index === 0" @click="move(index, -1)">
                <ArrowUp />
              </button>
              <button
                class="icon"
                title="下移"
                :disabled="index === blocks.length - 1"
                @click="move(index, 1)"
              >
                <ArrowDown />
              </button>
              <button class="icon" title="移除" @click="remove(index)"><Trash2 /></button>
            </div>
          </div>
          <FormatBar
            v-if="chosen && ['heading', 'paragraph', 'table'].includes(chosen.kind)"
            :editor="active"
            :chosen="chosen"
            :layout="layout"
            :tick="tick"
          />
          <div v-else class="editor-tip">
            <span>{{
              chosen?.kind === 'quote'
                ? '引文受保护。点击正文或标题可设置字体、字号和颜色。'
                : chosen?.kind === 'image'
                  ? '选择图片可调整宽度、图注和来源。'
                  : chosen?.kind === 'formula'
                    ? '支持 LaTeX 公式预览，Word 保留公式源码。'
                    : '添加段落开始写作。'
            }}</span
            ><small>{{ wordCount }} 字</small>
          </div>
        </div>
        <div class="sheet">
          <div class="page-caption" v-if="layout.header">{{ layout.header }}</div>
          <h1>{{ title || '未命名文档' }}</h1>
          <div class="empty" v-if="!blocks.length">
            添加标题、段落，或从语料库插入引用。<button class="link" @click="add('paragraph')">
              <Plus />开始写作
            </button>
          </div>
          <div
            v-for="(b, i) in blocks"
            :key="keyFor(b)"
            :id="'block-' + i"
            class="block"
            :class="[{ focused: index === i }, b.kind, 'level' + b.heading_level]"
            @click="activate(i)"
            @focusin="activate(i)"
          >
            <div class="quote-content" v-if="b.entry_version_id" @click="explain(i, b.entry_version_id)">
              {{ version(b.entry_version_id).text
              }}<button
                class="citation-link"
                :aria-label="'跳转到参考文献 [' + numberOf(b.entry_version_id) + ']'"
                title="跳转到参考文献"
                @click.stop="jump(b.entry_version_id, $event.currentTarget as HTMLElement, i)"
              >
                [{{ numberOf(b.entry_version_id) }}]
              </button>
              <span
                class="upgrade"
                v-if="
                  entry(version(b.entry_version_id).entry_id).current_version_id !== b.entry_version_id
                "
                >有新版</span
              >
            </div>
            <template v-else-if="b.kind === 'image' && b.meta">
              <div class="figure">
                <img
                  v-if="b.meta.image"
                  :src="'/api/pictures/' + b.meta.image"
                  :alt="b.content"
                  :style="{ width: (b.meta.width || 80) + '%' }"
                />
                <button v-else class="placeholder-img" @click="pick(b)">
                  <ImagePlus />点击添加图片
                </button>
                <p v-if="b.meta.image">
                  图 {{ figure(i) }}　{{ b.content }}
                  <small v-if="b.meta.source">来源：{{ b.meta.source }}</small>
                  <button
                    v-for="id in references(b)"
                    :key="id"
                    class="citation-link"
                    :aria-label="'跳转到参考文献 [' + numberOf(id) + ']'"
                    @click.stop="jump(id, $event.currentTarget as HTMLElement, i)"
                  >
                    [{{ numberOf(id) }}]
                  </button>
                </p>
              </div>
              <div v-if="index === i" class="studio-form image-options">
                <div class="actions">
                  <button class="link" @click="pick(b)">更换图片</button
                  ><input
                    type="range"
                    aria-label="图片宽度"
                    min="10"
                    max="100"
                    step="5"
                    :value="b.meta.width || 80"
                    @input="b.meta.width = Number(($event.target as HTMLInputElement).value)"
                  /><small>{{ b.meta.width || 80 }}%</small>
                </div>
                <div class="pair">
                  <input v-model="b.content" placeholder="输入图注" maxlength="400" /><input
                    v-model="b.meta.source"
                    placeholder="图片来源"
                    maxlength="500"
                  />
                </div>
              </div>
            </template>
            <div class="studio-form" v-else-if="b.kind === 'formula'">
              <input
                v-model="b.content"
                aria-label="公式源码"
                maxlength="2000"
                placeholder="输入 LaTeX，例如 E=mc^2"
              /><Equation :value="b.content" />
            </div>
            <template v-else>
              <RichText
                :ref="(x) => bind(b, x)"
                :block="b"
                :numbers="numbers"
                :style="paragraphStyle(b, layout)"
                @cite="(id, from) => jump(id, from, i)"
                @change="(json, text) => changed(b, json, text)"
                @activate="(e) => activate(i, e)"
                @upload="upload"
              />
              <div v-if="b.meta?.refs?.length" class="embedded-refs">
                <small
                  >{{ b.meta.generated ? 'AI 辅助归纳' : '归纳段落' }} ·
                  {{ b.meta.refs.length }} 条依据</small
                >
                <button class="link" @click="reviewing = b">逐句标注引用</button>
                <button class="link" @click="explain(i)">查看原文</button>
              </div>
            </template>
          </div>
          <div v-if="citations.length" class="bibliography">
            <div class="between wrap">
              <h3>参考文献</h3>
              <select aria-label="文末著录格式" v-model="layout.refStyle">
                <option value="trace">溯文完整溯源</option>
                <option value="gb">GB/T 7714</option>
                <option value="apa">APA 著录（保留编号）</option>
                <option value="ieee">IEEE</option>
                <option value="custom">自定义</option>
              </select>
            </div>
            <small>{{ counts }}</small>
            <input
              v-if="layout.refStyle === 'custom'"
              v-model="layout.refPattern"
              maxlength="400"
              aria-label="自定义著录模板"
            />
            <small v-if="layout.refStyle !== 'trace'" class="muted-note"
              >按语料版本保留编号和位置。请在语料详情中补齐作者、出版年等字段，核对后使用。</small
            >
            <button
              v-for="(id, i) in citations"
              :key="id"
              :id="'paper-ref-' + id"
              title="返回正文引用处"
              @click="returnToText(id)"
            >
              [{{ i + 1 }}] {{ refText(id) }}
            </button>
          </div>
          <div class="page-caption">{{ layout.footer }}</div>
        </div>
      </section>
      <section class="ref-pane">
        <div class="segments source-switch">
          <button :class="{ chosen: right === 'ref' }" @click="right = 'ref'"><Quote />引用详情</button>
          <button v-if="prefs.enabled" :class="{ chosen: right === 'ai' }" @click="right = 'ai'">
            <Sparkles />AI 辅助
          </button>
        </div>
        <div v-if="right === 'ai'" class="studio-form rewrite">
          <p>选中正文中的文字或一段内容，再选择操作。引用块只允许核查。</p>
          <div class="actions wrap">
            <button
              v-for="v in ['润色', '扩写', '缩写', '翻译为英文', '校对错别字']"
              :key="v"
              class="tag"
              @click="instruction = v"
            >
              {{ v }}
            </button>
          </div>
          <textarea v-model="instruction" rows="3" maxlength="500" aria-label="改写要求"></textarea>
          <button
            class="btn ai-btn"
            :disabled="!chosen || !['paragraph', 'heading'].includes(chosen.kind) || !instruction.trim()"
            @click="assist(false)"
          >
            <Sparkles />生成修改建议
          </button>
          <button class="btn" @click="assist(true)">核查此段与引用</button>
          <button class="link" @click="assist(true, true)">检查全文逻辑与依据</button>
          <template v-if="suggestion"
            ><details>
              <summary>对比原文</summary>
              <p class="preserve">{{ suggestion.before }}</p>
            </details>
            <div class="template-hint preserve">{{ suggestion.after }}</div>
            <button class="btn primary" v-if="!suggestion.review" @click="accept">采纳修改</button
            ><button class="link" @click="suggestion = undefined">舍弃</button></template
          >
        </div>
        <template v-else>
          <div class="embedded-refs" v-if="refs.length > 1">
            <button class="tag" v-for="id in refs" :key="id" @click="selectedRef = id">
              [{{ numberOf(id) }}]
            </button>
          </div>
          <small v-if="chosen?.meta?.generated">此段为归纳文字，请对照下方原文核实。</small>
          <template v-if="original && target && latest">
            <h3><Quote />[{{ numberOf(original.id) }}] {{ target.title }}</h3>
            <span class="tag">当前引用 · v{{ original.version_no }}</span>
            <blockquote>{{ original.text }}</blockquote>
            <button class="link" v-if="original.origin" @click="viewSource(original)">
              <FileSearch />回到原文
            </button>
            <div v-if="target.notes.note" class="note-text">
              <strong>我的笔记 · 不导出</strong>{{ target.notes.note }}
            </div>
            <dl>
              <dt>来源</dt>
              <dd>{{ original.source_title }}</dd>
              <dt>位置</dt>
              <dd>{{ original.locator }}</dd>
              <dt>作者</dt>
              <dd>{{ original.author || '未记录' }}</dd>
              <dt>文件</dt>
              <dd>{{ original.source_ref || '未记录' }}</dd>
            </dl>
            <div class="hint" v-if="target.deleted_at">这条语料已删除，原始版本仍可查阅。</div>
            <div v-else-if="chosen?.kind === 'image' && latest.id !== original.id" class="hint">
              来源有新版，请核对后重新生成图表。
            </div>
            <div class="compare" v-else-if="latest.id !== original.id">
              <h3><History />发现新版 v{{ latest.version_no }}</h3>
              <blockquote>{{ latest.text }}</blockquote>
              <p>{{ latest.citation }}</p>
              <button class="btn primary" @click="updateRef">
                {{ chosen?.entry_version_id ? '仅更新此处引用' : '更新本段中的该来源' }}
              </button>
            </div>
            <div v-else class="ok"><Check />已引用最新版本</div>
            <button class="link" @click="inspect(target.id)"><FileSearch />查看版本与全部引用</button>
          </template>
          <div v-else class="empty">选中正文中的引用，查看原文和来源。</div>
        </template>
      </section>
    </div>
  </div>
  <SentenceRefs
    v-if="reviewing"
    :block="reviewing"
    :numbers="numbers"
    @apply="applySentences"
    @close="reviewing = undefined"
  />
  <FactCheck
    v-if="checking"
    :blocks="blocks"
    :numbers="numbers"
    @close="checking = false"
    @locate="findClaim"
    @replace="findClaim"
  />
  <ChartBuilder v-if="charting" :ids="citations" @close="charting = false" @insert="insertChart" />
  <ElDialog v-model="preview" title="文档预览" width="min(810px,94vw)" top="5vh" destroy-on-close>
    <article v-if="preview" class="preview live-preview" :style="{ padding: layout.margin + 'px' }">
      <small>{{ layout.header }}</small>
      <h1>{{ title }}</h1>
      <template v-for="(b, i) in blocks" :key="i">
        <blockquote v-if="b.entry_version_id">
          {{ version(b.entry_version_id).text
          }}<button
            class="citation-link"
            :aria-label="'跳转到参考文献 [' + numberOf(b.entry_version_id) + ']'"
            title="跳转到参考文献"
            @click="jump(b.entry_version_id, $event.currentTarget as HTMLElement)"
          >
            [{{ numberOf(b.entry_version_id) }}]
          </button>
        </blockquote>
        <template v-else-if="b.kind === 'image'">
          <div v-if="b.meta?.image" class="figure">
            <img :src="'/api/pictures/' + b.meta.image" :style="{ width: (b.meta.width || 80) + '%' }" />
            <p>
              图 {{ figure(i) }}　{{ b.content }} {{ b.meta.source ? '来源：' + b.meta.source : '' }}
              <button
                v-for="id in references(b)"
                :key="id"
                class="citation-link"
                :aria-label="'跳转到参考文献 [' + numberOf(id) + ']'"
                @click="jump(id, $event.currentTarget as HTMLElement)"
              >
                [{{ numberOf(id) }}]
              </button>
            </p>
          </div>
        </template>
        <Equation v-else-if="b.kind === 'formula'" :value="b.content" />
        <div v-else class="preview-content">
          <RichText
            :block="b"
            :numbers="numbers"
            locked
            :style="paragraphStyle(b, layout)"
            @cite="jump"
          />
        </div>
      </template>
      <div class="bibliography" v-if="citations.length">
        <h2>参考文献</h2>
        <button
          v-for="(id, i) in citations"
          :key="id"
          :id="'preview-ref-' + id"
          title="返回正文引用处"
          @click="returnToText(id)"
        >
          [{{ i + 1 }}] {{ refText(id) }}
        </button>
      </div>
      <small>{{ layout.footer }} {{ layout.pages ? '（页码在 DOCX 中生成）' : '' }}</small>
    </article>
  </ElDialog>
  <ElDialog v-model="historyOpen" title="文档历史" width="min(510px,95vw)" align-center
    ><div class="history-list">
      <small>可恢复最近 30 次保存之前的内容。恢复后仍可撤销。</small>
      <div v-if="!history.length" class="empty">尚无历史记录</div>
      <div class="between" v-for="h in history" :key="h.revision">
        <div class="truncate">
          v{{ h.revision }}　{{ h.title
          }}<small>{{ new Date(h.saved_at).toLocaleString() }} 归档 · {{ h.count }} 块</small>
        </div>
        <button class="link" @click="restore(h.revision)">恢复</button>
      </div>
    </div></ElDialog
  >
  <ElDialog
    :model-value="!!layoutDraft"
    @close="layoutDraft = undefined"
    title="页面与默认样式"
    width="min(540px,95vw)"
    align-center
  >
    <form v-if="layoutDraft" class="studio-form" @submit.prevent="doneStyle">
      <label
        >套用其他模板的排版<select v-model="layoutKey" @change="applyStyle">
          <option value="">当前文档</option>
          <option v-for="t in templates" :key="t.key" :value="t.key">{{ t.name }}</option>
        </select></label
      >
      <LayoutForm :layout="layoutDraft" />
      <small
        >只改变默认排版。已有的局部文字样式、章节和引用保持不变。纸张、边距和页码在 DOCX 中生效。</small
      >
      <button class="btn primary">应用到文档</button>
    </form></ElDialog
  >
</template>
