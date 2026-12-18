<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDialog } from 'element-plus'
import type { JSONContent } from '@tiptap/core'
import { entry, version, references, type Block } from './store'
import { reviewSentences, reviewedContent, inlineIds } from './citations'

const props = defineProps<{ block: Block; numbers: Map<number, number> }>()
const emit = defineEmits<{ apply: [JSONContent]; close: [] }>()
const open = ref(true)
const groups = ref(reviewSentences(props.block))
const lines = computed(() => groups.value.flat().filter((line) => line.text.trim() || line.ids.length))
const ids = [...references(props.block)]
const missing = computed(() => ids.filter((id) => !lines.value.some((line) => line.ids.includes(id))))
const number = (id: number) => '[' + props.numbers.get(id) + ']'
const title = (id: number) => entry(version(id).entry_id).title
const legacy = !props.block.meta?.rich || !inlineIds(props.block.meta.rich).length
const numbersIn = (s: string) =>
  new Set(s.replace(/(?<=\d)[,，](?=\d{3}\b)/g, '').match(/\d+(?:\.\d+)?%?/g))
const candidates = ids.map((id) => ({ id, values: numbersIn(version(id).text) }))
function suggest() {
  // 仅提示在备选来源中唯一出现的完整数字，不按材料顺序猜测，也不替作者确认。
  for (const line of lines.value) {
    for (const n of numbersIn(line.text)) {
      if (n.length < 3) continue
      const hits = candidates.filter((c) => c.values.has(n))
      if (hits.length === 1 && !line.ids.includes(hits[0].id)) line.ids.push(hits[0].id)
    }
  }
}
function apply() {
  emit('apply', reviewedContent(groups.value))
  open.value = false
}
</script>
<template>
  <ElDialog
    v-model="open"
    title="逐句标注引用"
    width="min(750px,94vw)"
    top="5vh"
    @closed="emit('close')"
  >
    <div class="sentence-review">
      <p>
        {{
          legacy ? '旧稿只记录了整段来源。' : ''
        }}为每句勾选支持它的原文，可多选。无须引用的句子可留空。
      </p>
      <details>
        <summary>核对本段的 {{ ids.length }} 条原文</summary>
        <div v-for="id in ids" :key="id" class="review-source">
          <strong>{{ number(id) }} {{ title(id) }}</strong>
          <p>{{ version(id).text }}</p>
          <small>{{ version(id).citation }}</small>
        </div>
      </details>
      <div v-if="legacy" class="actions wrap">
        <button class="link" @click="suggest">按数字匹配来源</button>
        <small>仅根据原文中唯一匹配的数字预选，请逐句核实。</small>
      </div>
      <div class="review-line" v-for="(line, i) in lines" :key="i">
        <p>{{ line.text || '独立引用标记' }}</p>
        <div class="actions wrap">
          <label v-for="id in ids" :key="id" class="check" :title="version(id).text">
            <input type="checkbox" v-model="line.ids" :value="id" />
            {{ number(id) }} {{ title(id) }}
          </label>
        </div>
      </div>
    </div>
    <template #footer>
      <div class="actions wrap">
        <small v-if="missing.length">请先为 {{ missing.map(number).join(' ') }} 指定引用位置。</small>
        <small v-else>应用后按首次引用顺序自动编号。</small>
        <div class="spacer"></div>
        <button class="btn" @click="open = false">取消</button>
        <button class="btn primary" :disabled="!!missing.length" @click="apply">应用标注</button>
      </div>
    </template>
  </ElDialog>
</template>
