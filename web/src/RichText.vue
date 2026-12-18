<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, toRaw } from 'vue'
import { Editor, Node, type JSONContent } from '@tiptap/core'
import StarterKit from '@tiptap/starter-kit'
import { TextStyle, Color, BackgroundColor, FontFamily, FontSize } from '@tiptap/extension-text-style'
import { TableKit } from '@tiptap/extension-table'
import { ElMessage } from 'element-plus'
import type { Block } from './store'
import { editorContent } from './citations'
const props = defineProps<{ block: Block; locked?: boolean; numbers: Map<number, number> }>()
const emit = defineEmits<{
  activate: [Editor]
  upload: [File]
  change: [JSONContent, string]
  cite: [number, HTMLElement]
}>()
const host = ref<HTMLElement>()
let editor: Editor
const value = () => editorContent(toRaw(props.block))
// 只存语料版本，不存易变的显示编号。引用是独立节点，编辑前面的文字不会移动其绑定。
const Citation = Node.create({
  name: 'citation',
  group: 'inline',
  inline: true,
  atom: true,
  selectable: false,
  addAttributes: () => ({ versionId: { default: null } }),
  renderHTML: ({ node }) => ['sup', {}, '[' + props.numbers.get(node.attrs.versionId) + ']'],
  renderText: () => '',
  addNodeView() {
    return ({ node }) => {
      const id = node.attrs.versionId
      const dom = document.createElement('button')
      dom.type = 'button'
      dom.className = 'citation-link'
      dom.contentEditable = 'false'
      const stop = watch(
        () => props.numbers.get(id),
        (n) => {
          dom.textContent = '[' + n + ']'
          dom.title = '跳转到参考文献 [' + n + ']'
          dom.setAttribute('aria-label', dom.title)
        },
        { immediate: true },
      )
      dom.onmousedown = (event) => event.preventDefault()
      dom.onclick = (event) => {
        event.stopPropagation()
        emit('cite', id, dom)
      }
      return { dom, stopEvent: () => true, ignoreMutation: () => true, destroy: stop }
    }
  },
})
onMounted(() => {
  editor = new Editor({
    element: host.value,
    editable: !props.locked,
    extensions: [
      StarterKit.configure({
        heading: false,
        blockquote: false,
        bulletList: false,
        code: false,
        codeBlock: false,
        horizontalRule: false,
        link: false,
        listItem: false,
        listKeymap: false,
        orderedList: false,
        trailingNode: false,
        undoRedo: false,
      }),
      TextStyle,
      Color,
      BackgroundColor,
      FontFamily,
      FontSize,
      ...(props.block.kind === 'paragraph' ? [Citation] : []),
      ...(props.block.kind === 'table' ? [TableKit] : []),
    ],
    content: value(),
    enableInputRules: false,
    enablePasteRules: false,
    editorProps: {
      attributes: {
        role: 'textbox',
        'aria-label':
          props.block.kind === 'heading'
            ? '小节标题'
            : props.block.kind === 'table'
              ? '表格'
              : '段落正文',
      },
      handlePaste(view, event) {
        const file = Array.from(event.clipboardData?.files || []).find((f) =>
          f.type.startsWith('image/'),
        )
        if (file) {
          emit('upload', file)
          return true
        }
        const plain = event.clipboardData?.getData('text/plain')
        if (plain) {
          view.dispatch(view.state.tr.insertText(plain.replace(/\r\n?/g, '\n')))
          return true
        }
        return true
      },
      handleDrop(_view, event) {
        const file = event.dataTransfer?.files[0]
        if (file) emit('upload', file)
        return true
      },
    },
    onFocus: ({ editor }) => emit('activate', editor),
    onSelectionUpdate: ({ editor }) => {
      if (editor.isFocused) emit('activate', editor)
    },
    onUpdate: ({ editor }) => {
      const text = editor.getText({ blockSeparator: '\n' })
      if (text.length > 100000) ElMessage.warning('请拆分过长的段落，单块上限十万字')
      emit('change', editor.getJSON(), text)
    },
  })
})
watch([() => props.block.meta?.rich, () => props.block.meta?.refs], () => {
  if (editor && JSON.stringify(value()) !== JSON.stringify(editor.getJSON()))
    editor.commands.setContent(value(), { emitUpdate: false })
})
onBeforeUnmount(() => editor?.destroy())
defineExpose({ instance: () => editor })
</script>
<template>
  <div
    ref="host"
    class="rich-text"
    :class="{ 'rich-empty': !block.content && !locked && block.kind !== 'table' }"
    :data-hint="block.meta?.hint || (block.kind === 'heading' ? '输入小节标题…' : '输入正文…')"
  ></div>
</template>
