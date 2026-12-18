<script setup lang="ts">
import { computed, nextTick, ref, shallowRef } from 'vue'
import { Check, ChevronDown, RefreshCw, Trash2, X } from 'lucide-vue-next'
import { entry, version } from './store'
import { prefs } from './cloud'
import { allowed, pending, type Draft, type ReviewLine, type Section } from './drafting'

const props = defineProps<{
  section: Section
  paragraph: Draft
  picked: number[]
  sources: number[]
  highlight: boolean
}>()
const emit = defineEmits<{ remove: []; regenerate: [ReviewLine]; source: [number] }>()
const label = (id: number) => entry(version(id).entry_id).title + ' · v' + version(id).version_no
const number = (id: number) => props.sources.indexOf(id) + 1
const extra = (id: number) => !props.section.ids.includes(id)
const valid = (id: number) => allowed(props.section, props.picked, id)
const lines = computed(() => props.paragraph.sentences)
const problems = computed(() => lines.value.map((t) => pending(props.section, t, props.picked)))
const current = shallowRef<ReviewLine>()
const active = computed(() => lines.value.find((t) => t === current.value))
const index = computed(() => (active.value ? lines.value.indexOf(active.value) : -1))
const panel = ref<HTMLElement>()
const replace = ref(0)
const options = computed(() => props.picked.filter((id) => valid(id) && !active.value?.ids.includes(id)))
const canConfirm = computed(() => active.value?.ids.length && active.value.ids.every(valid))
async function select(line?: ReviewLine) {
  current.value = line
  replace.value = 0
  if (line) {
    await nextTick()
    panel.value?.scrollIntoView({ block: 'nearest' })
  }
}
function toggle() {
  if (active.value) return select()
  const first = problems.value.findIndex((items) => items.length)
  select(lines.value[Math.max(0, first)])
}
function remove(id: number) {
  const line = active.value!
  line.ids = line.ids.filter((n) => n !== id)
  line.accepted = line.accepted?.filter((n) => n !== id)
  line.suggested = line.suggested?.filter((n) => n !== id)
  if (line.reasons) delete line.reasons[id]
  replace.value = 0
}
function add(event: Event) {
  const el = event.target as HTMLSelectElement
  const n = Number(el.value)
  el.value = ''
  const line = active.value!
  if (!options.value.includes(n)) return
  const pos = line.ids.indexOf(replace.value)
  if (pos >= 0) remove(replace.value)
  line.ids.splice(pos < 0 ? line.ids.length : pos, 0, n)
  if (extra(n)) {
    line.reasons = { ...line.reasons, [n]: '由你手动选择的补充依据' }
    accept(n)
  }
}
function accept(id: number) {
  const line = active.value!
  if (!line.accepted?.includes(id)) line.accepted = [...(line.accepted || []), id]
}
function confirm() {
  if (!canConfirm.value) return
  const line = active.value!
  line.accepted = line.ids.filter(extra)
  line.issues = []
}
</script>
<template>
  <div class="draft-row" :class="{ 'has-questions': paragraph.keep && problems.some((p) => p.length) }">
    <div class="between">
      <label class="check"><input type="checkbox" v-model="paragraph.keep" />保留此段</label>
      <button class="icon" title="删除段落" @click="emit('remove')"><Trash2 /></button>
    </div>
    <p class="draft-preview">
      <template v-for="(line, i) in lines" :key="i"
        ><template v-if="line.text.trim()"
          ><button
            v-if="problems[i].length"
            class="flagged-sentence"
            title="点击核实此句"
            @click="select(line)"
          >
            {{ line.text }}</button
          ><template v-else>{{ line.text }}</template
          ><button
            v-for="id in section.mode === 'none' ? [] : line.ids"
            :key="id"
            class="citation-link"
            :class="{
              'extra-marker': extra(id) && (highlight || !line.accepted?.includes(id)),
              'invalid-marker': !valid(id),
            }"
            :title="(extra(id) ? '核对补充引用' : '查看核心依据') + ' · ' + label(id)"
            @click="extra(id) || !valid(id) ? select(line) : emit('source', id)"
          >
            [{{ number(id) }}]
          </button></template
        ></template
      >
    </p>
    <div class="actions wrap">
      <button class="link" :aria-expanded="!!active" @click="toggle">
        <ChevronDown />{{ active ? '收起核对' : '逐句编辑与核对' }} · {{ lines.length }} 句
      </button>
      <button
        class="review-count"
        v-if="problems.some((p) => p.length)"
        @click="select(lines[problems.findIndex((p) => p.length)])"
      >
        {{ problems.filter((p) => p.length).length }} 句待核实
      </button>
    </div>
    <section class="line-panel" v-if="active" ref="panel">
      <div class="actions wrap">
        <button
          v-for="(line, i) in lines"
          :key="i"
          class="line-tab"
          :class="{ selected: line === active, attention: problems[i].length }"
          @click="select(line)"
        >
          第 {{ i + 1 }} 句{{ problems[i].length ? ' · 待核实' : '' }}
        </button>
      </div>
      <textarea
        v-model="active.text"
        :aria-label="'编辑第 ' + (index + 1) + ' 句'"
        rows="3"
        placeholder="清空此句可从成稿中移除"
      ></textarea>
      <p v-if="problems[index]?.length" class="review-alert">{{ problems[index].join('。') }}。</p>
      <small v-else-if="section.mode !== 'none' && !active.ids.length && active.text.trim()">
        本句未引用，可直接保留。如涉及具体数据或他人观点，建议补充出处。
      </small>
      <article
        v-for="id in section.mode === 'none' ? [] : active.ids"
        :key="id"
        class="review-evidence"
        :class="{ additional: extra(id) }"
      >
        <div class="actions wrap">
          <b>[{{ number(id) }}] {{ label(id) }}</b>
          <small :class="extra(id) ? 'extra-label' : 'core-label'">{{
            !valid(id)
              ? '超出范围'
              : extra(id)
                ? active.accepted?.includes(id)
                  ? '补充 · 已接受'
                  : '补充 · 待确认'
                : '核心依据'
          }}</small>
        </div>
        <p>{{ version(id).text }}</p>
        <small>{{ version(id).citation }}</small>
        <p v-if="extra(id) && valid(id)" class="extra-label">
          {{ active.reasons?.[id] || '模型未提供补充说明，请对照原文核实。' }}
        </p>
        <div class="actions wrap">
          <button
            v-if="extra(id) && valid(id) && !active.accepted?.includes(id)"
            class="link"
            @click="accept(id)"
          >
            <Check />接受引用
          </button>
          <button v-if="options.length" class="link" @click="replace = replace === id ? 0 : id">
            {{ replace === id ? '取消更换' : '更换依据' }}
          </button>
          <button class="link" @click="remove(id)"><X />移除引用</button>
        </div>
      </article>
      <select
        v-if="options.length"
        :aria-label="replace ? '更换依据' : '添加依据'"
        :value="''"
        @change="add"
      >
        <option value="">
          {{ replace ? '选择替代 [' + number(replace) + '] 的依据' : '＋ 为本句添加依据' }}
        </option>
        <option v-for="id in options" :key="id" :value="id">
          {{ extra(id) ? '补充' : '核心' }} · {{ label(id) }}
        </option>
      </select>
      <div class="actions wrap">
        <button
          class="btn ai-btn"
          :disabled="
            !prefs.enabled || (section.mode !== 'none' && !section.ids.length) || !active.text.trim()
          "
          @click="emit('regenerate', active)"
        >
          <RefreshCw />重新生成此句
        </button>
        <div class="spacer"></div>
        <button
          v-if="
            section.mode !== 'none' &&
            (active.issues?.length ||
              active.ids.some((id) => extra(id) && !active?.accepted?.includes(id)))
          "
          class="btn primary"
          :disabled="!canConfirm"
          @click="confirm"
        >
          确认本句依据
        </button>
        <button v-else class="btn" @click="select()">完成编辑</button>
      </div>
    </section>
  </div>
</template>
