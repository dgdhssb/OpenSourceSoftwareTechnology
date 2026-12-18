<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Sparkles,
  MessagesSquare,
  PenLine,
  Search,
  BookOpen,
  ArrowUp,
  ArrowDown,
  Trash2,
  Plus,
} from 'lucide-vue-next'
import {
  entries,
  version,
  entry,
  current,
  searchEntry,
  inspect,
  viewSource,
  go,
  mutate,
  busy,
  dirty,
  state,
  type Block,
} from './store'
import { templates, presetIndex, block } from './writing'
import { cloud, prefs, writingSeed, score } from './cloud'
import { draftContent, inlineIds, type Sentence } from './citations'
import DraftReview from './DraftReview.vue'
import {
  allocation,
  candidates,
  nonempty,
  readyForDraft,
  outputLines,
  restoreSection,
  retained,
  stats,
  unpack,
  unique,
  type Chapter,
  type RangeMode,
  type ResponseSection,
  type ReviewLine,
  type Section,
} from './drafting'
import './drafting.css'
const defaultMode = ref<RangeMode>('strict'),
  defaultLimit = ref(3),
  highlight = ref(true),
  combine = ref(true)
const newScope = () => ({ mode: defaultMode.value, limit: defaultLimit.value })
function applyScope() {
  plan.value.forEach((s) => Object.assign(s, newScope()))
  ElMessage.success('已应用到全部章节，已有草稿会按新的范围重新检查')
}
const seed = writingSeed.value
writingSeed.value = undefined
const mode = ref<'write' | 'ask'>('write'),
  q = ref(''),
  question = ref(''),
  needs = ref(''),
  tone = ref(prefs.tone),
  words = ref(1500),
  title = ref(seed?.name || ''),
  choice = ref(presetIndex(seed?.key)),
  picked = ref<number[]>(seed?.ids || [])
const plan = ref<Section[]>([]),
  answer = ref<Sentence>(),
  chosen = computed(() => templates.value[choice.value])
