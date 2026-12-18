<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDialog, ElMessage } from 'element-plus'
import { ShieldCheck, Sparkles, LocateFixed } from 'lucide-vue-next'
import { type Block, version, entry } from './store'
import { cloud, prefs } from './cloud'
import { claims, inspectClaim, type Finding, type Claim } from './evidence'
const props = defineProps<{ blocks: Block[]; numbers: Map<number, number> }>()
const emit = defineEmits<{ close: []; locate: [Claim]; replace: [Claim, string] }>()
const open = ref(true),
  mode = ref('issues'),
  section = ref(-1),
  waiting = ref(false)
const items = claims(props.blocks).map((line) => ({ line, findings: inspectClaim(line) }))
const results = ref(new Map<number, Finding>())
const finished = ref(new Set<number>())
const rows = computed(() =>
  items
    .map((r, index) => ({
      ...r,
      index,
      flags: [...r.findings, ...(results.value.has(index) ? [results.value.get(index)!] : [])],
    }))
    .filter((r) => section.value < 0 || r.line.block === section.value),
)
const issues = computed(() => rows.value.filter((r) => r.flags.length))
const displayed = computed(() => (mode.value === 'issues' ? issues.value : rows.value))
const eligible = computed(() => rows.value.filter((r) => !r.line.legacy))
const batch = computed(() => {
  const list = []
  let length = 0
  for (const r of eligible.value) {
    if (finished.value.has(r.index)) continue
    const size = prompt(r.line).length
    if (size > 60000) continue
    if (list.length === 60 || length + size > 60000) break
    length += size
    list.push(r)
  }
  return list
})
function prompt(line: Claim) {
  return (
    '待核句：' +
    line.text +
    '\n' +
    (line.ids.map((id, i) => '依据 ' + (i + 1) + '：' + version(id).text).join('\n') || '无引用依据')
  )
}
async function check(group: typeof rows.value) {
  if (!group.length || waiting.value) return
  waiting.value = true
  try {
    const res = await cloud(
      'fact',
      '仅依据每个待核句附带的材料检查。尤其复核数值、增长率和证据是否足以支撑结论。',
      group.map((r) => prompt(r.line)),
    )
    if (!res) return
    for (const r of group) {
      results.value.delete(r.index)
      finished.value.add(r.index)
    }
    for (const item of res.issues)
      results.value.set(group[item.id - 1].index, {
        topic: 'AI 复核',
        reason: item.reason,
        suggestion: item.suggestion,
      })
    ElMessage.success('AI 已复核 ' + group.length + ' 句，提示 ' + res.issues.length + ' 处疑点')
  } finally {
    waiting.value = false
  }
}
</script>
<template>
  <ElDialog v-model="open" title="事实核查" width="min(880px,96vw)" top="4vh" @closed="emit('close')">
    <div class="evidence-tools actions wrap">
      <div class="segments">
        <button :class="{ chosen: mode === 'issues' }" @click="mode = 'issues'">
          待核对 {{ issues.length }}</button
        ><button :class="{ chosen: mode === 'all' }" @click="mode = 'all'">
          全部 {{ rows.length }} 句
        </button>
      </div>
      <select v-model="section" aria-label="核查段落">
        <option :value="-1">全部正文</option>
        <option v-for="i in new Set(items.map((r) => r.line.block))" :key="i" :value="i">
          第 {{ i + 1 }} 块 · {{ blocks[i].content.slice(0, 12) }}
        </option>
      </select>
      <div class="spacer"></div>
      <button
        v-if="prefs.enabled"
        class="btn ai-btn"
        :disabled="!batch.length || waiting"
        @click="check(batch)"
      >
        <Sparkles />{{ batch.length ? 'AI 复核 ' + batch.length + ' 句' : '暂无可批量复核的句子' }}
      </button>
    </div>
    <p class="muted-note">
      本地比对数字、计算和措辞，只提示疑点。AI 复核经确认后发送所选句子和对应摘录。旧段落请先逐句标注。
    </p>
    <div class="fact-scroll">
      <article class="fact-item" v-for="{ line, flags, index } in displayed" :key="index">
        <div class="actions wrap">
          <small>第 {{ line.block + 1 }} 块 · 第 {{ line.seq }} 句</small
          ><span v-if="finished.has(index)" class="ok-text">AI 已核查</span>
          <div class="spacer"></div>
          <button
            v-if="prefs.enabled && !line.legacy"
            class="link"
            :disabled="waiting"
            @click="check([rows.find((r) => r.index === index)!])"
          >
            AI 复核此句
          </button>
          <button class="link" @click="emit('locate', line)"><LocateFixed />定位原句</button>
        </div>
        <p>{{ line.text }}</p>
        <div v-for="(flag, i) in flags" :key="i" class="fact-reason">
          <strong>{{ flag.topic }}</strong
          >　{{ flag.reason }}
          <div v-if="flag.suggestion" class="fix">
            <p>建议改为「{{ flag.suggestion }}」</p>
            <button class="link" @click="emit('replace', line, flag.suggestion)">采纳并定位</button>
          </div>
        </div>
        <details v-if="line.ids.length">
          <summary>核对 {{ line.ids.length }} 条依据</summary>
          <p v-for="id in line.ids" :key="id">
            <b>[{{ numbers.get(id) }}] {{ entry(version(id).entry_id).title }}</b
            >　{{ version(id).text }}<br />
            <small>{{ version(id).citation }}</small>
            <small v-if="entry(version(id).entry_id).current_version_id !== id">
              · 已有新版，请核对所引版本</small
            >
          </p>
        </details>
      </article>
      <div v-if="!displayed.length" class="empty">
        <ShieldCheck />{{
          items.length ? '暂未发现规则可识别的疑点，仍需人工核实。' : '添加正文后可逐句核对。'
        }}
      </div>
    </div>
  </ElDialog>
</template>
