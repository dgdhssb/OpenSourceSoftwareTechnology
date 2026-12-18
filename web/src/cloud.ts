import { reactive, shallowRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { route } from './store'
import type { Chapter, Previous } from './drafting'
const configKey = 'trace-preferences-v1'
export const prefs = reactive({
  enabled: true,
  model: 'qwen3.8-flash',
  tokens: 2048,
  tone: '学术严谨',
  spent: 0,
  runs: 0,
  auto: true,
  ...JSON.parse(localStorage.getItem(configKey) || '{}'),
}) as {
  enabled: boolean
  model: string
  tokens: number
  tone: string
  spent: number
  runs: number
  auto: boolean
}
watch(prefs, () => localStorage.setItem(configKey, JSON.stringify(prefs)))
export const tasks = {
  fact: '按句核查事实与依据',
  analysis: '解读图表',
  extract: '标注图表数据',
  test: '测试连接',
  template: '生成模板',
  plan: '拟定写作大纲',
  manuscript: '起草全部空白章节',
  draft: '起草本节',
  redraft: '重新生成此句',
  ask: '知识库问答',
  tags: '推荐标签',
  read: '阅读摘要与摘录',
  rewrite: '辅助改写',
  review: '检查内容与依据',
}
export type Job = {
  previous?: Previous[]
  chapters: Chapter[]
  action: keyof typeof tasks
  instruction: string
  sources: string[]
  resolve: (data: any) => void
}
export const job = shallowRef<Job>()
export function cloud(
  action: Job['action'],
  instruction: string,
  sources: string[] = [],
  chapters: Chapter[] = [],
  previous?: Previous[],
): Promise<any> {
  if (!prefs.enabled) {
    ElMessage.warning('AI 已关闭，可在系统设置中启用')
    return Promise.resolve(null)
  }
  const priorSize = previous?.reduce((n, p) => n + p.text.length + p.title.length, 0) || 0
  if (priorSize && priorSize + sources.join('').length > 60000) {
    ElMessage.warning('前文和材料合计超过 6 万字，请减少选材或关闭“结合前文”')
    return Promise.resolve(null)
  }
  if (sources.length > 60 || sources.join('').length > 60000 || instruction.length > 12000) {
    ElMessage.warning('单次最多选择 60 条、共 6 万字材料，要求不超过 1.2 万字')
    return Promise.resolve(null)
  }
  if (job.value) return Promise.resolve(null)
  return new Promise((resolve) => {
    job.value = { action, chapters, previous, instruction, sources: [...sources], resolve }
  })
}
export function finish(data: any = null) {
  job.value?.resolve(data)
  job.value = undefined
}
watch(route, () => finish())
export const writingSeed = shallowRef<{ ids: number[]; key: string; name: string }>()
export function score(q: string, s: string) {
  const tokens = (q.toLowerCase().match(/[a-z0-9]+|[\u3400-\u9fff]+/g) || []).flatMap((t) =>
    /^[a-z0-9]/.test(t) || t.length < 2
      ? [t]
      : Array.from({ length: t.length - 1 }, (_, i) => t.slice(i, i + 2)),
  )
  const lower = s.toLowerCase()
  return [...new Set(tokens)].reduce((n, t) => n + (lower.includes(t) ? 1 : 0), 0)
}
