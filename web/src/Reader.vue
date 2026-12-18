<script setup lang="ts">
import { prefs, cloud } from './cloud'
import { Sparkles } from 'lucide-vue-next'
import { computed, ref, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Minus,
  Plus,
  Highlighter,
  BookOpen,
  FilePlus2,
  ArrowUpRight,
} from 'lucide-vue-next'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import {
  parts,
  material,
  version,
  entries,
  groups,
  current,
  go,
  edit,
  request,
  fromClip,
  fromSelection,
  inspect,
  type Origin,
} from './store'

const id = +parts.value[1],
  m = computed(() => material(id))
const pdf = m.value?.kind === 'pdf',
  unit = pdf ? '页' : '节'
const previous = version(+parts.value[3])?.origin
const pos = ref(+parts.value[2] || 1),
  total = ref(1),
  zoom = ref(100)
const origin = computed(() =>
  previous?.material_id === id && previous.page === pos.value ? previous : null,
)
const sections = ref<string[]>([]),
  text = computed(() => sections.value[pos.value - 1] || '')
const pane = ref<HTMLElement>(),
  layer = ref<HTMLElement>(),
  canvas = ref<HTMLCanvasElement>()
const loading = ref(true),
  error = ref(''),
  scan = ref(false),
  clip = ref<Origin>(),
  manual = ref('')
const library = ref(groups.value[0]?.id)
const linked = computed(() =>
  entries.value
    .filter((e) => current(e).origin?.material_id === id)
    .sort((a, b) => current(a).origin!.page - current(b).origin!.page),
)
watch(groups, (gs) => {
  if (!gs.some((g) => g.id === library.value)) library.value = gs[0]?.id
})
let task: import('pdfjs-dist').PDFDocumentLoadingTask | undefined
let doc: import('pdfjs-dist').PDFDocumentProxy | undefined
const insights = ref<{ text: string; tags: string[]; excerpts: string[] }>()
let readStart = 0,
  pdfRects: number[][] = []
