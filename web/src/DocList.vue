<script setup lang="ts">
import { ElDropdown, ElDropdownMenu, ElDropdownItem } from 'element-plus'
import { MoreHorizontal, Trash2, Pencil, FilePenLine } from 'lucide-vue-next'
import FileMark from './FileMark.vue'
import { edit, go, quotes, trash, time, dateText, type Doc, version, sourceKey } from './store'
function summary(d: Doc) {
  const ids = quotes(d)
  return (
    new Set(ids.map((id) => sourceKey(version(id)))).size +
    ' 份资料 · ' +
    new Set(ids).size +
    ' 条语料版本 · ' +
    ids.length +
    ' 处引用'
  )
}
defineProps<{ items: Doc[]; mini?: boolean }>()
</script>
<template>
  <div class="doc-list">
    <div class="table-row doc-row table-head">
      <span>文档名称</span><span>引用数</span><span>最近编辑</span><span></span>
    </div>
    <div class="table-row doc-row" v-for="d in items" :key="d.id" @click="go('editor/' + d.id)">
      <button class="name" :title="d.title">
        <FileMark /><span class="truncate">{{ d.title }}</span>
      </button>
      <span :title="summary(d)">{{ quotes(d).length }}</span
      ><span :title="dateText(d.updated_at)">{{ time(d.updated_at) }}</span>
      <ElDropdown trigger="click" placement="bottom-end">
        <button class="icon" @click.stop :aria-label="d.title + ' 更多操作'"><MoreHorizontal /></button>
        <template #dropdown>
          <ElDropdownMenu>
            <ElDropdownItem @click="go('editor/' + d.id)"><FilePenLine />编辑文档</ElDropdownItem>
            <ElDropdownItem @click="edit('document', d.id)"><Pencil />重命名</ElDropdownItem>
            <ElDropdownItem divided @click="trash('documents', d, d.title)"
              ><Trash2 />移入回收站</ElDropdownItem
            >
          </ElDropdownMenu>
        </template>
      </ElDropdown>
    </div>
    <div v-if="!items.length" class="empty">
      暂无文档<button class="link" @click="edit('document')">新建文档</button>
    </div>
  </div>
</template>