const sources = computed(() => entries.value.filter((e) => searchEntry(e, q.value)))
const matches = computed(() =>
  entries.value
    .map((e) => ({
      v: current(e),
      score: score(question.value, [e.title, e.notes.tags.join(' '), current(e).text].join(' ')),
    }))
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 6),
)
const ranked = ref<number[]>([])
const similar = computed(() => {
  const first = picked.value[0]
  if (!first) return []
  const ref = version(first).text.slice(0, 280)
  return entries.value
    .filter((e) => !picked.value.includes(e.current_version_id))
    .map((e) => ({ e, n: score(ref, current(e).text) }))
    .filter((r) => r.n >= 3)
    .sort((a, b) => b.n - a.n)
    .slice(0, 3)
})
const label = (id: number) => entry(version(id).entry_id).title + ' · v' + version(id).version_no
const texts = (ids: number[]) => ids.map((id) => version(id).text)
const reports = computed(() => plan.value.map((s) => stats(s, picked.value)))
const firstProblem = computed(() => reports.value.findIndex((r) => r.errors.length))
const totalPending = computed(() => reports.value.reduce((n, r) => n + r.unresolved, 0))
const allUsed = computed(() => unique(reports.value.flatMap((r) => [...r.core, ...r.extra])))
const allSuggested = computed(() => unique(reports.value.flatMap((r) => r.suggested)))
const allUnused = computed(() => picked.value.filter((n) => !allUsed.value.includes(n)))
const drafts = computed(() => plan.value.flatMap((s) => s.paragraphs))
const count = computed(() => drafts.value.filter(retained).length)
const draftSources = computed(() => {
  const cited = plan.value.filter((s) => s.mode !== 'none').flatMap((s) => s.paragraphs)
  const refs = cited.filter(retained).flatMap((p) => nonempty(p).flatMap((s) => s.ids))
  return unique([...refs, ...cited.flatMap((p) => p.sentences.flatMap((s) => s.ids))])
})
const priorCounts = computed(() => {
  let count = 0
  return plan.value.map((s) => {
    const earlier = count
    if (s.paragraphs.some(retained)) count++
    return earlier
  })
})
function showSource(id: number) {
  const target = document.getElementById('draft-source-' + id) as HTMLDetailsElement
  target.open = true
  target.querySelector('summary')?.focus({ preventScroll: true })
  target.scrollIntoView({ block: 'center' })
}
function search() {
  ranked.value = matches.value.map((x) => x.v.id)
  answer.value = undefined
}
watch(question, () => {
  ranked.value = []
  answer.value = undefined
})
async function ask() {
  const ids = [...ranked.value]
  const r = await cloud('ask', question.value, texts(ids))
  if (r) answer.value = { text: r.text, ids: r.refs.map((i: number) => ids[i - 1]) }
}
function useForWriting() {
  picked.value = [...new Set([...picked.value, ...ranked.value])]
  mode.value = 'write'
  needs.value = question.value
}
function requirement() {
  return (
    '题目：' + title.value + '。语气：' + tone.value + '。全文约 ' + words.value + ' 字。' + needs.value
  )
}
async function outline(ai: boolean) {
  if (!title.value.trim()) return ElMessage.warning('请填写文档标题')
  const t = chosen.value
  const names = t.sections.length ? t.sections : ['正文']
  if (ai) {
    const ids = [...picked.value]
    const result = await cloud(
      'plan',
      requirement() +
        '\n参考以下章节及要求：' +
        names.map((s, i) => s + ' ' + (t.hints[i] || '')).join('、'),
      texts(ids),
    )
    if (!result) return
    plan.value = result.sections.map((r: any) => ({
      ...newScope(),
      mode: r.refs.length ? defaultMode.value : 'none',
      title: r.title,
      hint: r.hint,
      ids: r.refs.map((n: number) => ids[n - 1]),
      paragraphs: [],
    }))
  } else
    plan.value = names.map((s, i) => ({
      ...newScope(),
      mode: picked.value.length ? defaultMode.value : 'none',
      title: s,
      hint: t.hints[i] || '',
      ids: [...picked.value],
      paragraphs: [],
    }))
}
type Snapshot = {
  defaults?: { mode: RangeMode; limit: number; highlight: boolean; combine?: boolean }
  name: string
  key: string
  ids: number[]
  tone: string
  words: number
  needs: string
  plan: Section[]
  time: number
}
const prefix = 'trace-draft-v2/' + (state.value.versions.at(-1)?.created_at || 'empty') + '/'
const newId = () => prefix + crypto.randomUUID()
const draftId = ref(newId()),
  savedAt = ref(0),
  saveError = ref(false)
