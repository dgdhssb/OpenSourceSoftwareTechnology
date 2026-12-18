<script setup lang="ts">
import { computed, ref } from 'vue'
import { Folders, Files, FileText, Quote, ChevronRight, LibraryBig } from 'lucide-vue-next'
import { groups, entries, docs, quotes, color, go } from './store'
import DocList from './DocList.vue'

const stats = computed(() => [
  { title: '语料库', count: groups.value.length, icon: Folders, path: 'library' },
  { title: '语料总数', count: entries.value.length, icon: Files, path: 'library' },
  { title: '文档总数', count: docs.value.length, icon: FileText, path: 'docs' },
  {
    title: '引用次数',
    count: docs.value.reduce((n, d) => n + quotes(d).length, 0),
    icon: Quote,
    path: 'trace',
  },
])
const slices = computed(() => {
  let start = 0
  return groups.value.map((g) => {
    const count = entries.value.filter((e) => e.collection_id === g.id).length
    const length = (count / Math.max(entries.value.length, 1)) * 100
    const data = { g, count, length, start }
    start += length
    return data
  })
})
const hover = ref(0)
const pointed = computed(() => slices.value.find((s) => s.g.id === hover.value))
</script>
<template>
  <section class="metrics">
    <div class="stats">
      <button
        v-for="(s, i) in stats"
        :key="s.title"
        @click="go(s.path)"
        :style="{ '--tone': color([1, 3, 2, 4][i]) }"
      >
        <span
          ><i><component :is="s.icon" /></i>{{ s.title }}</span
        ><strong>{{ s.count }}</strong>
      </button>
    </div>
    <img class="illustration" src="/pages.svg" alt="" />
  </section>
  <div class="overview">
    <section class="panel recent">
      <div class="panel-title">
        <h2>最近文档</h2>
        <button class="more" @click="go('docs')">查看全部<ChevronRight /></button>
      </div>
      <DocList :items="docs.slice(0, 5)" mini />
    </section>
    <section class="panel dist">
      <div class="panel-title">
        <h2>语料分布</h2>
        <button class="icon" title="管理语料库" @click="go('library')"><LibraryBig /></button>
      </div>
      <div class="chart-wrap">
        <div class="donut">
          <svg viewBox="0 0 140 140">
            <circle
              v-if="!entries.length"
              cx="70"
              cy="70"
              r="55"
              fill="none"
              stroke="#edf1f9"
              stroke-width="17"
            />
            <circle
              v-for="s in slices"
              :key="s.g.id"
              cx="70"
              cy="70"
              r="55"
              pathLength="100"
              transform="rotate(-90 70 70)"
              fill="none"
              :stroke="color(s.g.id)"
              :stroke-width="hover === s.g.id ? 21 : 17"
              :stroke-dasharray="
                Math.max(0, s.length - (s.length === 100 ? 0 : Math.min(0.85, s.length * 0.1))) + ' 100'
              "
              :stroke-dashoffset="-s.start"
              @mouseenter="hover = s.g.id"
              @mouseleave="hover = 0"
              @click="go('library/' + s.g.id)"
            />
          </svg>
          <div>
            <b>{{ pointed?.count ?? entries.length }}</b
            ><small class="truncate">{{ pointed?.g.name || '语料总数' }}</small>
          </div>
        </div>
        <div class="legend">
          <button
            v-for="s in slices"
            :key="s.g.id"
            @mouseenter="hover = s.g.id"
            @mouseleave="hover = 0"
            @click="go('library/' + s.g.id)"
          >
            <i :style="{ background: color(s.g.id) }"></i><span class="truncate">{{ s.g.name }}</span
            ><b>{{ s.count }}</b
            ><small>{{ Math.round(s.length) }}%</small>
          </button>
          <small v-if="!slices.length">暂无语料库</small>
        </div>
      </div>
    </section>
  </div>
</template>
