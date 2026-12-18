<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElDialog, ElMessage } from 'element-plus'
import { CloudUpload } from 'lucide-vue-next'
import { job, tasks, prefs, finish } from './cloud'
const sending = ref(false),
  error = ref('')
let controller: AbortController | undefined
watch(job, () => {
  controller?.abort()
  error.value = ''
  sending.value = false
})
async function send() {
  const j = job.value
  if (!j || sending.value) return
  sending.value = true
  error.value = ''
  controller = new AbortController()
  try {
    const response = await fetch('/api/ai/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        // Chart annotation is a constrained, source-cited question. The chart
        // validates the returned text against the selected occurrences locally.
        action: j.action === 'extract' ? 'ask' : j.action,
        chapters: j.chapters,
        previous: j.previous,
        sources: j.sources,
        instruction: j.instruction,
        tokens: prefs.tokens,
        model: prefs.model,
        approved: true,
      }),
      signal: controller.signal,
    })
    const data = await response.json()
    if (j !== job.value) return
    if (!response.ok) {
      error.value = data.detail || '请求失败'
      return
    }
    prefs.spent += data.tokens || 0
    prefs.runs++
    ElMessage.success('已生成 · 本次 ' + data.tokens + ' Token')
    finish(data.result)
  } catch {
    if (j === job.value) error.value = '无法连接服务，请稍后再试'
  } finally {
    if (j === job.value) sending.value = false
  }
}
</script>
<template>
  <ElDialog
    :model-value="!!job"
    width="min(570px,95vw)"
    title="确认发送给阿里云百炼"
    align-center
    append-to-body
    :close-on-click-modal="false"
    @close="finish()"
  >
    <div v-if="job" class="studio-form">
      <h3>
        <CloudUpload />{{ tasks[job.action] }} <small>{{ prefs.model }}</small>
      </h3>
      <p>请核对以下发送内容，移除隐私信息。调用模型可能产生费用。</p>
      <div class="send-preview">
        <strong>要求</strong>
        <p>{{ job.instruction }}</p>
        <div v-for="(s, i) in job.chapters" :key="'chapter-' + i">
          <strong
            >第 {{ s.position }} 节 · {{ s.title }} ·
            {{ s.mode === 'none' ? '无需引用' : s.mode === 'expand' ? '智能扩展' : '严格引用' }}</strong
          >
          <p v-if="s.mode === 'none'">按写作要求起草，不为本节分配文献或插入引用编号。</p>
          <p v-else>
            核心材料 {{ s.refs.join('、') }} <br /><span v-if="s.extra.length" class="extra-label"
              >补充候选 {{ s.extra.join('、') }} · 最多引用 {{ s.limit }} 条</span
            >
            <span v-else>仅限本节核心材料</span>
          </p>
          <p v-if="s.hint">{{ s.hint }}</p>
        </div>
        <template v-if="job.previous?.length">
          <strong>随请求发送的前文 · {{ job.previous.length }} 节</strong>
          <div v-for="p in job.previous" :key="'previous-' + p.position" class="previous-preview">
            <b>第 {{ p.position }} 节 · {{ p.title || '未命名' }}</b>
            <span v-if="p.pending" class="extra-label"> · 含待核实内容</span>
            <p>{{ p.text }}</p>
          </div>
        </template>
        <p v-if="job.previous && job.chapters.length > 1">
          按大纲顺序起草，每节可结合已写好的前文和同批次中较早章节的内容。
        </p>
        <div v-for="(s, i) in job.sources" :key="i">
          <strong>材料 {{ i + 1 }}</strong>
          <span v-if="job.chapters.length === 1">
            · {{ job.chapters[0].refs.includes(i + 1) ? '核心依据' : '补充候选' }}</span
          >
          <p>{{ s }}</p>
        </div>
      </div>
      <small v-if="job.chapters.some((c) => c.extra.length)"
        >本次会发送上方列出的所有补充候选，引用上限只限制实际使用的条数。</small
      >
      <p v-if="error" class="warn-text">{{ error }}</p>
      <div class="actions">
        <small
          >{{ job.sources.length }} 条材料 · {{ job.previous?.length || 0 }} 节前文 · 共
          {{
            job.instruction.length +
            (job.previous?.reduce((n, p) => n + p.title.length + p.text.length, 0) || 0) +
            job.sources.join('').length +
            job.chapters.reduce((n, c) => n + c.title.length + c.hint.length, 0)
          }}
          字</small
        ><span class="spacer"></span
        ><button class="btn" @click="finish()">{{ sending ? '停止等待' : '取消' }}</button
        ><button class="btn primary" :disabled="sending" @click="send">
          {{ sending ? '正在生成…' : '确认发送' }}
        </button>
      </div>
      <small v-if="sending">停止等待后结果会被丢弃，已提交的请求可能仍会计费。</small>
    </div>
  </ElDialog>
</template>
