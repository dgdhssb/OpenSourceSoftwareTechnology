<script setup lang="ts">
import { ref, computed, watch, watchEffect, nextTick } from 'vue'
import { ElDialog, ElMessage } from 'element-plus'
import { Sparkles, Download, ChartNoAxesCombined, ArrowRight, Pencil, Check } from 'lucide-vue-next'
import { entries, groups, version, current, entry, request, report, type Block } from './store'
import { summary } from './evidence'
import { draw, type Kind } from './plot'
import { block } from './writing'
import { draftContent, inlineIds, type Sentence } from './citations'
import { cloud, prefs } from './cloud'
import {
  markSources,
  parseAnnotations,
  chartQuestion,
  annualAmounts,
  annotate,
  needsEdit,
  groupsOf,
  groupTitle,
  groupKey,
  compareError,
  toRows,
  pieError,
  unknown,
  type Axis,
  type Candidate,
  type Dimensions,
  type Point,
} from './chartData'

const props = defineProps<{ ids: number[]; library?: boolean; collection?: number }>()
const emit = defineEmits<{ close: []; insert: [Block[]] }>()
const open = ref(true),
  selected = ref([...new Set(props.ids)]),
  filter = ref(props.collection || 0)
const q = ref(''),
  onlyChosen = ref(false),
  goal = ref(''),
  notice = ref('')
const phase = ref<'source' | 'review' | 'preview'>('source')
const panel = ref<HTMLElement>(),
  canvas = ref<HTMLCanvasElement>()
const kind = ref<Kind>('bar'),
  axis = ref<Axis>('object'),
  pick = ref('')
const types = { line: '折线图', bar: '柱状图', pie: '饼图', table: '数据对比表' }
const axes = { object: '比较对象', period: '比较时间', matrix: '对象 × 时间' }
const candidates = ref<Candidate[]>([]),
  omitted = ref<string[]>([])
const caption = ref(''),
  analysis = ref<Sentence[]>([]),
  include = ref(false)
const sending = ref(false),
  extracting = ref(false),
  additive = ref(false)
const base = computed(() => [
  ...new Set([...props.ids, ...entries.value.map((e) => current(e).id)]),
])
const sources = computed(() =>
  base.value.filter((id) => {
    const e = entry(version(id).entry_id)
    return onlyChosen.value
      ? selected.value.includes(id)
      : (!filter.value || filter.value === e.collection_id) &&
          (!q.value || (e.title + version(id).text).toLowerCase().includes(q.value.toLowerCase()))
  }),
)
const inputs = computed(() => markSources(selected.value.map(version)))
const points = computed(() => inputs.value.flatMap((s) => s.points))
const annual = computed(() => annualAmounts(inputs.value))
const series = computed(() => groupsOf(candidates.value, axis.value))
const group = computed(() => series.value.find(([key]) => key === pick.value)?.[1] || [])
const kept = computed(() => group.value.filter((r) => !omitted.value.includes(r.token)))
const rows = computed(() => toRows(kept.value, axis.value))
const issue = computed(() => compareError(kept.value, axis.value))
const missingUnit = computed(() => !!kept.value.length && !rows.value[0].unit)
const multipleSources = computed(() => new Set(kept.value.map((r) => r.id)).size > 1)
const comparable = ref(false)
const needsConfirmation = computed(() => multipleSources.value && !comparable.value)
watch(
  kept,
  () => {
    comparable.value = false
  },
  { flush: 'sync' },
)
const trace = (id: number) => {
  const v = version(id)
  return entry(v.entry_id).title + ' · v' + v.version_no + ' · ' + (v.locator || '未记录原文位置')
}
const invalid = computed(() => {
  if (phase.value !== 'preview' || issue.value || editing.value)
    return issue.value || '请先核对原文。'
  if (rows.value.length > (kind.value === 'table' ? 30 : 12))
    return '单图最多 12 项，对比表最多 30 项，请返回核对并取消部分数据。'
  if (kind.value === 'pie')
    return (
      pieError(kept.value, axis.value) ||
      (!additive.value ? '请确认各部分互斥且合计构成同一总体。' : '')
    )
  return ''
})
const trend = computed(() => (axis.value === 'period' && !issue.value ? summary(rows.value) : ''))
const label = (r: Candidate) =>
  groupTitle(r, axis.value) +
  ' · ' +
  (r.unit || unknown) +
  (r.unit === unknown || r.period === unknown ? ' · 材料 ' + r.source : '')
