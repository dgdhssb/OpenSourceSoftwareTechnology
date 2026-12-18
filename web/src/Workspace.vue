<script setup lang="ts">
import { computed, ref, defineAsyncComponent } from 'vue'
import {
  Plus,
  Search,
  Pencil,
  Trash2,
  RotateCcw,
  FolderPlus,
  SquarePen,
  ArrowRight,
  ChevronRight,
  TextQuote,
  GitFork,
  Folder,
  Star,
  BookOpen,
  ListChecks,
  Files,
  ChartNoAxesCombined,
  Network,
} from 'lucide-vue-next'
import {
  type Resource,
  type Item,
  edit,
  inspect,
  group,
  groups,
  entries,
  entry,
  docs,
  page,
  state,
  parts,
  go,
  trash,
  usedBy,
  uses,
  searchEntry,
  matches,
  color,
  current,
  time,
  dateText,
  version,
  audit,
  tags,
  fromSelection,
  editNotes,
  busy,
  materials,
  mutate,
  type Block,
} from './store'
const ChartBuilder = defineAsyncComponent(() => import('./ChartBuilder.vue'))
const chart = ref(false)
async function createChart(blocks: Block[]) {
  const d = await mutate('documents', 'POST', {
    title: blocks[0].content.slice(0, 195) + '分析',
    blocks,
  })
  if (d) {
    chart.value = false
    go('editor/' + d.id)
  }
}
import Overview from './Overview.vue'
import DocList from './DocList.vue'

const q = ref(''),
  filter = ref(0),
  onlyUsed = ref(false)
const home = page.value === 'home',
  trace = page.value === 'trace',
  library = page.value === 'library'
const active = computed(() => (library ? groups.value.find((g) => g.id === +parts.value[1]) : undefined))
const libraryId = computed(() => active.value?.id || filter.value)
const title = computed(
  () =>
    active.value?.name ||
    { home: '工作台', library: '语料库', trace: '引用溯源', trash: '回收站', docs: '我的文档' }[
      page.value
    ],
)
const tag = ref(''),
  scope = ref(''),
  selection = ref<number[]>([]),
  reason = ref('')
