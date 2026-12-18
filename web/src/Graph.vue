<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Minus, Plus, RotateCcw, ChevronRight, Network, BookOpen } from 'lucide-vue-next'
import {
  usage,
  docs,
  entry,
  atLocation,
  sourceKey,
  go,
  inspect,
  viewSource,
  material,
  parts,
  type Location,
} from './store'
import { reviewSentences } from './citations'
const all = computed(() => [...usage.value.values()].flat())
const documents = computed(() => docs.value.filter((d) => all.value.some((u) => u.doc.id === d.id)))
const docId = ref(Number(parts.value[1]) || documents.value[0]?.id || 0),
  q = ref('')
const page = ref(0),
  limit = 8,
  selected = ref('')
const zoom = ref(1),
  dx = ref(0),
  dy = ref(0),
  svg = ref<SVGSVGElement>()
const filtered = computed(() =>
  all.value.filter(
    (u) =>
      (!docId.value || u.doc.id === docId.value) &&
      [
        u.doc.title,
        u.v.source_title,
        u.v.author,
        u.v.source_ref,
        u.v.publication?.doi || '',
        u.section,
        entry(u.v.entry_id).title,
        u.v.text,
      ].some((s) => s.toLowerCase().includes(q.value.trim().toLowerCase())),
  ),
)
const versions = computed(() =>
  [...new Map(filtered.value.map((u) => [u.v.id, u.v])).values()].sort(
    (a, b) => a.source_title.localeCompare(b.source_title, 'zh-CN') || a.id - b.id,
  ),
)
const total = computed(() => Math.max(1, Math.ceil(versions.value.length / limit)))
const sourceCount = computed(() => new Set(versions.value.map(sourceKey)).size)
const visible = computed(() => versions.value.slice(page.value * limit, (page.value + 1) * limit))
const useList = computed(() => filtered.value.filter((u) => visible.value.some((v) => v.id === u.v.id)))
type Point = { x: number; y: number }
type Vertex = Point & { id: string; title: string; sub: string; col: number; uses: Location[] }
const positions = ref<Record<string, Point>>({})
const key = (u: Location, col: number) =>
  col === 0 ? 's' + sourceKey(u.v) : col === 1 ? 'v' + u.v.id : 'd' + u.doc.id
