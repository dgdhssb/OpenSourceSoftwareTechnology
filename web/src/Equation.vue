<script setup lang="ts">
import { computed } from 'vue'
import katex from 'katex'
import 'katex/dist/katex.min.css'
const props = defineProps<{ value: string }>()
const output = computed(() => {
  try {
    return katex.renderToString(props.value, {
      displayMode: true,
      trust: false,
      throwOnError: true,
      maxExpand: 300,
      maxSize: 20,
    })
  } catch {
    return ''
  }
})
</script>
<template>
  <div v-if="output && value" class="equation" v-html="output"></div>
  <small v-else>{{ value ? '公式暂时无法解析，请检查 LaTeX' : '输入 LaTeX 后在这里预览' }}</small>
</template>