async function summarize() {
  const section =
    clip.value?.excerpt || (pdf ? manual.value.trim() || layer.value?.innerText : text.value)
  if (!section?.trim()) return
  const saved = pos.value
  readStart = clip.value?.start || 0
  pdfRects = clip.value?.rects || []
  const r = await cloud('read', '概括阅读内容，并提取原句。', [section])
  if (r && saved === pos.value) insights.value = r
}
function useSuggestion(s: string) {
  const start = pdf ? 0 : text.value.indexOf(s, readStart)
  if (start < 0) return
  clip.value = {
    material_id: id,
    page: pos.value,
    excerpt: s,
    start,
    rects: pdf && clip.value?.excerpt === s ? pdfRects : [],
  }
}
let closed = false
// 仅在摘录确实保存后清空草稿，取消表单时保留选区供修改。
watch(
  () => linked.value.length,
  (n, old) => {
    if (n > old) {
      clip.value = undefined
      manual.value = ''
    }
  },
)
async function renderPdf() {
  const lib = await import('pdfjs-dist')
  if (closed) return
  if (!doc) {
    lib.GlobalWorkerOptions.workerSrc = workerUrl
    const root = import.meta.env.DEV ? '/node_modules/pdfjs-dist/' : '/pdfjs/'
    task = lib.getDocument({
      url: '/api/materials/' + id + '/file',
      isEvalSupported: false,
      cMapUrl: root + 'cmaps/',
      cMapPacked: true,
      standardFontDataUrl: root + 'standard_fonts/',
    })
    doc = await task.promise
    total.value = doc.numPages
    pos.value = Math.min(total.value, Math.max(1, Math.floor(pos.value)))
  }
  const page = await doc.getPage(pos.value)
  if (closed) return
  const basis = page.getViewport({ scale: 1 })
  const scale =
    (Math.min(1050, Math.max(240, pane.value!.clientWidth - 46)) * zoom.value) / 100 / basis.width
  const viewport = page.getViewport({ scale })
  const { width, height } = viewport
  const ratio = Math.min(
    window.devicePixelRatio || 1.5,
    Math.sqrt(12000000 / (width * height)),
    10000 / height,
    10000 / width,
  )
  const sheet = canvas.value!,
    el = layer.value!
  sheet.width = Math.round(width * ratio)
  sheet.height = Math.round(height * ratio)
  Object.assign(sheet.parentElement!.style, { width: width + 'px', height: height + 'px' })
  el.replaceChildren()
  el.style.setProperty('--scale-factor', String(scale))
  await page.render({
    canvasContext: sheet.getContext('2d')!,
    viewport,
    transform: [ratio, 0, 0, ratio, 0, 0],
  }).promise
  if (closed) return
  const content = await page.getTextContent()
  scan.value = !content.items.some((item) => 'str' in item && item.str.trim())
  const textLayer = new lib.TextLayer({ textContentSource: content, container: el, viewport })
  await textLayer.render()
  // 让文字层与实际画布使用同一尺寸，不受浏览器的小数像素取整影响。
  el.style.width = '100%'
  el.style.height = '100%'
}
async function display() {
  if (!m.value) return
  loading.value = true
  error.value = ''
  insights.value = undefined
  manual.value = ''
  clip.value = undefined
  try {
    if (pdf) await renderPdf()
    else if (!sections.value.length) {
      sections.value = await request('materials/' + id + '/sections')
      total.value = sections.value.length
      pos.value = Math.min(total.value, Math.max(1, Math.floor(pos.value)))
    }
  } catch (e) {
    if (!closed)
      error.value = pdf
        ? '无法呈现 PDF，请确认文件完整、未加密，并使用新版浏览器。'
        : '正文加载失败，请刷新重试。'
  } finally {
    loading.value = false
    await nextTick()
    pane.value?.scrollTo(0, 0)
    pane.value?.querySelector('mark')?.scrollIntoView({ block: 'center', inline: 'center' })
  }
}
function turn(p: number) {
  if (loading.value) return
  pos.value = Math.min(total.value, Math.max(1, Math.floor(p) || 1))
  display()
}
function jump(e: Event) {
  const input = e.target as HTMLInputElement
  turn(+input.value)
  input.value = String(pos.value)
}
function resize(delta: number) {
  zoom.value += delta
  if (pdf) display()
}
// PDF 的文字由多个绝对定位的 span 组成。在段首边缘按下时，把选区
// 起点放在最近的字上，避免浏览器把空白误解为整页的末尾。
function alignStart(event: MouseEvent) {
  const el = layer.value
  if (!el || event.button !== 0 || event.target !== el) return
  event.preventDefault()
  const { clientX: x, clientY: y } = event
  const selection = window.getSelection()
  if (!selection) return
  let distance = 25
  let first: Node | null = null
  let offset = 0
  for (const span of el.querySelectorAll('span[role="presentation"]')) {
    const box = span.getBoundingClientRect()
    if (!span.firstChild || y < box.top - 2 || y > box.bottom + 2) continue
    const gap = Math.min(Math.abs(x - box.left), Math.abs(x - box.right))
    if (gap < distance) {
      distance = gap
      first = span.firstChild
      offset = x < box.left + box.width / 2 ? 0 : first.textContent?.length || 0
    }
  }
  if (!first) return
  selection.collapse(first, offset)
  const follow = (move: MouseEvent) => {
    const range = document.caretRangeFromPoint?.(move.clientX, move.clientY)
    if (range && range.startContainer.nodeType === Node.TEXT_NODE && el.contains(range.startContainer))
      selection.extend(range.startContainer, range.startOffset)
  }
  const stop = () => {
    window.removeEventListener('mousemove', follow)
    window.removeEventListener('mouseup', stop)
    window.removeEventListener('blur', stop)
  }
  window.addEventListener('mousemove', follow)
  window.addEventListener('mouseup', stop)
  window.addEventListener('blur', stop)
}
function select() {
  const selection = window.getSelection(),
    el = layer.value
  if (!selection?.rangeCount || selection.isCollapsed || !el || loading.value) return
  const range = selection.getRangeAt(0)
  if (!el.contains(range.commonAncestorContainer)) return
  const excerpt = pdf ? selection.toString().trim() : range.toString()
  if (!excerpt.trim()) return
  const draft: Origin = { material_id: id, page: pos.value, excerpt, rects: [], start: 0 }
  if (pdf) {
    const box = el.getBoundingClientRect()
    for (const rect of Array.from(range.getClientRects())) {
      const x = Math.max(0, (rect.left - box.left) / box.width),
        y = Math.max(0, (rect.top - box.top) / box.height)
      const w = Math.min(1 - x, rect.width / box.width),
        h = Math.min(1 - y, rect.height / box.height)
      if (w > 0 && h > 0) draft.rects.push([x, y, w, h])
    }
  } else {
    const before = document.createRange()
    before.selectNodeContents(el)
    before.setEnd(range.startContainer, range.startOffset)
    draft.start = before.toString().length
  }
  manual.value = ''
  if (draft.rects.length > 500) draft.rects = []
  clip.value = draft
}
function selectSection() {
  clip.value = { material_id: id, page: pos.value, excerpt: text.value, start: 0, rects: [] }
}
function save() {
  if (!library.value) return edit('group')
  const draft = clip.value || {
    material_id: id,
    page: pos.value,
    excerpt: manual.value.trim(),
    start: 0,
    rects: [],
  }
  fromClip(draft, library.value)
}
function showQuote(v: number) {
  const page = version(v).origin!.page
  if (v === +parts.value[3]) turn(page)
  else go('reader/' + id + '/' + page + '/' + v)
}
onMounted(() => {
  display()
  document.addEventListener('selectionchange', select)
})
onBeforeUnmount(() => {
  closed = true
  document.removeEventListener('selectionchange', select)
  task?.destroy().catch(() => {})
})
</script>
<template>
  <div v-if="!m" class="empty">
    资料已移除，请在回收站恢复<button class="btn" @click="go('materials')">返回资料阅读</button>
  </div>
  <main v-else class="reader">
    <header class="reader-bar">
      <button class="icon" title="返回资料列表" @click="go('materials')"><ArrowLeft /></button>
      <strong class="truncate" :title="m.title">{{ m.title }}</strong>
      <span class="spacer"></span>
      <div class="reader-step">
        <button class="icon" :disabled="loading || pos <= 1" @click="turn(pos - 1)" title="上一页或节">
          <ChevronLeft />
        </button>
        <input
          aria-label="跳转到页或节"
          type="number"
          min="1"
          :max="total"
          :value="pos"
          @change="jump"
          :disabled="loading"
        />
        / {{ total }} {{ unit }}
        <button
          class="icon"
          :disabled="loading || pos >= total"
          @click="turn(pos + 1)"
          title="下一页或节"
        >
          <ChevronRight />
        </button>
        <button class="icon" title="缩小" :disabled="loading || zoom <= 70" @click="resize(-10)">
          <Minus /></button
        >{{ zoom }}%
        <button class="icon" title="放大" :disabled="loading || zoom >= 200" @click="resize(10)">
          <Plus />
        </button>
      </div>
    </header>
    <div class="reader-body">
      <section ref="pane" class="reading-area">
        <div v-if="loading || error" class="empty">{{ error || '正在载入正文…' }}</div>
        <div v-show="!error && !loading" class="reading-page" :class="{ 'sheet-pdf': pdf }">
          <template v-if="pdf">
            <canvas ref="canvas"></canvas>
            <div ref="layer" class="pdf-layer" @mousedown="alignStart"></div>
            <mark
              v-for="([x, y, w, h], i) in origin?.rects"
              :key="i"
              :style="{
                left: x * 100 + '%',
                top: y * 100 + '%',
                width: w * 100 + '%',
                height: h * 100 + '%',
              }"
            ></mark>
          </template>
          <div v-else ref="layer" class="text-page" :style="{ fontSize: (17 * zoom) / 100 + 'px' }">
            <template v-if="origin"
              >{{ text.slice(0, origin.start) }}<mark>{{ origin.excerpt }}</mark
              >{{ text.slice(origin.start + origin.excerpt.length) }}</template
            ><template v-else>{{ text }}</template>
          </div>
        </div>
      </section>
      <aside class="reader-notes">
        <button
          v-if="prefs.enabled"
          class="btn ai-btn"
          :disabled="loading || !!error || (pdf && scan && !manual.trim())"
          @click="summarize"
        >
          <Sparkles />{{ clip ? '分析选中文字' : pdf ? '总结本页' : '总结本节' }}与提取原句
        </button>
        <div v-if="insights" class="insights">
          <strong>阅读摘要</strong>
          <p>{{ insights.text }}</p>
          <small>{{ insights.tags.join(' / ') }}</small
          ><button v-for="s in insights.excerpts" class="suggested" :key="s" @click="useSuggestion(s)">
            选用原句　{{ s }}
          </button>
        </div>
        <h3>
          <Highlighter />摘录原文
          <button v-if="!pdf" class="link" @click="selectSection" :disabled="loading || !!error">
            选取本节
          </button>
        </h3>
        <p v-if="origin" class="origin-info">
          已定位到第 {{ pos }} {{ unit }}{{ pdf && !origin.rects.length ? '的手动摘录' : '' }}
        </p>
        <p>
          {{
            pdf
              ? scan
                ? '当前页没有可选文字，请对照原件手动录入。'
                : '选取一段文字，保存前请核对 PDF 的换行和字符。'
              : '在正文中选取文字。位置按提取后的正文分节，每节最多 3200 字。'
          }}
        </p>
        <div v-if="clip" class="clip-text">{{ clip.excerpt }}</div>
        <textarea
          v-else-if="pdf"
          v-model="manual"
          rows="4"
          placeholder="也可手动输入本页原文"
          maxlength="100000"
        ></textarea>
        <div class="between" v-if="clip">
          <small>已选 {{ clip.excerpt.length }} 字 · 第 {{ pos }} {{ unit }}</small
          ><button class="link" @click="clip = undefined">清除</button>
        </div>
        <select v-if="groups.length" v-model="library" aria-label="摘录到哪个语料库">
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
        <button
          class="btn primary"
          :disabled="!!error || loading || (!!library && !(clip || manual.trim()))"
          @click="save"
        >
          {{ library ? '摘录到语料库' : '新建语料库' }}
        </button>
        <h3><BookOpen />本篇摘录 · {{ linked.length }}</h3>
        <p v-if="!linked.length">保存后可在这里回看摘录，或将它们一起放进文档。</p>
        <div class="clip-row" v-for="e in linked" :key="e.id">
          <button class="truncate" @click="showQuote(e.current_version_id)">
            {{ e.title }}<small>{{ current(e).locator }}</small>
          </button>
          <button title="语料详情" class="icon" @click="inspect(e.id)"><ArrowUpRight /></button>
        </div>
        <button v-if="linked.length" class="btn" @click="fromSelection(linked.map((e) => e.id))">
          <FilePlus2 />用本篇摘录新建文档
        </button>
      </aside>
    </div>
  </main>
</template>