const recent = ref<{ id: string; name: string; time: number }[]>([])
let loading = false
function scan() {
  const list = []
  try {
    for (const id of Object.keys(localStorage).filter((k) => k.startsWith(prefix))) {
      try {
        const d = JSON.parse(localStorage.getItem(id)!)
        if (Array.isArray(d.plan) && Array.isArray(d.ids))
          list.push({ id, name: d.name || '未命名草稿', time: d.time })
      } catch {
        continue
      }
    }
  } catch {
    saveError.value = true
  }
  recent.value = list.sort((a, b) => b.time - a.time)
}
function restoreDraft(key: string) {
  if (saveError.value && dirty.value) return ElMessage.warning('本地保存失败，请先创建文档以保留内容')
  let d: Snapshot | undefined
  if (key) {
    try {
      d = JSON.parse(localStorage.getItem(key)!) as Snapshot
      const used = [
        ...d.ids,
        ...d.plan.flatMap((s) => [
          ...s.ids,
          ...s.paragraphs.flatMap((p) => p.sentences.flatMap((t) => t.ids)),
        ]),
      ]
      if (!used.every((id) => version(id))) throw Error()
    } catch {
      return ElMessage.warning('草稿不可用或原语料版本已丢失，本次未加载')
    }
  }
  loading = true
  draftId.value = key || newId()
  savedAt.value = d?.time || 0
  title.value = d?.name || ''
  choice.value = presetIndex(d?.key)
  if (d && chosen.value.key !== d.key) ElMessage.warning('原模板已移除，已保留大纲并选用空白模板')
  tone.value = d?.tone || prefs.tone
  words.value = d?.words ?? 1500
  needs.value = d?.needs || ''
  picked.value = d?.ids || []
  defaultMode.value = d?.defaults?.mode || 'strict'
  defaultLimit.value = d?.defaults?.limit || 3
  highlight.value = d?.defaults?.highlight ?? true
  combine.value = d?.defaults?.combine ?? true
  plan.value = d?.plan.map(restoreSection) || []
  q.value = ''
  dirty.value = false
  loading = false
}
function persist() {
  if (loading) return
  try {
    const old = localStorage.getItem(draftId.value)
    if (old && JSON.parse(old).time !== savedAt.value) draftId.value = newId()
    const d: Snapshot = {
      defaults: { ...newScope(), highlight: highlight.value, combine: combine.value },
      name: title.value,
      key: chosen.value.key,
      ids: picked.value,
      tone: tone.value,
      words: words.value,
      needs: needs.value,
      plan: plan.value,
      time: Date.now(),
    }
    localStorage.setItem(draftId.value, JSON.stringify(d))
    savedAt.value = d.time
    recent.value = [
      { id: draftId.value, name: d.name || '未命名草稿', time: d.time },
      ...recent.value.filter((r) => r.id !== draftId.value),
    ]
    dirty.value = false
    saveError.value = false
  } catch {
    saveError.value = true
    dirty.value = true
  }
}
async function discardDraft() {
  try {
    await ElMessageBox.confirm('删除本浏览器里的这份写作草稿？已创建的文档不受影响。', '删除草稿', {
      confirmButtonText: '删除草稿',
      cancelButtonText: '保留',
    })
  } catch {
    return
  }
  try {
    const previous = localStorage.getItem(draftId.value)
    if (previous && JSON.parse(previous).time !== savedAt.value)
      return ElMessage.warning('草稿在另一窗口发生了变化，请先刷新')
    localStorage.removeItem(draftId.value)
    scan()
    restoreDraft('')
  } catch {
    ElMessage.warning('未能删除草稿')
  }
}
scan()
if (seed) persist()
else if (recent.value.length) restoreDraft(recent.value[0].id)
watch(
  [title, choice, picked, tone, words, needs, plan, defaultMode, defaultLimit, highlight, combine],
  persist,
  {
    deep: true,
    flush: 'sync',
  },
)
onBeforeUnmount(() => {
  loading = true
})
const unavailable = computed(() =>
  picked.value.filter(
    (id) => entry(version(id).entry_id).deleted_at || current(entry(version(id).entry_id)).id !== id,
  ),
)
function move(i: number, d: number) {
  const [s] = plan.value.splice(i, 1)
  plan.value.splice(i + d, 0, s)
}
const emptySections = computed(() => plan.value.filter((s) => readyForDraft(s) && !s.paragraphs.length))
function locateIssues() {
  const i = firstProblem.value
  if (i < 0) return
  ElMessage.warning('请先核对第 ' + (i + 1) + ' 节。' + reports.value[i].errors.join('。'))
  const section = document.getElementById('scope-section-' + i)
  const first = section?.querySelector<HTMLElement>('.has-questions .review-count')
  if (first) first.click()
  ;(first || section)?.scrollIntoView({ block: 'center' })
}
function appendDraft(s: Section, value: ResponseSection, ids: number[], chapter: Chapter) {
  const keep = !s.paragraphs.length
  s.paragraphs.push(
    ...value.paragraphs.map((p) => ({
      keep,
      sentences: p.sentences.map((t) => unpack(t, ids, chapter)),
    })),
  )
}
function reportGenerated(rows: ResponseSection[]) {
  const skipped = rows.reduce((n, r) => n + (r.skipped || 0), 0)
  const missing = rows.filter((r) => !r.paragraphs.length).length
  if (skipped || missing) {
    ElMessage.warning(
      [
        skipped ? skipped + ' 处结果未能解析，其他内容已保留' : '',
        missing ? missing + ' 节未生成正文，请核对材料后单独重试' : '',
      ]
        .filter(Boolean)
        .join('。'),
    )
  }
}
function ready(sections: Section[]) {
  if (sections.some((s) => !s.title.trim() || !readyForDraft(s))) {
    ElMessage.warning('请填写章节名称，并为需要引用的章节选择核心依据')
    return false
  }
  if (sections.some((s) => s.mode !== 'none' && s.ids.some((id) => !picked.value.includes(id)))) {
    ElMessage.warning('有核心依据已移出选材范围，请重新选择')
    return false
  }
  return true
}
async function draftAll() {
  const sections = [...emptySections.value]
  if (!sections.length || !ready(sections)) return
  if (sections.length > 40) return ElMessage.warning('一次最多起草 40 节，请分节生成')
  const { ids, chapters, previous } = allocation(sections, picked.value, plan.value, combine.value)
  const goal = Math.min(
    Math.round(words.value / plan.value.length),
    Math.max(30, Math.floor((prefs.tokens * 0.55) / sections.length)),
  )
  const r = await cloud(
    'manuscript',
    requirement() + '。本次只起草以下章节，每章约 ' + goal + ' 字。',
    texts(ids),
    chapters,
    previous,
  )
  if (!r) return
  sections.forEach((s, i) => appendDraft(s, r.sections[i], ids, chapters[i]))
  reportGenerated(r.sections)
}
async function draft(s: Section) {
  if (!ready([s])) return
  const { ids, chapters, previous } = allocation([s], picked.value, plan.value, combine.value)
  const r = await cloud(
    'draft',
    requirement() +
      '\n大纲：' +
      plan.value.map((s) => s.title).join('、') +
      '。仅起草下方指定的一节，约 ' +
      Math.round(words.value / plan.value.length) +
      ' 字。',
    texts(ids),
    chapters,
    previous,
  )
  if (!r) return
  appendDraft(s, r, ids, chapters[0])
  reportGenerated([r])
}
async function regenerate(s: Section, line: ReviewLine) {
  if (!ready([s])) return
  // 已在其他保留句中用完配额时，重写仅允许复用这些补充来源。
  const other = unique(
    s.paragraphs.filter(retained).flatMap((p) =>
      nonempty(p)
        .filter((t) => t !== line)
        .flatMap((t) => t.ids),
    ),
  ).filter((id) => picked.value.includes(id) && !s.ids.includes(id))
  const pool =
    other.length >= s.limit
      ? picked.value.filter((id) => s.ids.includes(id) || other.includes(id))
      : picked.value
  const { ids, chapters, previous } = allocation([s], pool, plan.value, combine.value)
  const original = line.text
  const r = await cloud(
    'redraft',
    requirement() +
      '\n仅改写下面一句，保持原意。' +
      (s.mode === 'none' ? '无需引用。' : '事实和引述请标注准确依据，过渡或自主归纳可不引用。') +
      '\n原句：' +
      original,
    texts(ids),
    chapters,
    previous,
  )
  if (!r) return
  const next = unpack(r.paragraphs[0].sentences[0], ids, chapters[0])
  const sources = next.ids.map((id) => (s.ids.includes(id) ? '核心' : '补充') + ' · ' + label(id))
  if (!sources.length && s.mode !== 'none') sources.push('候选句未引用材料')
  try {
    await ElMessageBox.confirm(
      ['原句', original, '候选句', next.text, ...sources, ...(next.issues || [])].join('\n'),
      '核对替换内容',
      {
        confirmButtonText: '使用候选句',
        cancelButtonText: '保留原句',
        customClass: 'redraft-compare',
      },
    )
  } catch {
    return
  }
  if (line.text !== original || !s.paragraphs.some((p) => p.sentences.includes(line)))
    return ElMessage.warning('原句已变化，请重新核对')
  Object.assign(line, next)
}
async function create() {
  if (firstProblem.value !== -1) return locateIssues()
  const blocks: Block[] = []
  for (const s of plan.value) {
    if (!s.title.trim()) return ElMessage.warning('请补全章节标题')
    const i = chosen.value.sections.indexOf(s.title)
    blocks.push({ ...block('heading', s.title), heading_level: chosen.value.levels[i] || 1 })
    for (const p of s.paragraphs.filter(retained)) {
      const sentences = outputLines(s, p)
      const rich = draftContent(sentences)
      blocks.push(
        block('paragraph', sentences.map((s) => s.text).join(''), {
          rich,
          refs: inlineIds(rich),
          generated: true,
        }),
      )
    }
    if (!s.paragraphs.some(retained)) blocks.push(block('paragraph', '', { hint: s.hint }))
    for (let n = 0; n < chosen.value.images[i]; n++) blocks.push(block('image'))
  }
  const doc = await mutate('documents', 'POST', {
    title: title.value,
    blocks,
    layout: chosen.value.layout,
  })
  if (doc) {
    try {
      const saved = localStorage.getItem(draftId.value)
      if (saved && JSON.parse(saved).time === savedAt.value) localStorage.removeItem(draftId.value)
    } catch {
      ElMessage.warning('文档已创建，浏览器保留了原草稿')
    }
    dirty.value = false
    go('editor/' + doc.id)
  }
}
function togglePick(id: number) {
  if (picked.value.includes(id)) {
    if (drafts.value.some((p) => p.sentences.some((s) => s.ids.includes(id))))
      return ElMessage.warning('草稿正在引用此材料，请先在逐句核对中移除或更换引用')
    picked.value = picked.value.filter((x) => x !== id)
    plan.value.forEach((s) => (s.ids = s.ids.filter((x) => x !== id)))
  } else picked.value.push(id)
}
function fillQuestion() {
  question.value = '提交代码前应完成哪些测试？'
}
</script>
<template>
  <main class="main">
    <div class="heading">
      <h1>AI 写作助手</h1>
      <div class="segments">
        <button :class="{ chosen: mode === 'write' }" @click="mode = 'write'"><PenLine />选材成稿</button
        ><button :class="{ chosen: mode === 'ask' }" @click="mode = 'ask'">
          <MessagesSquare />知识库问答
        </button>
      </div>
    </div>
    <p v-if="!prefs.enabled" class="template-hint">
      AI 已关闭，仍可检索语料、手动编排大纲。<button class="link" @click="go('settings')">去设置</button>
    </p>
    <div v-if="mode === 'write'" class="draft-status panel actions wrap">
      <span :class="saveError ? 'warn-text' : 'ok-text'">{{
        saveError
          ? '本地空间不可用，草稿未保存'
          : savedAt
            ? '草稿已保存到本浏览器 · ' + new Date(savedAt).toLocaleTimeString()
            : '大纲与候选段落将自动保存在本浏览器'
      }}</span>
      <div class="spacer"></div>
      <select
        :value="draftId"
        aria-label="切换写作草稿"
        @focus="scan"
        @change="restoreDraft(($event.target as HTMLSelectElement).value)"
      >
        <option v-if="!savedAt" :value="draftId">当前新草稿</option>
        <option v-for="r in recent" :key="r.id" :value="r.id">
          {{ r.name }} · {{ new Date(r.time).toLocaleString() }}
        </option>
      </select>
      <button class="btn" @click="restoreDraft('')"><Plus />新草稿</button>
      <button class="icon" v-if="savedAt" title="删除当前草稿" @click="discardDraft"><Trash2 /></button>
      <button v-for="id in unavailable" :key="id" class="link" @click="togglePick(id)">
        旧版或已移除 · {{ label(id) }} ×
      </button>
    </div>
    <div class="authoring" v-if="mode === 'write'">
      <section class="panel source-basket">
        <div class="between">
          <h2>选择依据</h2>
          <span class="tag">{{ picked.length }} 条</span>
        </div>
        <label class="search"
          ><Search /><input type="search" v-model="q" placeholder="筛选语料或标签"
        /></label>
        <details v-if="similar.length" class="insights">
          <summary>与首条语料相近 · {{ similar.length }}</summary>
          <button
            v-for="r in similar"
            class="suggested"
            :key="r.e.id"
            @click="togglePick(r.e.current_version_id)"
          >
            <Plus />{{ r.e.title }}
          </button>
        </details>
        <label class="evidence" v-for="e in sources" :key="e.id"
          ><input
            type="checkbox"
            :checked="picked.includes(e.current_version_id)"
            @change="togglePick(e.current_version_id)"
          />
          <span
            >{{ e.title }}<small>{{ current(e).text }}</small></span
          ></label
        >
        <div v-if="!sources.length" class="empty">没有匹配的语料</div>
      </section>
      <section class="panel studio-form roomy">
        <div class="between">
          <h2><Sparkles />写作要求</h2>
          <small>{{ prefs.model }}</small>
        </div>
        <label
          >文档标题<input v-model="title" maxlength="200" placeholder="希望这篇文章讨论什么？"
        /></label>
        <div class="layout-grid">
          <label
            >写作模板<select v-model="choice" :disabled="!!plan.length">
              <option v-for="(t, i) in templates" :key="t.key" :value="i">{{ t.name }}</option>
            </select></label
          >
          <label
            >参考字数<input v-model.number="words" type="number" min="100" max="30000" step="100"
          /></label>
        </div>
        <div class="segments wrap">
          <button
            v-for="t in ['学术严谨', '简明扼要', '通俗易懂', '正式汇报']"
            :key="t"
            :class="{ chosen: tone === t }"
            @click="tone = t"
          >
            {{ t }}
          </button>
        </div>
        <label
          >详细要求<textarea
            v-model="needs"
            rows="3"
            maxlength="4000"
            placeholder="例如，对比不同观点，突出实验结果，指出尚无证据的部分。"
          ></textarea>
        </label>
        <small v-if="!plan.length && !picked.length"
          >只填文档标题也可以开始。没有选材时，新章节默认采用“无需引用”。</small
        >
        <div class="actions wrap" v-if="!plan.length">
          <button class="btn" @click="outline(false)">
            {{ picked.length ? '手动分配材料' : '手动创建大纲' }}</button
          ><button class="btn ai-btn" @click="outline(true)" :disabled="!prefs.enabled">
            <Sparkles />{{ picked.length ? '生成大纲与材料分配' : '生成大纲' }}
          </button>
        </div>
        <template v-else>
          <div class="actions wrap">
            <h2>核对大纲与出处</h2>
            <button
              v-if="emptySections.length"
              class="btn ai-btn"
              @click="draftAll"
              :disabled="!prefs.enabled"
            >
              <Sparkles />起草全部空白章节 · {{ emptySections.length }} 节
            </button>
          </div>
          <div class="scope-global">
            <div class="actions wrap">
              <strong>统一设置</strong>
              <select aria-label="全部章节引用范围" v-model="defaultMode">
                <option value="strict">严格引用</option>
                <option value="expand">智能扩展</option>
                <option value="none">无需引用</option>
              </select>
              <select v-if="defaultMode === 'expand'" v-model="defaultLimit" aria-label="统一补充上限">
                <option v-for="n in 5" :key="n" :value="n">每节最多 {{ n }} 条</option>
              </select>
              <button class="btn" @click="applyScope">应用到全部章节</button>
              <label class="check"><input type="checkbox" v-model="highlight" />标记补充引用</label>
            </div>
            <div class="context-switch">
              <label class="check"><input type="checkbox" v-model="combine" />结合前文</label>
              <small>{{
                combine
                  ? '起草和单句重写时，会发送前面章节中勾选保留的正文。批量按大纲顺序衔接。'
                  : '独立写作，不发送已有章节的正文。'
              }}</small>
            </div>
            <small>批量起草包含无需引用的空白章节。创建文档后会移除这份草稿。</small>
          </div>
          <section class="section-draft" v-for="(s, i) in plan" :key="i" :id="'scope-section-' + i">
            <div class="actions">
              <strong>{{ i + 1 }}</strong
              ><input v-model="s.title" aria-label="小节名称" maxlength="200" /><button
                class="icon"
                :disabled="!i"
                @click="move(i, -1)"
                title="上移"
              >
                <ArrowUp /></button
              ><button class="icon" :disabled="i === plan.length - 1" @click="move(i, 1)" title="下移">
                <ArrowDown /></button
              ><button class="icon" title="删除小节" @click="plan.splice(i, 1)"><Trash2 /></button>
            </div>
            <textarea v-model="s.hint" rows="2" maxlength="500" placeholder="该节写作要求"></textarea>
            <div v-if="s.mode !== 'none'" class="scope-materials">
              <strong>核心依据 · 已选 {{ s.ids.length }} / {{ picked.length }}</strong>
              <div class="actions wrap">
                <label class="check" v-for="id in picked" :key="id" :title="version(id).text">
                  <input type="checkbox" v-model="s.ids" :value="id" />{{ label(id) }}
                </label>
              </div>
            </div>
            <div class="scope-options">
              <div class="actions wrap">
                <strong>引用范围</strong>
                <div class="segments wrap">
                  <button
                    :aria-pressed="s.mode === 'strict'"
                    :class="{ chosen: s.mode === 'strict' }"
                    @click="s.mode = 'strict'"
                  >
                    严格引用
                  </button>
                  <button
                    :aria-pressed="s.mode === 'expand'"
                    :class="{ chosen: s.mode === 'expand' }"
                    @click="s.mode = 'expand'"
                  >
                    智能扩展
                  </button>
                  <button
                    :aria-pressed="s.mode === 'none'"
                    :class="{ chosen: s.mode === 'none' }"
                    @click="s.mode = 'none'"
                  >
                    无需引用
                  </button>
                </div>
                <select
                  v-if="s.mode === 'expand'"
                  v-model="s.limit"
                  :aria-label="'第 ' + (i + 1) + ' 节补充上限'"
                >
                  <option v-for="n in 5" :key="n" :value="n">最多补充 {{ n }} 条</option>
                </select>
              </div>
              <small v-if="s.mode === 'none'"
                >本节不分配参考材料，成稿不插入引用编号。适合总结、建议与展望。{{
                  s.paragraphs.some((p) => p.sentences.some((t) => t.ids.length))
                    ? '原有引用暂时隐藏，切回引用模式可恢复。'
                    : ''
                }}</small
              >
              <small v-else-if="!s.ids.length">请勾选核心依据，或切换到“无需引用”直接起草。</small>
              <small v-else-if="s.mode === 'strict'"
                >仅允许引用本节勾选的 {{ s.ids.length }} 条材料。</small
              >
              <details v-else-if="candidates(s, picked).length">
                <summary>
                  以核心依据为主，可从本次选材的其余
                  {{ candidates(s, picked).length }} 条中补充。查看候选
                </summary>
                <div v-for="id in candidates(s, picked)" :key="id">
                  {{ label(id) }} · {{ version(id).text }}
                </div>
              </details>
              <small v-else>所有材料均已作为核心依据。可取消勾选部分材料，作为补充候选。</small>
              <small v-if="s.mode !== 'none' && s.ids.length">
                数据、实验结果和引述应标明出处。过渡句和自主归纳可不引用，整节至少引用一条核心依据。
              </small>
            </div>
            <div class="actions wrap">
              <button class="link" @click="draft(s)" :disabled="!prefs.enabled || !readyForDraft(s)">
                <Sparkles />{{ s.paragraphs.length ? '再生成一版供比较' : '起草本节' }} ·
                {{ s.mode === 'none' ? '无需引用' : s.ids.length + ' 条核心依据' }}
              </button>
              <small v-if="combine && i > 0">{{
                priorCounts[i]
                  ? '结合前文 ' + priorCounts[i] + ' 节'
                  : '前面暂无保留正文，可先起草前面章节'
              }}</small>
              <small v-if="s.mode === 'expand' && s.ids.length"
                >另发送 {{ candidates(s, picked).length }} 条候选</small
              >
            </div>
            <div class="scope-report" v-if="s.paragraphs.length && s.mode !== 'none'">
              <strong>保留内容的引用统计</strong>
              <div class="actions wrap">
                <span class="core-label">核心 {{ reports[i].core.length }} / {{ s.ids.length }}</span>
                <span class="extra-label"
                  >补充 {{ reports[i].extra.length }}（AI 推荐 {{ reports[i].suggested.length }}）</span
                >
                <span>未用核心 {{ reports[i].unused.length }}</span>
                <span v-if="reports[i].unresolved">{{ reports[i].unresolved }} 句待核实</span>
              </div>
              <details>
                <summary>查看来源明细</summary>
                <p>已用核心 · {{ reports[i].core.map(label).join('、') || '无' }}</p>
                <p>补充依据 · {{ reports[i].extra.map(label).join('、') || '无' }}</p>
                <p>未用核心 · {{ reports[i].unused.map(label).join('、') || '无' }}</p>
              </details>
              <p v-if="reports[i].errors.length" class="review-alert">
                {{ reports[i].errors.join('。') }}。请核对后再创建文档。
              </p>
            </div>
            <DraftReview
              v-for="(p, j) in s.paragraphs"
              :key="j"
              :section="s"
              :paragraph="p"
              :picked="picked"
              :sources="draftSources"
              :highlight="highlight"
              @source="showSource"
              @remove="s.paragraphs.splice(j, 1)"
              @regenerate="regenerate(s, $event)"
            />
          </section>
          <details v-if="drafts.length && plan.some((s) => s.mode !== 'none')" class="scope-total">
            <summary>
              全文引用统计 · 已用 {{ allUsed.length }} 条 · 未用 {{ allUnused.length }} 条 ·
              {{ totalPending }} 句待核实
            </summary>
            <p>未使用的选材 · {{ allUnused.map(label).join('、') || '无' }}</p>
            <p>AI 推荐的补充依据 · {{ allSuggested.map(label).join('、') || '无' }}</p>
            <small
              >仅统计保留段落，同一版本在全文计一次。蓝色为核心，橙色为补充，标黄的句子需核实。</small
            >
          </details>
          <section v-if="draftSources.length" class="draft-sources">
            <h3>参考文献</h3>
            <small>点击句末编号核对原文。创建文档时，按保留内容的首次引用顺序编号。</small>
            <details v-for="(id, i) in draftSources" :key="id" :id="'draft-source-' + id">
              <summary>[{{ i + 1 }}] {{ label(id) }}</summary>
              <p>{{ version(id).text }}</p>
              <small>{{ version(id).citation }}</small>
            </details>
          </section>
          <div class="actions wrap">
            <button
              class="btn"
              @click="
                plan.push({
                  title: '',
                  hint: '',
                  ids: [...picked],
                  paragraphs: [],
                  ...newScope(),
                  mode: picked.length ? defaultMode : 'none',
                })
              "
            >
              <Plus />添加章节</button
            ><button class="btn" v-if="firstProblem !== -1" @click="locateIssues">
              核对第 {{ firstProblem + 1 }} 节
            </button>
            <button
              class="btn primary"
              @click="create"
              :disabled="busy || !title.trim() || firstProblem !== -1"
            >
              创建文档 · 保留 {{ count }} 段
            </button>
          </div></template
        >
      </section>
    </div>
    <section v-else class="panel roomy studio-form qa-panel">
      <h2><BookOpen />向自己的语料库提问</h2>
      <p>先在本地按关键词匹配相关语料，勾选要用于回答的版本，再确认发送。</p>
      <textarea v-model="question" maxlength="2000" rows="3" placeholder="输入你的问题"></textarea>
      <div class="actions">
        <button class="btn primary" :disabled="!question.trim()" @click="search">
          <Search />查找相关语料</button
        ><button class="link" @click="fillQuestion">试试示例问题</button>
      </div>
      <template v-if="(matches.length && ranked.length) || question.trim()">
        <label class="evidence" v-for="{ v } in matches" :key="v.id"
          ><input type="checkbox" v-model="ranked" :value="v.id" /><span
            >{{ label(v.id) }}<small>{{ v.text }}</small></span
          ></label
        >
        <small v-if="!matches.length">没有找到相关材料，请尝试其他关键词。</small></template
      >
      <div class="actions wrap" v-if="ranked.length">
        <button class="btn ai-btn" :disabled="!prefs.enabled" @click="ask">
          <Sparkles />基于 {{ ranked.length }} 条语料回答</button
        ><button class="link" @click="useForWriting">将材料加入选材成稿</button>
      </div>
      <div v-if="answer" class="template-hint">
        <h3>回答</h3>
        <p class="preserve">{{ answer.text }}</p>
        <div v-for="id in answer.ids" :key="id" class="draft-row">
          <button class="link" @click="inspect(version(id).entry_id)">{{ label(id) }}</button>
          <p>{{ version(id).text }}</p>
          <small>{{ version(id).citation }}</small
          ><button v-if="version(id).origin" class="link" @click="viewSource(version(id))">
            回到原文
          </button>
        </div>
      </div>
    </section>
  </main>
</template>
