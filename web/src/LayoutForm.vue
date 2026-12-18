<script setup lang="ts">
import type { Layout } from './store'
import { fonts } from './writing'
defineProps<{ layout: Layout }>()
</script>
<template>
  <div class="layout-grid">
    <label
      >参考文献格式<select v-model="layout.refStyle">
        <option value="trace">溯文完整溯源</option>
        <option value="gb">GB/T 7714（顺序编码）</option>
        <option value="apa">APA 著录（保留编号）</option>
        <option value="ieee">IEEE</option>
        <option value="custom">自定义</option>
      </select></label
    >
    <label v-if="layout.refStyle === 'custom'" style="grid-column: 1/-1"
      >著录模板<input v-model="layout.refPattern" maxlength="400" /><small
        >可用 {作者} {标题} {位置} {年份} {期刊} {卷} {期} {页码} {出版社} {出版地} {链接} {访问日期}
        {DOI}</small
      ></label
    >
    <label
      >正文字体<select v-model="layout.font">
        <option v-for="f in fonts" :key="f">{{ f }}</option>
      </select></label
    >
    <label
      >正文字号（磅）<input v-model.number="layout.size" type="number" min="5" max="96" step=".5"
    /></label>
    <label
      >标题字体<select v-model="layout.heading">
        <option v-for="f in fonts" :key="f">{{ f }}</option>
      </select></label
    >
    <label
      >一级标题（磅）<input v-model.number="layout.headingSize" type="number" min="5" max="96" step=".5"
    /></label>
    <label
      >行距倍数<input v-model.number="layout.line" type="number" min="1" max="3" step=".01"
    /></label>
    <label>首行缩进（字）<input v-model.number="layout.indent" type="number" min="0" max="8" /></label>
    <label
      >纸张<select v-model="layout.paper">
        <option>A4</option>
        <option>A5</option>
        <option>Letter</option>
      </select></label
    >
    <label>页边距（毫米）<input v-model.number="layout.margin" type="number" min="10" max="45" /></label>
    <label>页眉<input v-model="layout.header" maxlength="120" placeholder="可选" /></label>
    <label>页脚<input v-model="layout.footer" maxlength="120" placeholder="可选" /></label>
    <label class="inline-check"><input type="checkbox" v-model="layout.pages" />页脚显示页码</label>
  </div>
</template>
