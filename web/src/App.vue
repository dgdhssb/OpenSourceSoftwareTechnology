<script setup lang="ts">
import { defineAsyncComponent, computed, onMounted, ref, watch } from 'vue'
import {
  LayoutDashboard,
  LayoutTemplate,
  Sparkles,
  Settings,
  LibraryBig,
  FileText,
  Workflow,
  Network,
  Trash2,
  CircleHelp,
  Search,
  Plus,
  PanelLeft,
  ChevronRight,
  Folder,
  Menu,
  Database,
  BookOpen,
  X,
} from 'lucide-vue-next'
import {
  page,
  parts,
  go,
  route,
  group,
  groups,
  entries,
  color,
  edit,
  dialog,
  refresh,
  detailId,
  dirty,
  busy,
  docs,
} from './store'
import Workspace from './Workspace.vue'
import Modals from './Modals.vue'
const Editor = defineAsyncComponent(() => import('./Editor.vue'))
const Templates = defineAsyncComponent(() => import('./Templates.vue'))
const Assistant = defineAsyncComponent(() => import('./Assistant.vue'))
const Graph = defineAsyncComponent(() => import('./Graph.vue'))
const SettingsPanel = defineAsyncComponent(() => import('./SettingsPanel.vue'))
import CloudDialog from './CloudDialog.vue'
import Materials from './Materials.vue'
import Reader from './Reader.vue'

const nav = [
  { path: 'home', name: '工作台', icon: LayoutDashboard },
  { path: 'materials', name: '资料阅读', icon: BookOpen },
  { path: 'library', name: '语料库', icon: LibraryBig },
  { path: 'templates', name: '模板中心', icon: LayoutTemplate },
  { path: 'docs', name: '我的文档', icon: FileText },
  { path: 'assistant', name: 'AI 写作助手', icon: Sparkles },
  { path: 'trace', name: '引用溯源', icon: Workflow },
  { path: 'graph', name: '溯源图谱', icon: Network },
  { path: 'trash', name: '回收站', icon: Trash2 },
  { path: 'settings', name: '系统设置', icon: Settings },
]
const label = computed(
  () => nav.find((n) => n.path === page.value)?.name || (reading.value ? '资料阅读' : '我的文档'),
)
const collapsed = ref(false),
  mobile = ref(false),
  loaded = ref(false),
  failed = ref(false)
const editing = computed(() => page.value === 'editor')
const reading = computed(() => page.value === 'reader')
const doc = computed(() => docs.value.find((d) => d.id === Number(parts.value[1])))
async function init() {
  failed.value = false
  try {
    await refresh()
    loaded.value = true
  } catch {
    failed.value = true
  }
}
const windowSmall = () => window.innerWidth <= 900
function navigate(path: string) {
  mobile.value = false
  go(path)
}
onMounted(init)
window.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (!dialog.value) edit('search')
  }
  if (e.key === 'Escape') mobile.value = false
})
watch(route, () => {
  mobile.value = false
  detailId.value = 0
  dialog.value = ''
})
window.addEventListener('focus', () => {
  if (loaded.value && !dirty.value && !dialog.value && !busy.value) refresh().catch(() => {})
})
</script>

<template>
  <div class="shell" :class="{ collapsed: collapsed || editing || reading, mobile }">
    <div class="veil" v-if="mobile" @click="mobile = false"></div>
    <aside class="rail">
      <button class="brand" @click="go('home')"><img src="/logo.svg" alt="" />溯文</button>
      <button class="icon close-mobile" v-if="mobile" @click="mobile = false" aria-label="关闭侧栏">
        <X />
      </button>
      <nav>
        <button
          v-for="n in nav"
          :key="n.path"
          :class="{ active: page === n.path && !(page === 'library' && parts[1]) }"
          @click="navigate(n.path)"
        >
          <component :is="n.icon" />{{ n.name }}
        </button>
      </nav>
      <div class="divider"></div>
      <div class="group-label">
        我的语料库<button class="icon" @click="edit('group')" title="新建语料库"><Plus /></button>
      </div>
      <nav class="folders">
        <button
          v-for="g in groups"
          :key="g.id"
          :title="g.name"
          :class="{ active: route === 'library/' + g.id }"
          @click="navigate('library/' + g.id)"
        >
          <Folder :color="color(g.id)" :fill="color(g.id) + '20'" /><span class="truncate">{{
            g.name
          }}</span
          ><small>{{ entries.filter((e) => e.collection_id === g.id).length }}</small>
        </button>
        <button v-if="!groups.length" @click="edit('group')"><Plus />新建语料库</button>
      </nav>
      <div class="rail-bottom">
        <span class="db"><Database /></span>
        <div>
          本地工作区<small><i></i>{{ loaded ? '已连接 SQLite' : '正在连接' }}</small>
        </div>
      </div>
    </aside>
    <section class="stage">
      <header class="top">
        <button
          class="icon"
          aria-label="切换侧栏"
          @click="editing || reading || windowSmall() ? (mobile = !mobile) : (collapsed = !collapsed)"
        >
          <PanelLeft class="desktop" /><Menu class="mobile-only" />
        </button>
        <span class="vertical"></span>
        <button class="breadcrumb" @click="go('home')">工作空间</button><ChevronRight class="crumb" />
        <button class="breadcrumb here" @click="go(editing ? 'docs' : reading ? 'materials' : page)">
          {{ label }}
        </button>
        <template v-if="reading"
          ><ChevronRight class="crumb" /><span class="path-title">原文摘录</span></template
        >
        <template v-if="editing || (page === 'library' && group(+parts[1]))"
          ><ChevronRight class="crumb" /><span class="truncate path-title">{{
            editing ? '文档编辑' : group(+parts[1]).name
          }}</span></template
        >
        <div class="spacer"></div>
        <button class="global-search" @click="edit('search')" aria-label="全局搜索">
          <Search /><span>搜索资料、语料、文档…</span><kbd>Ctrl K</kbd>
        </button>
        <button class="icon" @click="edit('help')" aria-label="使用帮助" title="使用帮助">
          <CircleHelp />
        </button>
      </header>
      <div v-if="failed" class="empty">
        无法连接本地服务<button class="btn" @click="init">重试</button>
      </div>
      <div v-else-if="!loaded" class="empty">正在载入工作区…</div>
      <Templates v-else-if="page === 'templates'" :key="route" />
      <Assistant v-else-if="page === 'assistant'" :key="route" />
      <Graph v-else-if="page === 'graph'" :key="route" />
      <SettingsPanel v-else-if="page === 'settings'" />
      <Materials v-else-if="page === 'materials'" />
      <Reader v-else-if="reading" :key="route" />
      <Editor v-else-if="editing && doc" :key="route" :doc="doc" />
      <div v-else-if="editing" class="empty">
        文档不存在或已被删除<button class="btn" @click="go('docs')">返回文档列表</button>
      </div>
      <Workspace v-else :key="route" />
    </section>
    <Modals v-if="loaded" /><CloudDialog />
  </div>
</template>
