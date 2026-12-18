<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Cpu, Cloud, ShieldCheck, HardDrive } from 'lucide-vue-next'
import { request, report } from './store'
import { prefs, cloud } from './cloud'
const config = ref<{ configured: boolean; models: string[]; provider: string; region: string }>(),
  result = ref('')
onMounted(async () => {
  try {
    config.value = await request('ai/status')
  } catch (e) {
    report(e)
  }
})
async function check() {
  result.value = ''
  const ans = await cloud('test', '仅返回中文连接成功消息。')
  if (ans) result.value = '连接成功 · ' + prefs.model
}
</script>
<template>
  <main class="main">
    <div class="heading">
      <h1>系统设置</h1>
      <small>偏好自动保存在当前浏览器</small>
    </div>
    <div class="studio-split">
      <section class="panel studio-form roomy">
        <h2><Cpu />模型与写作偏好</h2>
        <label class="toggle-line"
          >启用 AI 写作辅助<input type="checkbox" v-model="prefs.enabled"
        /></label>
        <div class="cloud-status">
          <Cloud />
          <div>
            <strong>阿里云百炼 · {{ config?.region }}</strong
            ><small>{{
              config?.configured
                ? '后端已配置密钥，点击测试验证实际生成'
                : '后端未配置 TRACE_AI_KEY，启动时可输入密钥'
            }}</small>
          </div>
        </div>
        <label
          >默认模型<select v-model="prefs.model" @change="result = ''">
            <option v-for="m in config?.models" :key="m">{{ m }}</option>
          </select></label
        >
        <div class="pair">
          <label
            >默认语气<select v-model="prefs.tone">
              <option v-for="s in ['学术严谨', '简明扼要', '通俗易懂', '正式汇报']" :key="s">
                {{ s }}
              </option>
            </select></label
          >
          <label
            >每次最大输出 Token<select v-model="prefs.tokens">
              <option v-for="n in [512, 1024, 2048, 4096, 8192]" :value="n" :key="n">{{ n }}</option>
            </select></label
          >
        </div>
        <div class="actions">
          <button class="btn primary" @click="check" :disabled="!prefs.enabled || !config?.configured">
            测试连接</button
          ><span class="ok-text">{{ result }}</span>
        </div>
      </section>
      <div class="studio-stack">
        <section class="panel roomy studio-form">
          <h2><HardDrive />本地编辑与用量</h2>
          <label class="toggle-line"
            >停止输入后自动保存文档<input type="checkbox" v-model="prefs.auto"
          /></label>
          <div class="usage-count">
            <strong>{{ prefs.spent.toLocaleString() }}</strong> Token
            <span>成功 {{ prefs.runs }} 次</span>
          </div>
          <small>仅统计当前浏览器收到的成功响应，实际费用以百炼账单为准。</small>
        </section>
        <section class="panel roomy studio-form">
          <h2><ShieldCheck />资料发送范围</h2>
          <p>
            原件、笔记和文档保留在本机。每次调用前可查看待发送的要求和文字，确认后由本机后端发往百炼。密钥不进入网页。
          </p>
          <p>关闭 AI 后仍可手工建模板、引用语料、保存和导出文档。</p>
        </section>
      </div>
    </div>
  </main>
</template>
