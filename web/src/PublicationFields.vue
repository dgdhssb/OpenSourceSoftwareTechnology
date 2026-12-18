<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { Source, Publication } from './store'
const props = defineProps<{ fields: Source & { publication: Publication } }>()
const records = ref<Partial<Source>[]>([])
const fieldsList = [
  ['year', '出版年'],
  ['journal', '期刊或会议'],
  ['volume', '卷'],
  ['issue', '期'],
  ['pages', '页码范围'],
  ['publisher', '出版机构'],
  ['place', '出版地'],
  ['doi', 'DOI'],
  ['accessed', '访问日期'],
] as const
async function read(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  if (!f) return
  input.value = ''
  records.value = []
  try {
    if (f.size > 2_000_000) throw Error()
    const { readRecords } = await import('./biblio')
    records.value = readRecords(await f.text())
    if (!records.value.length) throw Error()
  } catch {
    ElMessage.error('未找到题录，请使用 2 MB 以内的 UTF-8 BibTeX 或 RIS 文件')
  }
}
function fill(e: Event) {
  const idx = (e.target as HTMLSelectElement).value
  if (idx === '') return
  const r = records.value[Number(idx)]
  Object.assign(props.fields, { ...r, source_ref: r.source_ref || props.fields.source_ref })
}
</script>
<template>
  <details class="publication">
    <summary>文献著录信息 · 导入 BibTeX / RIS</summary>
    <small>从文件选择一条题录填入来源，保留摘录正文与位置。多位作者用分号隔开。</small>
    <input type="file" accept=".bib,.bibtex,.ris" aria-label="导入题录" @change="read" />
    <select v-if="records.length" aria-label="选择题录" @change="fill">
      <option value="">选择题录以填入表单</option>
      <option v-for="(r, i) in records" :key="i" :value="i">{{ r.source_title }}</option>
    </select>
    <div class="layout-grid">
      <label
        >类型<select v-model="fields.publication.kind">
          <option
            v-for="(label, key) in {
              auto: '自动识别',
              journal: '期刊',
              report: '报告',
              book: '图书',
              web: '网页',
              conference: '会议',
              thesis: '学位论文',
            }"
            :key="key"
            :value="key"
          >
            {{ label }}
          </option>
        </select></label
      >
      <label v-for="[key, label] in fieldsList" :key="key"
        >{{ label
        }}<input
          v-model.trim="fields.publication[key]"
          :type="key === 'accessed' ? 'date' : 'text'"
          :maxlength="key === 'year' ? 4 : 250"
          :pattern="key === 'year' ? '[0-9]{4}' : undefined"
      /></label>
    </div>
  </details>
</template>