const height = computed(() =>
  Math.max(
    420,
    42 + Math.max(visible.value.length, new Set(useList.value.map((r) => r.doc.id)).size) * 68,
  ),
)
const nodes = computed(() => {
  const result: Vertex[] = []
  for (const col of [0, 1, 2]) {
    const groups = new Map<string, Location[]>()
    for (const u of useList.value) {
      const id = key(u, col)
      if (!groups.has(id)) groups.set(id, [])
      groups.get(id)!.push(u)
    }
    const sorted = [...groups.entries()].sort(
      (a, b) =>
        a[1][0].v.source_title.localeCompare(b[1][0].v.source_title, 'zh-CN') ||
        a[1][0].v.id - b[1][0].v.id,
    )
    sorted.forEach(([id, uses], i) => {
      const { v, doc } = uses[0]
      const title = [v.source_title, entry(v.entry_id).title, doc.title][col]
      const count = new Set(uses.map((u) => u.v.id)).size
      result.push({
        id,
        col,
        title,
        uses,
        sub: [
          count + ' 条语料',
          'v' + v.version_no + ' · ' + uses.length + ' 处引用',
          uses.length + ' 处引用',
        ][col],
        ...(positions.value[id] || {
          x: 18 + col * 294,
          y: 16 + ((height.value - 36) * (i + 0.5)) / sorted.length,
        }),
      })
    })
  }
  return result
})
const current = computed(() => nodes.value.find((n) => n.id === selected.value))
const related = computed(
  () => new Set(current.value?.uses.flatMap((u) => [0, 1, 2].map((col) => key(u, col)))),
)
const links = computed(() =>
  nodes.value
    .filter((n) => n.col === 1)
    .flatMap((n) => {
      const ids = new Set(n.uses.flatMap((u) => [key(u, 0), key(u, 2)]))
      return nodes.value
        .filter((m) => ids.has(m.id))
        .map((m) => {
          const [s, t] = m.col === 0 ? [m, n] : [n, m]
          const mid = (s.x + 216 + t.x) / 2
          return {
            id: [s.id, t.id].join('-'),
            path:
              'M' +
              (s.x + 216) +
              ' ' +
              s.y +
              ' C' +
              mid +
              ' ' +
              s.y +
              ' ' +
              mid +
              ' ' +
              t.y +
              ' ' +
              t.x +
              ' ' +
              t.y,
            on:
              !current.value ||
              current.value.uses.some((u) => key(u, s.col) === s.id && key(u, t.col) === t.id),
          }
        })
    }),
)
const reset = () => {
  zoom.value = 1
  dx.value = 0
  dy.value = 0
  positions.value = {}
}
watch([q, docId], () => {
  page.value = 0
  selected.value = ''
  reset()
})
watch(page, () => {
  selected.value = ''
  reset()
})
function scale(d: number, center: Point = { x: 420, y: height.value / 2 }) {
  const next = Math.min(2.5, Math.max(0.5, zoom.value + d))
  dx.value = center.x - ((center.x - dx.value) * next) / zoom.value
  dy.value = center.y - ((center.y - dy.value) * next) / zoom.value
  zoom.value = next
}
let drag: { id: string; base: Point; start: Point } | undefined
function coord(e: MouseEvent) {
  return new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.value!.getScreenCTM()!.inverse())
}
function wheel(e: WheelEvent) {
  if (!e.ctrlKey || !e.deltaY) return
  e.preventDefault()
  scale(e.deltaY < 0 ? 0.1 : -0.1, coord(e))
}
function stopDrag() {
  drag = undefined
}
function start(e: PointerEvent, n?: Vertex) {
  if (e.button !== 0) return
  svg.value!.setPointerCapture(e.pointerId)
  drag = {
    id: n?.id || '',
    base: n ? { x: n.x, y: n.y } : { x: dx.value, y: dy.value },
    start: coord(e),
  }
  if (n) selected.value = n.id
  else selected.value = ''
}
function move(e: PointerEvent) {
  if (!drag) return
  const pt = coord(e),
    ratio = drag.id ? zoom.value : 1
  const x = drag.base.x + (pt.x - drag.start.x) / ratio,
    y = drag.base.y + (pt.y - drag.start.y) / ratio
  if (drag.id) positions.value[drag.id] = { x, y }
  else {
    dx.value = x
    dy.value = y
  }
}
function snippet(u: Location) {
  const b = u.doc.blocks[u.index]
  if (b.kind === 'quote') return u.v.text
  if (!b.meta?.rich) return b.content
  let i = 0
  for (const line of reviewSentences(b).flat()) {
    i += line.ids.length
    if (i > u.mark) return line.text
  }
  return b.content
}
</script>
<template>
  <main class="main">
    <div class="heading">
      <h1>溯源图谱</h1>
      <button class="btn" @click="go('trace')">返回引用列表</button>
    </div>
    <div class="panel graph-frame">
      <div class="actions wrap evidence-tools">
        <select v-model="docId" aria-label="图谱文档">
          <option :value="0">全部引用文档</option>
          <option v-for="d in documents" :key="d.id" :value="d.id">{{ d.title }}</option>
        </select>
        <input type="search" v-model="q" placeholder="搜索资料、语料、章节" />
        <div class="spacer"></div>
        <strong
          >{{ sourceCount }} 份资料 · {{ versions.length }} 条语料版本 ·
          {{ filtered.length }} 处引用</strong
        >
      </div>
      <div class="graph-layout" v-if="nodes.length">
        <section>
          <div class="graph-head"><span>原始资料</span><span>语料版本</span><span>引用文档</span></div>
          <div class="graph-view">
            <svg
              ref="svg"
              :viewBox="'0 0 840 ' + height"
              @pointerdown="start($event)"
              @pointermove="move"
              @pointerup="stopDrag"
              @lostpointercapture="stopDrag"
              @pointercancel="stopDrag"
              @wheel="wheel"
            >
              <g :transform="'translate(' + dx + ' ' + dy + ') scale(' + zoom + ')'">
                <path
                  v-for="edge in links"
                  :key="edge.id"
                  :d="edge.path"
                  fill="none"
                  :stroke="current ? '#5179ea' : '#b7c9e5'"
                  :stroke-width="current ? 2.2 : 1.6"
                  :opacity="edge.on ? 1 : 0.15"
                />
                <g
                  v-for="n in nodes"
                  :key="n.id"
                  :transform="'translate(' + n.x + ' ' + n.y + ')'"
                  :opacity="!current || related.has(n.id) ? 1 : 0.42"
                  role="button"
                  :aria-label="n.title + ' ' + n.sub"
                  tabindex="0"
                  @pointerdown.stop="start($event, n)"
                  @keydown.enter.prevent="selected = n.id"
                  @keydown.space.prevent="selected = n.id"
                >
                  <title>{{ n.title }}</title>
                  <rect
                    width="216"
                    height="52"
                    y="-26"
                    rx="9"
                    :fill="['#ecf7f5', '#eff4ff', '#f5f1ff'][n.col]"
                    :stroke="selected === n.id ? '#326af6' : '#cdd9ed'"
                    :stroke-width="selected === n.id ? 2.5 : 1"
                  />
                  <text x="12" y="-4" font-weight="600" font-size="14" fill="#233a58">
                    {{ n.title.length > 13 ? n.title.slice(0, 12) + '…' : n.title }}
                  </text>
                  <text x="12" y="15" font-size="12" :fill="['#12796e', '#315fbe', '#6a4eb0'][n.col]">
                    {{ n.sub }}
                  </text>
                </g>
              </g>
            </svg>
          </div>
          <div class="actions wrap graph-nav">
            <button class="icon" title="缩小" @click="scale(-0.15)"><Minus /></button
            >{{ Math.round(zoom * 100) }}%
            <button class="icon" title="放大" @click="scale(0.15)"><Plus /></button
            ><button class="icon" title="恢复布局" @click="reset"><RotateCcw /></button>
            <div class="spacer"></div>
            <button class="link" @click="page--" :disabled="!page">上一组</button>{{ page + 1 }} /
            {{ total }}<button class="link" @click="page++" :disabled="page >= total - 1">下一组</button>
          </div>
          <small
            >拖动节点或空白处调整布局，按住 Ctrl
            滚动缩放。节点计数仅包含当前组，顶部统计覆盖全部筛选结果。</small
          >
        </section>
        <aside class="graph-details">
          <h3><Network /> {{ current?.title || '本组引用位置' }}</h3>
          <p class="muted-note">
            {{ current ? '高亮显示该节点的关联路径。' : '选择节点筛选对应路径，点击下方句子跳到文稿。' }}
          </p>
          <div v-if="current" class="actions wrap">
            <button class="link" v-if="current.col === 1" @click="inspect(current.uses[0].v.entry_id)">
              语料详情
            </button>
            <button
              class="link"
              v-if="
                current.col !== 2 &&
                current.uses[0].v.origin &&
                material(current.uses[0].v.origin!.material_id)
              "
              @click="viewSource(current.uses[0].v)"
            >
              <BookOpen />回到原文
            </button>
            <button class="link" @click="selected = ''">取消选择</button>
          </div>
          <button
            v-for="u in current?.uses || useList"
            :key="atLocation(u)"
            class="graph-hit"
            @click="go(atLocation(u))"
          >
            <div>
              <strong>{{ u.doc.title }}</strong
              ><small
                >{{ u.section }} · 第 {{ u.index + 1 }} 块第 {{ u.mark + 1 }} 处 · v{{
                  u.v.version_no
                }}</small
              >
              <p>{{ snippet(u) }}</p>
            </div>
            <ChevronRight />
          </button>
        </aside>
      </div>
      <div class="empty" v-else>没有符合条件的引用记录。请切换文档、清空搜索或先在文档中插入引用。</div>
    </div>
  </main>
</template>