const checks = computed(() =>
  audit.value.filter((a) => !reason.value || a.reasons.includes(reason.value)),
)
const list = computed(() => {
  let result = entries.value.filter(
    (e) => (!libraryId.value || e.collection_id === libraryId.value) && searchEntry(e, q.value),
  )
  if (library)
    result = result.filter(
      (e) =>
        (!tag.value || e.notes.tags.includes(tag.value)) &&
        (!scope.value ||
          (scope.value === 'star'
            ? e.notes.favorite
            : scope.value === 'free'
              ? !usedBy(e.id)
              : !e.notes.tags.length)),
    )
  if (trace) {
    result = state.value.entries.filter(
      (e) =>
        (!e.deleted_at || usedBy(e.id)) &&
        (!libraryId.value || e.collection_id === libraryId.value) &&
        (searchEntry(e, q.value) ||
          uses(e.id).some((u) =>
            matches(q.value, u.doc.title, u.section, u.v.text, u.v.source_title, u.v.locator),
          )),
    )
    if (onlyUsed.value) result = result.filter((e) => usedBy(e.id))
    result.sort((a, b) => uses(b.id).length - uses(a.id).length)
  }
  return home ? result.slice(0, 5) : result
})
const selected = computed(() => selection.value.filter((id) => entries.value.some((e) => e.id === id)))
const all = computed(() => !!list.value.length && list.value.every((e) => selected.value.includes(e.id)))
function toggleAll() {
  selection.value = all.value
    ? selected.value.filter((id) => !list.value.some((e) => e.id === id))
    : [...new Set([...selected.value, ...list.value.map((e) => e.id)])]
}
const files = computed(() =>
  docs.value.filter((d) =>
    matches(
      q.value,
      d.title,
      ...d.blocks.map((b) => (b.entry_version_id ? version(b.entry_version_id).text : b.content)),
    ),
  ),
)
const removed = computed(() => {
  const result: { type: Resource; label: string; name: string; obj: Item }[] = []
  for (const type of ['collections', 'entries', 'documents', 'materials', 'templates'] as const) {
    for (const obj of state.value[type])
      if (obj.deleted_at) {
        const name = 'name' in obj ? obj.name : obj.title
        if (matches(q.value, name))
          result.push({
            type,
            obj,
            name,
            label: {
              collections: '语料库',
              documents: '文档',
              entries: '语料',
              materials: '资料',
              templates: '模板',
            }[type],
          })
      }
  }
  return result.sort((a, b) => b.obj.deleted_at!.localeCompare(a.obj.deleted_at!))
})
async function discardLibrary() {
  if (active.value && (await trash('collections', active.value, active.value.name))) go('library')
}
</script>
<template>
  <main class="main">
    <ChartBuilder
      v-if="chart"
      library
      :collection="libraryId"
      :ids="selected.map((id) => current(entry(id)).id)"
      @close="chart = false"
      @insert="createChart"
    />
    <div class="heading">
      <h1 class="truncate">{{ title }}</h1>
      <div class="actions">
        <button v-if="trace" class="btn primary" @click="go('graph')"><Network />溯源图谱</button>
        <template v-if="active">
          <button class="icon" title="编辑语料库" @click="edit('group', active.id)"><Pencil /></button>
          <button class="icon" title="删除语料库" @click="discardLibrary"><Trash2 /></button>
        </template>
        <button v-if="library || home" class="btn" @click="go('materials')"><BookOpen />导入资料</button>
        <button v-if="library && !active" class="btn" @click="edit('group')">
          <FolderPlus />新建语料库
        </button>
        <button
          v-if="home || library"
          class="btn"
          :class="{ primary: library }"
          @click="edit('entry', 0, libraryId)"
        >
          <Plus />录入语料
        </button>
        <button v-if="home || page === 'docs'" class="btn primary" @click="edit('document')">
          <SquarePen />新建文档
        </button>
      </div>
    </div>
    <p v-if="active?.description" class="sub">{{ active.description }}</p>
    <div v-if="home" class="work-path panel">
      <button @click="go('materials')">
        <BookOpen /><span
          >阅读与摘录<small>{{
            materials.length
              ? '已导入 ' + materials.length + ' 份资料，继续阅读'
              : '打开示例，试试划选原文'
          }}</small></span
        ><ChevronRight />
      </button>
      <button @click="go('library')">
        <Files /><span>选材成稿<small>勾选语料，用模板搭建初稿</small></span
        ><ChevronRight />
      </button>
      <button @click="go('trace')">
        <ListChecks /><span
          >引用检查<small>{{
            audit.length ? audit.length + ' 处引用待核对' : '查看引用位置和版本'
          }}</small></span
        ><ChevronRight />
      </button>
    </div>
    <Overview v-if="home" />
    <section class="panel lists review" v-if="trace">
      <div class="tools">
        <h2>引用检查</h2>
        <small>{{ checks.length }} 处待核对</small><span class="spacer"></span>
        <select v-model="reason" aria-label="筛选检查项">
          <option value="">全部检查项</option>
          <option v-for="r in ['有新版', '缺作者', '缺文件或链接', '语料已删除', '资料已删除']" :key="r">
            {{ r }}
          </option>
        </select>
      </div>
      <div class="review-list">
        <button
          v-for="a in checks"
          :key="a.doc.id + '-' + a.index + '-' + a.v.id"
          @click="go('editor/' + a.doc.id + '/' + a.index + '/' + a.v.id)"
        >
          <span class="truncate"
            >{{ a.doc.title
            }}<small class="truncate"
              >第 {{ a.index + 1 }} 块 · {{ a.e.title }} · v{{ a.v.version_no }}</small
            ></span
          >
          <span class="flags"
            ><small v-for="r in a.reasons" :key="r">{{ r }}</small></span
          ><ChevronRight />
        </button>
        <div class="audit-clear" v-if="!checks.length">
          <ListChecks />{{
            reason ? '没有符合此条件的引用' : '没有发现旧版本、已删除资料或缺失的来源信息'
          }}
        </div>
      </div>
      <p>检查已保存的引用。点击一行定位到正文，核对后可保留旧版，或只更新这一处。</p>
    </section>
    <template v-if="library && !active">
      <div class="tools">
        <label class="search"
          ><Search /><input v-model="q" type="search" placeholder="搜索语料、标签、笔记或来源"
        /></label>
      </div>
      <div class="libraries">
        <button
          v-for="g in groups.filter((c) => matches(q, c.name, c.description))"
          :key="g.id"
          class="panel lib"
          @click="go('library/' + g.id)"
        >
          <span class="name"
            ><Folder :color="color(g.id)" :fill="color(g.id) + '23'" /><strong class="truncate">{{
              g.name
            }}</strong
            ><ChevronRight
          /></span>
          <span class="truncate">{{ g.description || '暂无简介' }}</span>
          <small>{{ entries.filter((e) => e.collection_id === g.id).length }} 条语料</small>
        </button>
      </div>
    </template>
    <section class="panel lists">
      <div class="panel-title" v-if="home">
        <h2>最新语料</h2>
        <button class="more" @click="go('library')">查看全部<ChevronRight /></button>
      </div>
      <div class="tools" v-else-if="!library || active">
        <label class="search"
          ><Search /><input
            type="search"
            v-model="q"
            :placeholder="
              trace
                ? '搜索语料、出处或引用文档'
                : page === 'docs'
                  ? '搜索文档名称或正文'
                  : library
                    ? '搜索语料、标签、笔记或来源'
                    : '搜索已删除的记录'
            "
        /></label>
        <template v-if="trace">
          <select v-model="filter">
            <option :value="0">全部语料库</option>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select>
          <label class="check"><input type="checkbox" v-model="onlyUsed" />仅看已引用</label>
        </template>
        <small v-if="page === 'trash'">恢复语料前，请先恢复所属语料库</small>
      </div>
      <div v-else class="panel-title">
        <h2>全部语料</h2>
        <small>{{ list.length }} 条</small>
      </div>
      <div v-if="library" class="tools selection-bar">
        <label class="check"
          ><input
            type="checkbox"
            :disabled="!list.length"
            :checked="all"
            @change="toggleAll"
          />全选当前结果</label
        >
        <select v-model="scope" aria-label="筛选语料状态">
          <option value="">全部状态</option>
          <option value="star">已收藏</option>
          <option value="free">未引用</option>
          <option value="bare">无标签</option>
        </select>
        <select v-model="tag" aria-label="筛选标签">
          <option value="">全部标签</option>
          <option v-for="t in tags" :key="t">{{ t }}</option>
        </select>
        <div class="spacer"></div>
        <button v-if="selected.length" class="link" @click="selection = []">清空所选</button>
        <button class="btn" @click="chart = true"><ChartNoAxesCombined />生成图表</button>
        <button class="btn primary" :disabled="!selected.length" @click="fromSelection(selected)">
          <Files />选材成稿{{ selected.length ? ' · ' + selected.length : '' }}
        </button>
      </div>
      <DocList v-if="page === 'docs'" :items="files" />
      <template v-else-if="page === 'trash'">
        <div class="table-row trash-row" v-for="r in removed" :key="r.type + r.obj.id">
          <span class="tag">{{ r.label }}</span
          ><strong class="truncate">{{ r.name }}</strong>
          <span>{{ time(r.obj.deleted_at!) }}删除</span>
          <button class="link" @click="trash(r.type, r.obj, r.name)"><RotateCcw />恢复</button>
        </div>
        <div v-if="!removed.length" class="empty">{{ q ? '未找到匹配项' : '回收站为空' }}</div>
      </template>
      <template v-else>
        <div class="table-row entry-row table-head">
          <span>语料标题</span><span>所属语料库</span><span>版本</span><span>引用文档</span
          ><span>{{ trace ? '引用次数' : '更新时间' }}</span
          ><span></span>
        </div>
        <div v-for="e in list" :key="e.id" class="table-row entry-row" @click="inspect(e.id)">
          <div v-if="library" class="pick-entry">
            <input
              type="checkbox"
              :aria-label="'选择' + e.title"
              :value="e.id"
              v-model="selection"
              @click.stop
            />
            <button
              class="icon"
              :class="{ starred: e.notes.favorite }"
              :title="e.notes.favorite ? '取消收藏' : '收藏'"
              :disabled="busy"
              @click.stop="editNotes(e, { ...e.notes, favorite: !e.notes.favorite })"
            >
              <Star />
            </button>
            <button class="name" :title="current(e).text">
              <span class="truncate"
                >{{ e.title
                }}<small class="truncate">{{
                  e.notes.tags.map((t) => '#' + t).join(' ') || current(e).text
                }}</small></span
              >
            </button>
          </div>
          <button v-else class="name" :title="e.title">
            <TextQuote /><span class="truncate"
              >{{ e.title }}{{ e.deleted_at ? '（已删除）' : '' }}</span
            >
          </button>
          <span class="truncate"
            ><span class="category" :style="{ '--tone': color(e.collection_id) }">{{
              group(e.collection_id).name
            }}</span></span
          >
          <span>v{{ current(e).version_no }}</span>
          <span>{{ usedBy(e.id) }} 篇</span>
          <span :title="dateText(e.updated_at)">{{
            trace ? uses(e.id).length + ' 次' : time(e.updated_at)
          }}</span>
          <button class="icon" :aria-label="'查看' + e.title">
            <GitFork v-if="trace" /><ArrowRight v-else />
          </button>
        </div>
        <div v-if="!list.length" class="empty">
          {{ q || onlyUsed || tag || scope ? '未找到匹配的语料' : '这里还没有语料'
          }}<button v-if="!trace" class="link" @click="edit('entry', 0, libraryId)">录入语料</button>
        </div>
      </template>
    </section>
  </main>
</template>