const skipped = computed(
  () => inputs.value.filter((s) => !candidates.value.some((c) => c.id === s.id)).length,
)
const editing = ref<Point>(),
  manual = ref(false),
  manualId = ref<number>()
const blank = (): Dimensions => ({ metric: '', unit: unknown, scope: '', object: '', period: '' })
const fields = ref<Dimensions>(blank())
const available = computed(
  () =>
    inputs.value
      .find((s) => s.id === manualId.value)
      ?.points.filter((p) => !candidates.value.some((r) => p.token === r.token)) || [],
)
const around = (p: Point, size = 54) => {
  const text = version(p.id).text,
    start = p.offset,
    end = start + p.raw.length
  return [
    (start > size ? '…' : '') + text.slice(Math.max(0, start - size), start),
    text.slice(end, end + size) + (text.length - end > size ? '…' : ''),
  ]
}
function show(next: typeof phase.value) {
  phase.value = next
  editing.value = undefined
  manual.value = false
  nextTick(() => panel.value?.scrollTo({ top: 0 }))
}
function clearSources() {
  selected.value = []
  onlyChosen.value = false
}
function choose(key: string) {
  pick.value = key
  omitted.value = []
  editing.value = undefined
  manual.value = false
}
function switchAxis(key: Axis) {
  axis.value = key
  choose(series.value.find(([, rs]) => !compareError(rs, key))?.[0] || series.value[0]?.[0] || '')
}
function changeKind(k: Kind) {
  kind.value = k
  additive.value = false
}
function review(list: Candidate[], message = '') {
  candidates.value = list
  notice.value = message
  const best = (['matrix', 'period', 'object'] as const).find((a) =>
    groupsOf(list, a).some(([, rs]) => !compareError(rs, a)),
  )
  switchAxis(best || 'object')
  show('review')
}
let revision = 0
watch(
  [() => selected.value.join(','), goal],
  () => {
    revision++
    candidates.value = []
    notice.value = ''
    pick.value = ''
    omitted.value = []
    show('source')
  },
  { flush: 'sync' },
)
watch(
  [phase, kind, kept],
  () => {
    analysis.value = []
    include.value = false
  },
  { flush: 'sync' },
)
watchEffect(() => {
  if (canvas.value && !invalid.value) draw(canvas.value, rows.value, kind.value, axis.value)
})
async function extract() {
  if (!points.value.length || extracting.value) return
  const snapshot = revision
  const marked = inputs.value
  extracting.value = true
  try {
    const result = await cloud(
      'extract',
      chartQuestion(goal.value.trim()),
      marked.map((s) => s.annotated),
    )
    if (!result || snapshot !== revision || !open.value) return
    const { rows: list, rejected } = parseAnnotations(result, marked)
    if (!list.length) {
      notice.value = '没有可核对的结果。请明确指标或缩小选材范围，也可以手动标注原文数字。'
      return
    }
    review(list, rejected ? '已排除 ' + rejected + ' 行无法对应原文、编号或单位的回答。' : '')
  } finally {
    extracting.value = false
  }
}
function beginManual() {
  if (phase.value === 'source') review(candidates.value)
  manual.value = true
  editing.value = undefined
  manualId.value =
    inputs.value.find((s) =>
      s.points.some((p) => !candidates.value.some((r) => r.token === p.token)),
    )?.id || selected.value[0]
}
function edit(p: Point, r?: Candidate) {
  editing.value = p
  manual.value = false
  const sample = r || group.value[0]
  fields.value = sample
    ? {
        metric: sample.metric,
        unit: sample.unit,
        scope: sample.scope,
        object: r || axis.value === 'period' ? sample.object : '',
        period: r || axis.value === 'object' ? sample.period : '',
      }
    : blank()
  if (p.suffix) fields.value.unit = p.suffix
  nextTick(() => panel.value?.querySelector('.mark-form')?.scrollIntoView({ block: 'nearest' }))
}
function save() {
  const row = annotate(editing.value!, fields.value)
  const warning = needsEdit(row)
  if (warning) return ElMessage.warning(warning)
  const i = candidates.value.findIndex((c) => c.token === row.token)
  if (i < 0) candidates.value.push(row)
  else candidates.value.splice(i, 1, row)
  choose(groupKey(row, axis.value))
}
function preview() {
  if (issue.value || editing.value || manual.value || needsConfirmation.value) return
  changeKind(
    axis.value === 'matrix' || rows.value.length > 12
      ? 'table'
      : axis.value === 'period'
        ? 'line'
        : 'bar',
  )
  caption.value = rows.value[0].metric
  show('preview')
}
const selection = computed(() => JSON.stringify([phase.value, kind.value, rows.value]))
async function explain() {
  if (invalid.value) return
  const snapshot = selection.value
  const r = await cloud(
    'analysis',
    '按对象和时间比较所选数据，不推测原因，不把对象差异写成时间趋势。',
    rows.value.map((r) =>
      [r.metric, r.object, r.period, r.raw + (r.unit || '（单位未注明）')].join(' · '),
    ),
  )
  if (r && snapshot === selection.value && !invalid.value) {
    analysis.value = r.sentences.map((s: { text: string; refs: number[] }) => ({
      text: s.text,
      ids: [...new Set(s.refs.map((n) => rows.value[n - 1].id))],
    }))
    include.value = true
  }
}
function download() {
  if (invalid.value) return
  const a = document.createElement('a')
  a.href = canvas.value!.toDataURL()
  a.download = (caption.value || '图表') + '.png'
  a.click()
}
async function insert() {
  if (invalid.value || sending.value) return
  const refs = [...new Set(rows.value.map((r) => r.id))]
  const text = caption.value.trim() || rows.value[0].metric
  const titles = [...new Set(refs.map((id) => version(id).source_title))].join('、')
  const authors = [...new Set(refs.map((id) => version(id).author))].join('、')
  const short =
    (authors && authors.length <= 32 ? authors + '，' : '') +
    '据所引 ' +
    refs.length +
    ' 条语料整理'
  const source =
    (kept.value.some((r) => r.manual) ? '手动调整 · ' : '') + (titles.length <= 60 ? titles : short)
  const endpoints = [...new Set([rows.value[0].id, rows.value[rows.value.length - 1].id])]
  const notes = analysis.value.length
    ? analysis.value.filter((s) => s.text.trim())
    : [{ text: trend.value, ids: endpoints }]
  const withNotes = include.value,
    generated = analysis.value.length > 0
  sending.value = true
  try {
    const png = await new Promise<Blob>((resolve, reject) =>
      canvas.value!.toBlob((b) => (b ? resolve(b) : reject(Error('生成图片失败')))),
    )
    const img = await request(
      'pictures',
      'POST',
      new File([png], 'chart.png', { type: 'image/png' }),
    )
    const blocks = [
      block('image', text, {
        image: img.id,
        width: 100,
        refs,
        source,
      }),
    ]
    if (withNotes && notes.length) {
      const rich = draftContent(notes)
      blocks.push(
        block('paragraph', notes.map((s) => s.text).join(''), {
          rich,
          refs: inlineIds(rich),
          generated,
        }),
      )
    }
    emit('insert', blocks)
  } catch (err) {
    report(err)
  } finally {
    sending.value = false
  }
}
</script>
<template>
  <ElDialog
    v-model="open"
    title="从语料生成图表"
    width="min(1120px,97vw)"
    top="3vh"
    @closed="emit('close')"
    :close-on-click-modal="false"
  >
    <div class="chart-steps">
      <span :class="{ active: phase === 'source' }">1　选取语料</span><ArrowRight />
      <span :class="{ active: phase === 'review' }">2　核对数据</span><ArrowRight />
      <span :class="{ active: phase === 'preview' }">3　预览图表</span>
    </div>
    <div class="plot-layout studio-form" ref="panel" :class="{ 'single-plot': phase !== 'source' }">
      <div v-if="phase === 'source'" class="plot-choices">
        <div class="between">
          <strong>已选 {{ selected.length }} 条语料</strong>
          <button class="link" @click="clearSources">清空</button>
        </div>
        <select v-model="filter" aria-label="图表语料库" @change="onlyChosen = false">
          <option :value="0">全部语料库</option>
          <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
        <input
          type="search"
          v-model.trim="q"
          placeholder="筛选语料，如 GMAN"
          @input="onlyChosen = false"
        />
        <div class="between">
          <button
            class="link"
            v-if="!onlyChosen"
            @click="selected = [...new Set([...selected, ...sources])]"
          >
            选中筛选结果 · {{ sources.length }}
          </button>
          <button class="link" @click="onlyChosen = !onlyChosen">
            {{ onlyChosen ? '返回列表' : '只看已选' }}
          </button>
        </div>
        <div class="plot-list">
          <label class="evidence" v-for="id in sources" :key="id">
            <input type="checkbox" v-model="selected" :value="id" />
            <span
              >{{ entry(version(id).entry_id).title }} · v{{ version(id).version_no
              }}<small>{{ version(id).text }}</small></span
            >
          </label>
          <small v-if="!sources.length">没有匹配的语料。</small>
        </div>
      </div>
      <section class="plot-preview chart-start" v-if="phase === 'source'">
        <h2>想比较什么？</h2>
        <p>选择含实验结果或统计数据的语料。AI 会根据上下文标注每个数字，图表只使用原文中的数值。</p>
        <label
          >比较要求（选填）
          <textarea
            v-model="goal"
            rows="3"
            maxlength="600"
            placeholder="例如，比较 PeMS 上 GMAN 和 Graph WaveNet 在 15 分钟、1 小时的 MAE。"
          ></textarea>
        </label>
        <div class="actions wrap">
          <button
            class="btn ai-btn"
            :disabled="!points.length || !prefs.enabled || extracting"
            @click="extract"
          >
            <Sparkles />AI 提取数据
          </button>
          <button class="btn" :disabled="!points.length" @click="beginManual">
            <Pencil />手动标注
          </button>
          <button class="btn" v-if="annual.length >= 2" @click="review(annual)">
            本地提取年度经费 · {{ annual.length }} 项
          </button>
        </div>
        <p v-if="selected.length && !points.length" class="chart-notice">
          未找到可标注的数值。请选取包含明确测量结果的语料，页码、年份和预测时长不会单独作为结果。
        </p>
        <p v-else-if="notice" class="chart-notice">{{ notice }}</p>
        <p v-else class="muted-note">
          {{
            prefs.enabled
              ? '发送前可查看带编号的摘录。仅勾选的语料正文和要求会发送给模型。手动标注在本机完成。'
              : 'AI 已关闭，可以直接在本机手动标注原文数字。'
          }}
        </p>
        <div class="chart-hint">
          <strong>如何避免把不同实验画在一起？</strong>
          <p>
            比较模型时，固定数据集、指标、单位和预测时长。比较预测时长时，固定模型。想同时看两个维度，可以用交叉表。
          </p>
          <p>例如，PeMS 的 15 分钟 MAE 和 1 小时 MAE 会分开展示，PeMS04 的结果也会单独分组。</p>
        </div>
      </section>
      <section v-else-if="phase === 'review'" class="plot-preview">
        <div class="between wrap">
          <strong>从 {{ selected.length }} 条语料中标注了 {{ candidates.length }} 个值</strong>
          <div class="actions wrap">
            <button class="link" @click="show('source')">重新选材</button>
            <button class="link" @click="beginManual" :disabled="manual || !!editing">
              ＋ 补充数据
            </button>
          </div>
        </div>
        <p v-if="notice || (skipped && !manual)" class="chart-notice">
          {{ notice }} {{ skipped ? '有 ' + skipped + ' 条语料尚无标注。' : '' }}
        </p>
        <div class="chart-hint" v-if="manual">
          <div class="between">
            <strong>选择一个原文数字</strong
            ><button class="link" @click="manual = false">收起</button>
          </div>
          <select v-model="manualId" aria-label="手动标注的来源">
            <option v-for="id in selected" :value="id" :key="id">{{ trace(id) }}</option>
          </select>
          <p v-if="!available.length">本条语料中没有尚未标注的数值。</p>
          <button v-for="pt in available" :key="pt.token" class="mark-number" @click="edit(pt)">
            {{ around(pt, 35)[0] }}<mark>{{ pt.raw }}</mark
            >{{ around(pt, 35)[1] }}
          </button>
        </div>
        <div v-if="editing" class="mark-form chart-hint">
          <strong>{{ trace(editing.id) }}</strong>
          <p>
            {{ around(editing, 150)[0] }}<mark>{{ editing.raw }}</mark
            >{{ around(editing, 150)[1] }}
          </p>
          <div class="dimension-form">
            <label
              >指标<input v-model.trim="fields.metric" maxlength="50" placeholder="MAE"
            /></label>
            <label
              >单位<input v-model.trim="fields.unit" maxlength="20" :readonly="!!editing.suffix"
            /></label>
            <label
              >数据集、任务及其他条件<input
                v-model.trim="fields.scope"
                maxlength="100"
                placeholder="PeMS 速度预测"
            /></label>
            <label
              >对象<input v-model.trim="fields.object" maxlength="70" placeholder="GMAN"
            /></label>
            <label
              >年份或预测时长<input
                v-model.trim="fields.period"
                maxlength="50"
                placeholder="15 分钟"
            /></label>
          </div>
          <p>原文没有给出单位时保留“未注明”。与时间无关时填“不适用”。</p>
          <div class="actions">
            <button class="btn primary" @click="save">保存标注</button
            ><button class="btn" @click="editing = undefined">取消标注</button>
          </div>
        </div>
        <template v-if="candidates.length && !manual && !editing">
          <div class="compare-tools">
            <div class="segments wrap">
              <button
                v-for="(t, k) in axes"
                :key="k"
                :class="{ chosen: k === axis }"
                @click="switchAxis(k)"
              >
                {{ t }}
              </button>
            </div>
            <select
              :value="pick"
              aria-label="可比较的数据组"
              @change="choose(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="[key, list] in series" :key="key" :value="key">
                {{ label(list[0]) }} · {{ list.length }} 项
              </option>
            </select>
          </div>
          <p class="muted-note">
            共 {{ series.length }} 组。{{
              axis === 'matrix'
                ? '交叉表按对象和时间排列，每格只允许一个值。'
                : axis === 'period'
                  ? '本组固定对象，按年份或预测时长比较。'
                  : '本组固定时间，比较不同对象。'
            }}{{ missingUnit ? '原文未注明单位，仅限同一条语料内比较。' : '' }}
          </p>
          <div class="evidence-list">
            <div
              v-for="r in group"
              :key="r.token"
              class="chart-record"
              :class="{ omitted: omitted.includes(r.token) }"
            >
              <input
                type="checkbox"
                :aria-label="'保留 ' + r.object + ' ' + r.period"
                :checked="!omitted.includes(r.token)"
                @change="
                  omitted.includes(r.token)
                    ? (omitted = omitted.filter((t) => t !== r.token))
                    : omitted.push(r.token)
                "
              />
              <div class="chart-reading">
                <strong>{{ r.raw }} {{ r.unit === unknown ? '' : r.unit }}</strong>
                <span>{{ r.object }} · {{ r.period }}</span
                ><small>{{ r.metric }} · {{ r.scope }}</small>
              </div>
              <div class="chart-quote">
                <small>{{ trace(r.id) }}</small>
                <p>
                  {{ around(r)[0] }}<mark>{{ r.raw }}</mark
                  >{{ around(r)[1] }}
                </p>
                <details>
                  <summary>完整语料</summary>
                  <p class="preserve">{{ version(r.id).text }}</p>
                </details>
              </div>
              <button class="link" @click="edit(r, r)">修正标注</button>
            </div>
          </div>
          <p v-if="issue" class="chart-notice">{{ issue }}</p>
          <p v-else-if="!multipleSources">
            请逐项核对原文、指标、单位和实验条件。模型可能把同名指标或相邻数字对应错。
          </p>
        </template>
      </section>
      <section class="plot-preview final-plot" v-else>
        <div class="between wrap">
          <div class="segments wrap" v-if="axis !== 'matrix'">
            <template v-for="(t, k) in types" :key="k">
              <button
                v-if="
                  k === 'table' ||
                  (k === 'line' && axis === 'period') ||
                  (k === 'pie' && axis === 'object') ||
                  k === 'bar'
                "
                :class="{ chosen: k === kind }"
                @click="changeKind(k)"
              >
                {{ t }}
              </button>
            </template>
          </div>
          <strong v-else>对象与时间交叉表</strong>
          <button class="link" @click="show('review')">返回核对 · {{ rows.length }} 项</button>
        </div>
        <label v-if="kind === 'pie' && !pieError(kept, axis)" class="check"
          ><input type="checkbox" v-model="additive" />各项互斥且共同构成同一总体</label
        >
        <p v-if="invalid" class="chart-notice">{{ invalid }}</p>
        <div class="plot-result">
          <canvas v-show="!invalid" ref="canvas" :aria-label="caption + '图表预览'"></canvas>
          <div v-if="!invalid" class="plot-details">
            <label>图注<input v-model="caption" maxlength="400" /></label>
            <details>
              <summary>查看数据出处 · {{ rows.length }} 项</summary>
              <p v-for="r in rows" :key="r.token">
                {{ r.object }} · {{ r.period }} · {{ r.raw }}{{ r.unit }}<br />{{ trace(r.id) }}
              </p>
            </details>
            <div class="analysis-box" v-if="trend || prefs.enabled || analysis.length">
              <p v-if="trend && !analysis.length">{{ trend }}</p>
              <label v-for="(sentence, i) in analysis" :key="i">
                第 {{ i + 1 }} 句 ·
                {{ sentence.ids.map((id) => entry(version(id).entry_id).title).join('、') }}
                <textarea v-model="sentence.text" rows="3" aria-label="编辑 AI 图表解读"></textarea>
              </label>
              <div class="actions wrap">
                <label class="check" v-if="analysis.length || trend"
                  ><input type="checkbox" v-model="include" />同时插入{{
                    analysis.length ? ' AI 解读' : '变化摘要'
                  }}</label
                >
                <button class="link" v-if="prefs.enabled" @click="explain">
                  <Sparkles />AI 解读
                </button>
              </div>
            </div>
            <p class="muted-note">
              插入文档后保留图注和语料版本引用。原文更新后需重新核对并生成图表。
            </p>
          </div>
        </div>
      </section>
    </div>
    <template #footer>
      <div class="actions wrap">
        <button v-if="phase === 'preview'" class="btn" @click="download" :disabled="!!invalid">
          <Download />下载 PNG
        </button>
        <button
          v-else-if="phase === 'source' && candidates.length"
          class="link"
          @click="show('review')"
        >
          继续核对上次标注
        </button>
        <label
          class="check compare-confirm"
          v-else-if="phase === 'review' && !manual && !editing && !issue && multipleSources"
        >
          <input type="checkbox" v-model="comparable" />已核对
          {{ kept.length }} 项数据的来源、单位和比较条件，确认可以跨语料比较
        </label>
        <span v-else-if="phase === 'review' && !manual && !editing" class="review-count"
          >本组保留 {{ kept.length }} / {{ group.length }} 项</span
        >
        <div class="spacer"></div>
        <button class="btn" @click="open = false">取消</button>
        <button
          v-if="phase === 'review'"
          class="btn primary"
          :disabled="!!issue || manual || !!editing || needsConfirmation"
          @click="preview"
        >
          <Check />已核对，生成图表
        </button>
        <button
          v-if="phase === 'preview'"
          class="btn primary"
          :disabled="!!invalid || sending"
          @click="insert"
        >
          <ChartNoAxesCombined />{{ library ? '创建含图文档' : '插入文档' }}
        </button>
      </div>
    </template>
  </ElDialog>
</template>
