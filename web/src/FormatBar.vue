<script setup lang="ts">
import type { Editor } from '@tiptap/core'
import {
  Bold,
  Italic,
  Underline,
  Strikethrough,
  RemoveFormatting,
  Highlighter,
  ALargeSmall,
  AlignLeft,
  AlignJustify,
  AlignCenter,
  AlignRight,
  Settings2,
} from 'lucide-vue-next'
import { ElPopover } from 'element-plus'
import { fonts, sizes } from './writing'
import type { Block, Layout } from './store'
const props = defineProps<{ editor?: Editor; chosen: Block; layout: Layout; tick: number }>()
const tools = [
  { name: 'bold', icon: Bold, title: '加粗' },
  { name: 'italic', icon: Italic, title: '斜体' },
  { name: 'underline', icon: Underline, title: '下划线' },
  { name: 'strike', icon: Strikethrough, title: '删除线' },
]
function attrs() {
  void props.tick
  return props.editor?.getAttributes('textStyle') || {}
}
function active(mark: string) {
  void props.tick
  return props.editor?.isActive(mark)
}
function size(e: Event) {
  const input = e.target as HTMLInputElement
  const n = parseFloat(input.value)
  if (!Number.isFinite(n) || n < 5 || n > 96) {
    input.value = String(props.layout.size)
    return
  }
  props.editor
    ?.chain()
    .focus()
    .setFontSize(n + 'pt')
    .run()
}
const alignment = [
  ['left', '左对齐', AlignLeft],
  ['center', '居中', AlignCenter],
  ['right', '右对齐', AlignRight],
  ['justify', '两端对齐', AlignJustify],
] as const
function paint(e: Event, highlight = false) {
  const value = (e.target as HTMLInputElement).value
  const chain = props.editor?.chain().focus()
  if (highlight) chain?.setBackgroundColor(value).run()
  else chain?.setColor(value).run()
}
function table(action: string) {
  const chain = props.editor?.chain().focus() as any
  if (chain) chain[action]().run()
}
</script>
<template>
  <div class="format-bar" v-if="chosen.meta">
    <select
      class="font-pick"
      aria-label="字体"
      :value="attrs().fontFamily || (chosen.kind === 'heading' ? layout.heading : layout.font)"
      @change="
        editor
          ?.chain()
          .focus()
          .setFontFamily(($event.target as HTMLSelectElement).value)
          .run()
      "
    >
      <option v-for="f in fonts" :key="f" :value="f" :style="{ fontFamily: f }">{{ f }}</option>
    </select>
    <input
      class="point-pick"
      aria-label="字号"
      list="font-sizes"
      title="输入 5 至 96 磅，或选择中文字号"
      :value="
        attrs().fontSize?.replace('pt', '') ||
        (chosen.kind === 'heading' ? layout.headingSize - chosen.heading_level + 1 : layout.size)
      "
      @focus="($event.target as HTMLInputElement).select()"
      @change="size"
      @keydown.enter="($event.target as HTMLInputElement).blur()"
    />
    <datalist id="font-sizes">
      <option v-for="[s, n] in sizes" :key="n" :value="n">{{ s }}</option>
    </datalist>
    <button
      class="icon"
      v-for="t in tools"
      :class="{ on: active(t.name) }"
      :key="t.name"
      :title="t.title"
      @mousedown.prevent
      @click="editor?.chain().focus().toggleMark(t.name).run()"
    >
      <component :is="t.icon" />
    </button>
    <label class="ink-tool" title="文字颜色" :style="{ '--swatch': attrs().color || '#303c54' }"
      ><ALargeSmall /><input aria-label="文字颜色" type="color" value="#345be7" @change="paint($event)"
    /></label>
    <label
      class="ink-tool"
      title="高亮颜色"
      :style="{ '--swatch': attrs().backgroundColor || '#ffe66b' }"
      ><Highlighter /><input
        aria-label="高亮颜色"
        type="color"
        value="#fff07a"
        @change="paint($event, true)"
    /></label>
    <button
      class="icon"
      title="清除文字格式"
      @mousedown.prevent
      @click="editor?.chain().focus().unsetAllMarks().run()"
    >
      <RemoveFormatting />
    </button>
    <span class="vertical"></span>
    <button
      class="icon"
      v-for="[key, name, icon] in alignment"
      :key="key"
      :class="{ on: (chosen.meta.align || 'left') === key }"
      :title="name"
      @mousedown.prevent
      @click="chosen.meta.align = key"
    >
      <component :is="icon" />
    </button>
    <ElPopover trigger="click" placement="bottom-end" :width="278"
      ><template #reference
        ><button class="icon" title="段落设置"><Settings2 /></button
      ></template>
      <div class="studio-form">
        <h3>段落设置</h3>
        <div class="layout-grid">
          <label
            >行距倍数<input
              type="number"
              step=".1"
              min="1"
              max="3"
              :placeholder="String(layout.line)"
              v-model.number="chosen.meta.line"
          /></label>
          <label
            >首行缩进（字）<input type="number" min="0" max="8" v-model.number="chosen.meta.indent"
          /></label>
          <label
            >段前（磅）<input type="number" min="0" max="72" v-model.number="chosen.meta.before"
          /></label>
          <label
            >段后（磅）<input type="number" min="0" max="72" v-model.number="chosen.meta.after"
          /></label>
        </div></div
    ></ElPopover>
  </div>
  <div v-if="chosen.kind === 'table'" class="table-tools">
    <button
      v-for="(name, cmd) in {
        addRowAfter: '插入行',
        addColumnAfter: '插入列',
        deleteRow: '删除行',
        deleteColumn: '删除列',
        mergeCells: '合并',
        splitCell: '拆分',
      }"
      :key="cmd"
      @mousedown.prevent
      @click="table(cmd)"
    >
      {{ name }}
    </button>
    <small>拖选多个单元格可合并</small>
  </div>
</template>
