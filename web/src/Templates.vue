<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElDialog, ElMessage } from 'element-plus'
import {
  Plus,
  Upload,
  Sparkles,
  Star,
  Files,
  Trash2,
  Pencil,
  ArrowUp,
  ArrowDown,
  GripVertical,
  BookOpen,
  Settings2,
  Check,
  FileText,
  Search,
} from 'lucide-vue-next'
import { edit, state, request, report, trash, mutate, busy, type Preset } from './store'
import { normalize, templates, newChoice, defaultKey } from './writing'
import { cloud, prefs } from './cloud'
import LayoutForm from './LayoutForm.vue'
const fav = ref<string[]>(JSON.parse(localStorage.getItem('trace-stars') || '[]'))
watch(fav, (v) => localStorage.setItem('trace-stars', JSON.stringify(v)))
const view = ref('全部'),
  q = ref(''),
  picker = ref<HTMLInputElement>(),
  prompt = ref(''),
  ai = ref(false),
  draft = ref<Preset>(),
  editing = ref(0),
  revision = ref(0)
const styleMode = ref(false),
  drag = ref(-1),
  notice = ref('')
const list = computed(() =>
  templates.value.filter(
    (t) =>
      (view.value === '全部' ||
        (view.value === '我的模板'
          ? t.id
          : view.value === '内置模板'
            ? !t.id
            : fav.value.includes(t.key))) &&
      [t.name, t.desc, ...t.sections].join('').toLowerCase().includes(q.value.trim().toLowerCase()),
  ),
)
function star(key: string) {
  fav.value = fav.value.includes(key) ? fav.value.filter((k) => k !== key) : [...fav.value, key]
}
function use(key: string) {
  newChoice.value = key
  edit('document')
}
function setDefault(key: string) {
  defaultKey.value = key
  localStorage.setItem('trace-default', key)
  ElMessage.success('已设为默认模板')
}
function begin(data: Partial<Preset> = {}, id = 0, msg = '') {
  editing.value = id
  revision.value = state.value.templates.find((t) => t.id === id)?.revision || 0
  draft.value = normalize(data)
  styleMode.value = false
  notice.value = msg
}
function adjust(i: number, to: number) {
  const t = draft.value!
  if (i < 0 || to >= t.sections.length || i === to) return
  const fields = [t.sections, t.hints, t.levels, t.images] as any[][]
  const ids = t.sections.map((_, i) => i)
  for (const list of [...fields, ids]) {
    const [a] = list.splice(i, 1)
    if (to >= 0) list.splice(to, 0, a)
  }
  t.insert = Math.max(0, ids.indexOf(t.insert))
  drag.value = -1
}
function extra() {
  const t = draft.value!
  t.sections.push('')
  t.levels.push(1)
  t.hints.push('')
  t.images.push(0)
}
async function save() {
  const t = draft.value!
  if (t.sections.some((s) => !s.trim()) || !t.name.trim())
    return ElMessage.warning('请填写模板名称和各节标题')
  const res = await mutate(
    'templates' + (editing.value ? '/' + editing.value : ''),
    editing.value ? 'PUT' : 'POST',
    { ...t, revision: revision.value || undefined },
  )
  if (res) {
    draft.value = undefined
    view.value = '我的模板'
    q.value = ''
    ElMessage.success('模板已保存')
  }
}
async function importFile(e: Event) {
  const input = e.target as HTMLInputElement,
    f = input.files?.[0]
  input.value = ''
  if (!f) return
  try {
    const r = await request('templates/import?filename=' + encodeURIComponent(f.name), 'POST', f)
    begin(
      r,
      0,
      '已提取 ' +
        r.sections.length +
        ' 个标题。仅保留识别出的标题和基础样式，请检查排版，未识别的章节可手动添加。',
    )
  } catch (err) {
    report(err)
  }
}
async function generate() {
  if (!prompt.value.trim()) return
  const r = await cloud('template', prompt.value)
  if (r) {
    ai.value = false
    begin(r, 0, '由 AI 提议，保存前请核对结构和格式。')
  }
}
async function remove(id: number) {
  const t = state.value.templates.find((t) => t.id === id)!
  if ((await trash('templates', t, t.name)) && defaultKey.value === 'user' + id) setDefault('base0')
}
</script>
<template>
  <main class="main">
    <div class="heading">
      <h1>模板中心</h1>
      <div class="actions">
        <input type="file" hidden ref="picker" accept=".docx" @change="importFile" />
        <button class="btn" @click="picker?.click()"><Upload />导入 DOCX</button>
        <button v-if="prefs.enabled" class="btn ai-btn" @click="ai = true">
          <Sparkles />AI 生成模板
        </button>
        <button class="btn primary" @click="begin({ sections: [''] })"><Plus />新建模板</button>
      </div>
    </div>
    <div class="tools">
      <div class="segments">
        <button
          v-for="v in ['全部', '内置模板', '我的模板', '已收藏']"
          :key="v"
          :class="{ chosen: view === v }"
          @click="view = v"
        >
          {{ v }}
        </button>
      </div>
      <div class="spacer"></div>
      <label class="search"
        ><Search /><input type="search" v-model="q" placeholder="按名称或章节查找"
      /></label>
    </div>
    <div class="preset-grid">
      <section v-for="t in list" :key="t.key" class="panel preset">
        <div
          class="cover"
          :style="{ '--hue': t.id ? 168 : [216, 258, 195, 154, 34, 235, 338][+t.key.slice(4)] }"
        >
          <button
            class="mini-paper"
            @click="begin(t, t.id)"
            :title="t.id ? '编辑模板' : '预览并复制模板'"
          >
            <strong>{{ t.name }}</strong
            ><template v-for="(s, i) in t.sections.slice(0, 3)" :key="i"
              ><span>{{ s }}</span
              ><i></i><i></i></template
            ><FileText v-if="!t.sections.length" />
          </button>
          <button
            class="icon"
            :class="{ starred: fav.includes(t.key) }"
            title="切换收藏"
            @click="star(t.key)"
          >
            <Star />
          </button>
          <small>{{ t.id ? '个人' : '内置' }}</small>
        </div>
        <div class="preset-details">
          <div class="between">
            <h2 class="truncate">{{ t.name }}</h2>
            <button
              class="link"
              :title="defaultKey === t.key ? '当前默认' : '设为默认'"
              @click="setDefault(t.key)"
            >
              <Check v-if="defaultKey === t.key" />{{ defaultKey === t.key ? '默认' : '设为默认' }}
            </button>
          </div>
          <p>
            {{
              t.desc || t.sections.length + ' 个章节 · ' + t.layout.font + ' ' + t.layout.size + ' 磅'
            }}
          </p>
          <div class="actions">
            <button class="btn primary" @click="use(t.key)">使用模板</button>
            <div class="spacer"></div>
            <button class="icon" title="预览并复制" @click="begin({ ...t, name: t.name + ' 副本' })">
              <Files />
            </button>
            <button v-if="t.id" class="icon" title="编辑模板" @click="begin(t, t.id)"><Pencil /></button
            ><button v-if="t.id" class="icon" title="删除模板" @click="remove(t.id)"><Trash2 /></button>
          </div>
        </div>
      </section>
    </div>
    <div v-if="!list.length" class="empty"><BookOpen />没有符合条件的模板，可新建或复制内置模板。</div>
  </main>
  <ElDialog v-model="ai" title="AI 生成模板" width="min(550px,95vw)" align-center>
    <div class="studio-form">
      <label
        >你需要什么样的文档？<textarea
          v-model="prompt"
          rows="6"
          maxlength="4000"
          placeholder="例如，2000 字开源软件实验报告，正文宋体小四，1.5 倍行距，预留两张截图。"
        ></textarea>
      </label>
      <button
        class="btn ai-btn"
        @click="
          prompt =
            '开源软件实验报告，包含实验目的、环境、方案、实现、测试、总结。正文宋体小四，一级标题黑体三号，行距 1.5 倍，测试部分放两张截图。'
        "
      >
        填入课程报告示例
      </button>
      <button class="btn primary" :disabled="!prompt.trim()" @click="generate">生成可编辑模板</button>
    </div></ElDialog
  >
  <ElDialog
    :model-value="!!draft"
    :title="editing ? '编辑模板' : '创建个人模板'"
    width="min(950px,96vw)"
    align-center
    :close-on-click-modal="false"
    @close="draft = undefined"
  >
    <form v-if="draft" class="tpl-editor" @submit.prevent="save">
      <div class="studio-form">
        <p v-if="notice" class="template-hint">{{ notice }}</p>
        <label
          >模板名称<input v-model="draft.name" maxlength="200" required placeholder="例如 软件测试实验"
        /></label>
        <label
          >用途说明<input v-model="draft.desc" maxlength="500" placeholder="适用场景或写作目标"
        /></label>
        <div class="segments">
          <button type="button" :class="{ chosen: !styleMode }" @click="styleMode = false">
            <BookOpen />章节与要求</button
          ><button type="button" :class="{ chosen: styleMode }" @click="styleMode = true">
            <Settings2 />排版设置
          </button>
        </div>
        <LayoutForm v-if="styleMode" :layout="draft.layout" />
        <template v-else>
          <div
            v-for="(_, i) in draft.sections"
            :key="i"
            class="outline-item"
            draggable="true"
            @dragstart="drag = i"
            @dragover.prevent
            @drop.prevent="adjust(drag, i)"
          >
            <div class="actions">
              <GripVertical /><select v-model="draft.levels[i]" aria-label="章节层级">
                <option v-for="n in 3" :value="n" :key="n">H{{ n }}</option></select
              ><input v-model="draft.sections[i]" required maxlength="200" placeholder="章节标题" />
              <button
                type="button"
                title="上移章节"
                class="icon"
                :disabled="!i"
                @click="adjust(i, i - 1)"
              >
                <ArrowUp /></button
              ><button
                type="button"
                title="下移章节"
                class="icon"
                :disabled="i === draft.sections.length - 1"
                @click="adjust(i, i + 1)"
              >
                <ArrowDown /></button
              ><button type="button" title="删除章节" class="icon" @click="adjust(i, -1)">
                <Trash2 />
              </button>
            </div>
            <div class="actions">
              <input v-model="draft.hints[i]" placeholder="写作提示（不导出）" maxlength="500" /><label
                class="inline-check"
                >图片占位<input type="number" min="0" max="10" v-model.number="draft.images[i]"
              /></label>
            </div>
          </div>
          <button class="btn" type="button" @click="extra" :disabled="draft.sections.length >= 80">
            <Plus />添加章节
          </button>
          <label v-if="draft.sections.length"
            >引用插入位置<select v-model="draft.insert">
              <option v-for="(s, i) in draft.sections" :key="i" :value="i">
                {{ s || '未命名章节' }}
              </option>
            </select></label
          >
        </template>
      </div>
      <div class="sample-wrap">
        <h3>
          格式预览 <small>{{ draft.layout.paper }} · {{ draft.layout.margin }} mm 页边距</small>
        </h3>
        <article class="sample-paper" :style="{ padding: draft.layout.margin + 'px' }">
          <small>{{ draft.layout.header }}</small>
          <h2>{{ draft.name || '文档标题' }}</h2>
          <template v-for="(s, i) in draft.sections.length ? draft.sections : ['示例章节']" :key="i">
            <h3
              :style="{
                fontFamily: draft.layout.heading,
                fontSize: Math.max(5, draft.layout.headingSize - (draft.levels[i] || 1) + 1) + 'pt',
              }"
            >
              {{ s || '未命名章节' }}
            </h3>
            <p
              :style="{
                fontFamily: draft.layout.font,
                fontSize: draft.layout.size + 'pt',
                lineHeight: draft.layout.line,
                textIndent: draft.layout.indent + 'em',
              }"
            >
              {{ draft.hints[i] || '正文示例，用于核对行距与首行缩进。' }}
            </p>
            <div v-if="draft.images[i]" class="placeholder-img">
              图片占位 × {{ draft.images[i] }}
            </div> </template
          ><small>{{ draft.layout.footer }} {{ draft.layout.pages ? '1' : '' }}</small>
        </article>
      </div>
      <div class="form-buttons">
        <button type="button" class="btn" @click="draft = undefined">取消</button
        ><button class="btn primary" :disabled="busy">保存模板</button>
      </div>
    </form></ElDialog
  >
</template>
