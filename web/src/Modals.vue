<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage, ElDrawer, ElDialog } from 'element-plus'
import {
  ChevronRight,
  Pencil,
  Trash2,
  Search,
  BookOpen,
  FileText,
  TextQuote,
  Folder,
  History,
  GitFork,
  Star,
} from 'lucide-vue-next'
import {
  dialog,
  edit,
  formId,
  groupId,
  docs,
  entry,
  entries,
  state,
  groups,
  group,
  current,
  version,
  detailId,
  inspect,
  uses,
  usedBy,
  go,
  trash,
  busy,
  mutate,
  matches,
  searchEntry,
  dateText,
  type Version,
  atLocation,
  type Publication,
  type Notes,
  editNotes,
  pendingClip,
  material,
  materials,
  batch,
  viewSource,
  page,
} from './store'

import { templates, outline, presetIndex, newChoice } from './writing'
import { cloud, writingSeed, prefs } from './cloud'
import { Sparkles } from 'lucide-vue-next'
import PublicationFields from './PublicationFields.vue'
function writeAI() {
  writingSeed.value = {
    ids: batch.value.map((id) => entry(id).current_version_id),
    key: templates.value[choice.value].key,
    name: name.value,
  }
  dialog.value = ''
  go('assistant')
}
async function suggestTags() {
  const result = await cloud('tags', '只推荐主题标签。', [fields.value.text])
  if (result) tagText.value = [tagText.value, ...result.tags].filter(Boolean).join('，')
}
const notes = ref<Notes>({ favorite: false, note: '', tags: [] })
const tagText = ref(''),
  unlink = ref(false),
  choice = ref(0)
const linked = computed(() =>
  formId.value && displayed.value === 'entry' ? current(entry(formId.value)).origin : pendingClip.value,
)
const name = ref(''),
  description = ref(''),
  library = ref(0),
  q = ref('')
