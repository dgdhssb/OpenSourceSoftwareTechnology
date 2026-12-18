<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDialog, ElMessage } from 'element-plus'
import {
  UploadCloud,
  Search,
  Pencil,
  Download,
  Trash2,
  BookOpen,
  ArrowUpRight,
  FileText,
  FilePlus2,
  BookOpenCheck,
  Highlighter,
} from 'lucide-vue-next'
import {
  materials,
  entries,
  current,
  go,
  mutate,
  trash,
  matches,
  time,
  busy,
  type Material,
} from './store'
import { samples } from './writing'

const picker = ref<HTMLInputElement>()
const drag = ref(false),
  pending = ref(false),
  q = ref(''),
  filter = ref('')
const editing = ref<Material>()
const list = computed(() =>
  materials.value.filter(
    (m) => (!filter.value || m.kind === filter.value) && matches(q.value, m.filename, m.title, m.author),
  ),
)
const count = (m: Material) =>
  entries.value.filter((e) => current(e).origin?.material_id === m.id).length
function read(id: number) {
  go('reader/' + id)
}
async function upload(file?: File) {
  drag.value = false
  if (!file || pending.value || busy.value) return
  if (!/\.(pdf|docx|md|txt)$/i.test(file.name))
    return ElMessage.warning('仅支持 PDF、DOCX、TXT 和 Markdown')
  if (file.size > 30 * 1024 * 1024) return ElMessage.warning('资料不能超过 30 MB')
  pending.value = true
  try {
    const res = await mutate('materials?filename=' + encodeURIComponent(file.name), 'POST', file)
    if (!res) return
    if (res.duplicate) ElMessage.info('资料已存在，已为你打开原文件')
    read(res.id)
  } finally {
    pending.value = false
  }
}
function openSample(s: (typeof samples)[number]) {
  upload(new File([s.text], s.name + '.txt'))
}
function selectFile() {
  const input = picker.value!
  const file = input.files?.[0]
  input.value = ''
  upload(file)
}
async function rename() {
  const m = editing.value!
  if (
    await mutate('materials/' + m.id, 'PUT', { title: m.title, author: m.author, revision: m.revision })
  ) {
    editing.value = undefined
    ElMessage.success('已保存资料信息')
  }
}
</script>
<template>
  <main class="main">
    <div class="heading">
      <h1>资料阅读</h1>
      <button class="btn primary" :disabled="pending" @click="picker?.click()">
        <FilePlus2 />导入资料
      </button>
    </div>
    <input ref="picker" type="file" accept=".txt,.md,.docx,.pdf" hidden @change="selectFile" />
    <div class="materials-intro">
      <button
        class="drop-zone"
        :class="{ over: drag }"
        :disabled="pending"
        @click="picker?.click()"
        @dragover.prevent="drag = true"
        @dragleave.prevent="drag = false"
        @drop.prevent="upload($event.dataTransfer?.files[0])"
      >
        <span class="upload-mark"><UploadCloud /></span>
        <strong>{{ pending ? '正在导入…' : '将文件拖到这里，或点击选择' }}</strong>
        <span>PDF、DOCX、TXT、Markdown · 单份上限 30 MB</span>
        <small>原件仅保存在本机，选中文字即可摘录并记录出处</small>
      </button>
      <section class="panel practice">
        <h3><BookOpenCheck />跟着示例学摘录</h3>
        <p>添加一份模拟资料，选中一段文字存入语料库，再试着用摘录写作。</p>
        <button v-for="s in samples" :key="s.name" @click="openSample(s)" :disabled="pending">
          <Highlighter />{{ s.name }}<ArrowUpRight />
        </button>
      </section>
    </div>
    <section class="panel lists">
      <div class="tools">
        <h2>我的资料</h2>
        <small>{{ list.length }} 份</small>
        <div class="spacer"></div>
        <label class="search"
          ><Search /><input v-model="q" type="search" placeholder="搜索标题、文件名或作者"
        /></label>
        <select aria-label="筛选资料格式" v-model="filter">
          <option value="">全部格式</option>
          <option v-for="kind in ['pdf', 'docx', 'txt', 'md']" :value="kind" :key="kind">
            {{ kind.toUpperCase() }}
          </option>
        </select>
      </div>
      <div v-if="!list.length" class="empty">
        <BookOpen />{{
          materials.length ? '没有匹配的资料' : '暂无资料，导入本地文件或选择上方示例开始阅读'
        }}
      </div>
      <div class="table-row material-row" v-for="m in list" :key="m.id" @click="read(m.id)">
        <button class="name">
          <span class="format-chip" :class="m.kind"><FileText />{{ m.kind.toUpperCase() }}</span
          ><span class="truncate"
            >{{ m.title
            }}<small class="truncate"
              >{{ m.author || m.filename }} · {{ Math.max(1, Math.round(m.size / 1024)) }} KB</small
            ></span
          >
        </button>
        <span>{{ count(m) }} 条摘录</span><span>{{ time(m.updated_at) }}</span>
        <div class="actions" @click.stop>
          <button class="icon" title="修改资料信息" @click="editing = { ...m }"><Pencil /></button>
          <a
            class="icon"
            :href="'/api/materials/' + m.id + '/file'"
            :download="m.filename"
            title="下载原件"
            ><Download
          /></a>
          <button class="icon" title="移入回收站" @click="trash('materials', m, m.title)">
            <Trash2 />
          </button>
        </div>
      </div>
    </section>
  </main>
  <ElDialog
    :model-value="!!editing"
    @close="editing = undefined"
    title="资料信息"
    width="min(480px,94vw)"
    align-center
  >
    <form v-if="editing" class="dialog-form" @submit.prevent="rename">
      <label>标题<input required maxlength="200" v-model.trim="editing.title" /></label>
      <label>作者<input maxlength="200" v-model.trim="editing.author" /></label>
      <small>修改信息将用于后续摘录，之前保存的来源信息保持不变。</small>
      <div class="form-buttons">
        <button type="button" class="btn" @click="editing = undefined">取消</button
        ><button class="btn primary" :disabled="busy">保存</button>
      </div>
    </form>
  </ElDialog>
</template>