function source(v?: Version) {
  return {
    publication: { kind: 'auto', ...v?.publication } as Publication,
    text: v?.text || '',
    author: v?.author || '',
    source_title: v?.source_title || '',
    locator: v?.locator || '',
    source_ref: v?.source_ref || '',
  }
}
const fields = ref(source())
const record = computed(() => (detailId.value ? entry(detailId.value) : null))
const selected = ref(0)
const shown = computed(() => version(selected.value))
const selectedDoc = computed(() => docs.value.find((d) => d.id === formId.value))
// 弹窗关闭动画期间保持原表单，避免短暂显示另一个表单的内容。
const displayed = ref(dialog.value)
const needsGroup = computed(() => displayed.value === 'entry' && !groups.value.length)
const title = computed(() => {
  const update = !!formId.value
  switch (displayed.value) {
    case 'document':
      return update ? '重命名文档' : '新建文档'
    case 'entry':
      return update ? '编辑语料' : '录入语料'
    case 'group':
      return update ? '编辑语料库' : '新建语料库'
    case 'search':
      return '全局搜索'
    default:
      return '使用帮助'
  }
})
watch(detailId, (id) => {
  selected.value = id ? entry(id).current_version_id : 0
})
watch(dialog, (kind) => {
  const id = formId.value
  if (!kind) return
  displayed.value = kind
  q.value = ''
  name.value = ''
  description.value = ''
  fields.value = source()
  library.value = groupId.value || groups.value[0]?.id || 0
  choice.value = newChoice.value
    ? presetIndex(newChoice.value)
    : batch.value.length && page.value === 'reader'
      ? 4
      : presetIndex()
  newChoice.value = ''
  notes.value = { favorite: false, note: '', tags: [] }
  tagText.value = ''
  unlink.value = false
  if (kind === 'entry' && pendingClip.value) {
    const clip = pendingClip.value,
      m = material(clip.material_id)!
    fields.value = {
      ...source(),
      text: clip.excerpt,
      author: m.author,
      source_title: m.title,
      source_ref: m.filename,
      locator: '第 ' + clip.page + (m.kind === 'pdf' ? ' 页' : ' 节（提取正文）'),
    }
    name.value = Array.from(clip.excerpt.trim().replace(/\s+/g, ' ')).slice(0, 28).join('')
  }
  if (!id) return
  if (kind === 'group') {
    name.value = group(id).name
    description.value = group(id).description
  }
  if (kind === 'document') name.value = selectedDoc.value!.title
  if (kind === 'entry') {
    const e = entry(id)
    fields.value = source(current(e))
    notes.value = { ...e.notes }
    tagText.value = e.notes.tags.join('，')
    name.value = e.title
    library.value = e.collection_id
  }
})
function focus() {
  nextTick(() => document.querySelector<HTMLInputElement>('.dialog-form input,.global-input')?.focus())
}
async function submit() {
  const id = formId.value
  const kind = dialog.value
  if (!name.value.trim()) return ElMessage.warning('请输入名称')
  let body: object, type: string
  if (kind === 'entry') {
    type = 'entries'
    const tags = [...new Set(tagText.value.split(/[,，、#\s]+/).filter(Boolean))]
    if (tags.length > 16 || tags.some((t) => Array.from(t).length > 32))
      return ElMessage.warning('最多 16 个标签，每个不超过 32 字')
    body = {
      collection_id: library.value,
      title: name.value,
      source: fields.value,
      notes: { ...notes.value, tags },
      origin: id ? (unlink.value ? null : undefined) : pendingClip.value,
      revision: id ? entry(id).revision : undefined,
    }
  } else if (kind === 'group') {
    type = 'collections'
    body = {
      name: name.value,
      description: description.value,
      revision: id ? group(id).revision : undefined,
    }
  } else {
    type = 'documents'
    body = {
      title: name.value,
      layout: selectedDoc.value?.layout || templates.value[choice.value].layout,
      blocks: selectedDoc.value?.blocks || outline(choice.value, batch.value.map(entry)),
      revision: selectedDoc.value?.revision,
    }
  }
  const saved = await mutate(type + (id ? '/' + id : ''), id ? 'PUT' : 'POST', body)
  if (!saved) return
  dialog.value = ''
  if (kind === 'document' && !id) go('editor/' + saved.id)
  else if (kind === 'entry') {
    inspect(saved.id)
    selected.value = entry(saved.id).current_version_id
  } else if (kind === 'group' && !id && page.value !== 'reader') go('library/' + saved.id)
  ElMessage.success('已保存')
}
const hits = computed(() => [
  ...materials.value
    .filter((m) => matches(q.value, m.title, m.author, m.filename))
    .map((m) => ({ name: m.title, icon: BookOpen, type: '资料', click: () => go('reader/' + m.id) })),
  ...docs.value
    .filter((d) =>
      matches(
        q.value,
        d.title,
        ...d.blocks.map((b) => (b.entry_version_id ? version(b.entry_version_id).text : b.content)),
      ),
    )
    .map((d) => ({ name: d.title, icon: FileText, type: '文档', click: () => go('editor/' + d.id) })),
  ...entries.value
    .filter((e) => searchEntry(e, q.value))
    .map((e) => ({ name: e.title, icon: TextQuote, type: '语料', click: () => inspect(e.id) })),
  ...groups.value
    .filter((c) => matches(q.value, c.name, c.description))
    .map((c) => ({ name: c.name, icon: Folder, type: '语料库', click: () => go('library/' + c.id) })),
])
function jump(i: number) {
  if (hits.value[i]) {
    dialog.value = ''
    hits.value[i].click()
  }
}
async function removeEntry() {
  if (record.value && (await trash('entries', record.value, record.value.title))) inspect(0)
}
</script>
<template>
  <ElDrawer
    :model-value="!!record"
    title="语料详情"
    size="min(520px,100vw)"
    @close="inspect(0)"
    destroy-on-close
  >
    <div v-if="record && shown" class="detail">
      <div class="between">
        <span class="tag">{{ group(record.collection_id).name }}</span>
        <div class="actions" v-if="!record.deleted_at">
          <button
            class="icon"
            :class="{ starred: record.notes.favorite }"
            title="切换收藏"
            :disabled="busy"
            @click="editNotes(record, { ...record.notes, favorite: !record.notes.favorite })"
          >
            <Star />
          </button>
          <button class="link" @click="edit('entry', record.id)"><Pencil />编辑</button>
          <button class="icon" title="删除语料" @click="removeEntry"><Trash2 /></button>
        </div>
        <small v-else>已移至回收站</small>
      </div>
      <h2>{{ record.title }}</h2>
      <div class="label-list">
        <span class="tag" v-for="t in record.notes.tags" :key="t"># {{ t }}</span>
      </div>
      <div v-if="record.notes.note" class="note-text">
        <strong>我的笔记</strong>{{ record.notes.note }}
      </div>
      <h3><History />版本历史</h3>
      <div class="version-tabs">
        <button
          v-for="v in state.versions.filter((x) => x.entry_id === record!.id)"
          :key="v.id"
          :class="{ chosen: selected === v.id }"
          @click="selected = v.id"
        >
          v{{ v.version_no }}{{ v.id === record.current_version_id ? ' · 最新' : '' }}
        </button>
      </div>
      <blockquote>{{ shown.text }}</blockquote>
      <template v-if="shown.origin">
        <button class="link" @click="viewSource(shown)"><BookOpen />回到原文</button>
        <details class="note-text" v-if="shown.origin.excerpt !== shown.text">
          <summary>查看摘录时的文字</summary>
          {{ shown.origin.excerpt }}
        </details>
      </template>
      <dl>
        <dt>来源标题</dt>
        <dd>{{ shown.source_title }}</dd>
        <dt>作者</dt>
        <dd>{{ shown.author || '未记录' }}</dd>
        <dt>原文位置</dt>
        <dd>{{ shown.locator }}</dd>
        <dt>文件或链接</dt>
        <dd>{{ shown.source_ref || '未记录' }}</dd>
        <template v-if="shown.publication?.year || shown.publication?.doi || shown.publication?.journal">
          <dt>出版信息</dt>
          <dd>
            {{
              [shown.publication.journal, shown.publication.year, shown.publication.doi]
                .filter(Boolean)
                .join(' · ')
            }}
          </dd>
        </template>
        <dt>版本时间</dt>
        <dd>{{ dateText(shown.created_at) }}</dd>
      </dl>
      <h3>
        <GitFork />全部引用
        <small>{{ usedBy(record.id) }} 篇文档 · {{ uses(record.id).length }} 处</small>
      </h3>
      <div v-if="!uses(record.id).length" class="hint">暂时没有文档引用这条语料</div>
      <button
        class="usage"
        v-for="u in uses(record.id)"
        :key="atLocation(u)"
        @click="
          () => {
            inspect(0)
            go(atLocation(u))
          }
        "
      >
        <div>
          <strong class="truncate">{{ u.doc.title }}</strong
          ><small class="truncate"
            >{{ u.section }} · 第 {{ u.index + 1 }} 块第 {{ u.mark + 1 }} 处 · v{{
              u.v.version_no
            }}</small
          >
        </div>
        <ChevronRight />
      </button>
    </div>
  </ElDrawer>
  <ElDialog
    :model-value="!!dialog"
    :title="title"
    align-center
    width="min(540px,94vw)"
    :close-on-click-modal="false"
    destroy-on-close
    @close="dialog = ''"
    @opened="focus"
  >
    <template v-if="displayed === 'search'">
      <label class="search"
        ><Search /><input
          v-model="q"
          class="global-input"
          placeholder="搜索资料、文档、语料、标签或笔记"
          @keydown.enter="jump(0)"
      /></label>
      <div class="results">
        <button v-for="(r, i) in hits" :key="i" @click="jump(i)">
          <component :is="r.icon" /><span class="truncate">{{ r.name }}</span
          ><small>{{ r.type }}</small>
        </button>
        <div class="empty" v-if="!hits.length">没有匹配的结果</div>
      </div>
    </template>
    <div v-else-if="displayed === 'help'" class="help">
      <h3><BookOpen />语料库有什么用？</h3>
      <p>
        把同一主题下的摘录和出处放在一起，就有了一个语料库。比如写两篇报告时，可以直接引用同一条测试规范，系统会分别记下引用位置。
      </p>
      <p>
        如果规范新增了“集成测试”，在语料详情中就能看到哪些报告受影响。旧报告仍保留原文，只有你选中的引用才会更新。
      </p>
      <p>
        1.
        在“资料阅读”导入资料或打开示例，选中文字后点“摘录到语料库”。原文和个人笔记分开保存，修改笔记不会改变引用。
      </p>
      <p>2. 在语料库勾选多段摘录，点“选材成稿”，选择模板。标题和引用可以在编辑器中调整。</p>
      <p>
        3.
        在文档中选中一个段落，然后从语料面板插入引用。点击正文引用，可对比新旧版本，更新只作用于这一处。
      </p>
      <p>
        4. 在“引用溯源”检查缺失的出处和旧版引用。打开引用详情可回到导入的原文。要用 WPS
        阅读或编辑，请导出 DOCX。
      </p>
      <p>
        使用 Ctrl + K 搜索，Ctrl + S 保存文档。普通编辑数据保存在本机。AI
        功能在确认后将所选内容发送至百炼。初始示例为虚构的课程材料。
      </p>
    </div>
    <div class="empty" v-else-if="needsGroup">
      请先创建一个语料库<button class="btn primary" @click="edit('group')">新建语料库</button>
    </div>
    <form v-else class="dialog-form" @submit.prevent="submit">
      <label
        >{{
          displayed === 'group' ? '语料库名称' : displayed === 'entry' ? '语料标题' : '文档名称'
        }}
        *<input required maxlength="200" v-model.trim="name" placeholder="输入名称"
      /></label>
      <label v-if="displayed === 'group'"
        >简介<textarea
          v-model="description"
          rows="3"
          maxlength="1000"
          placeholder="简要描述语料的内容和用途"
        ></textarea>
      </label>
      <template v-if="displayed === 'document' && !formId">
        <label
          >写作模板<select v-model="choice">
            <option v-for="(t, i) in templates" :key="t.key" :value="i">{{ t.name }}</option>
          </select></label
        >
        <div class="template-hint">
          {{ templates[choice].desc
          }}<small v-if="templates[choice].sections.length">{{
            templates[choice].sections.join(' / ')
          }}</small>
          <p v-if="batch.length">
            将按顺序插入 {{ batch.length }} 条引用{{
              templates[choice].sections.length
                ? '，放入“' + templates[choice].sections[templates[choice].insert] + '”'
                : ''
            }}。
          </p>
          <ol v-if="batch.length">
            <li v-for="id in batch" :key="id">{{ entry(id).title }}</li>
          </ol>
        </div>
      </template>
      <button
        v-if="displayed === 'document' && !formId && batch.length && prefs.enabled"
        type="button"
        class="btn ai-btn"
        @click="writeAI"
      >
        <Sparkles />根据所选语料 AI 成稿
      </button>
      <template v-if="displayed === 'entry'">
        <label
          >所属语料库 *<select v-model="library" required>
            <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
          </select></label
        >
        <label
          >原文 *<textarea
            required
            maxlength="100000"
            rows="4"
            v-model="fields.text"
            placeholder="在此录入或粘贴原文"
          ></textarea>
        </label>
        <div class="pair">
          <label
            >来源标题 *<input
              required
              maxlength="200"
              v-model="fields.source_title"
              placeholder="文章或书籍名称"
          /></label>
          <label
            >原文位置 *<input
              required
              maxlength="200"
              v-model="fields.locator"
              placeholder="章节、页码或段落"
          /></label>
        </div>
        <div class="pair">
          <label>作者<input maxlength="200" v-model="fields.author" placeholder="作者或机构" /></label>
          <label
            >文件或链接<input maxlength="2000" v-model="fields.source_ref" placeholder="文件名或 URL"
          /></label>
        </div>
        <PublicationFields :fields="fields" />
        <small v-if="linked && !formId">已记录原文位置，保存后可从语料详情回到原件。</small>
        <label v-if="linked && formId" class="inline-check"
          ><input type="checkbox" v-model="unlink" />解除新版本与原件的关联</label
        >
        <label
          ><span class="between"
            >标签<button
              v-if="prefs.enabled"
              type="button"
              class="link"
              :disabled="!fields.text.trim()"
              @click="suggestTags"
            >
              <Sparkles />推荐标签
            </button></span
          ><input v-model="tagText" placeholder="例如 方法，研究背景，待核实（逗号或空格分隔）"
        /></label>
        <label
          >我的笔记<textarea
            v-model="notes.note"
            rows="2"
            maxlength="5000"
            placeholder="写下你的理解或疑问，不会随引用导出"
          ></textarea>
        </label>
        <label class="inline-check"
          ><input type="checkbox" v-model="notes.favorite" />收藏这条语料</label
        >
        <small v-if="formId">修改原文或来源信息会创建新版本，旧引用保持不变。</small>
      </template>
      <div class="form-buttons">
        <button type="button" class="btn" @click="dialog = ''">取消</button>
        <button type="submit" class="btn primary" :disabled="busy">
          {{ formId ? '保存修改' : displayed === 'document' ? '创建并编辑' : '保存' }}
        </button>
      </div>
    </form>
  </ElDialog>
</template>
