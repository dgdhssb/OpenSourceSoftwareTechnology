import { computed, ref } from 'vue'
import { current, state, type Block, type Entry, type Preset, type Layout } from './store'

// 示例是可选的练习材料，只有用户主动选择时才会写入本地资料库。
export const samples = [
  {
    name: '校园 GNSS 定位实验记录（模拟）',
    text: `校园 GNSS 定位实验记录
课程练习组　模拟数据，仅供练习摘录与版本管理

一、研究问题

在同一校园内，建筑物遮挡会怎样影响静态定位结果？实验组选择操场中央和教学楼北侧两个观测点，对比定位偏差的分布。

二、观测方法

两次观测均使用同一台接收机，采样间隔为 1 秒，每个点连续记录 15 分钟。观测前先对照测量记录核对参考坐标，再按相同的规则计算水平偏差。

三、实验记录

模拟样本中，操场观测点的水平偏差中位数为 0.8 米，教学楼北侧为 2.3 米。两处的有效样本数分别为 893 和 861。

教学楼北侧的偏差随时间波动较大。复核时应检查遮挡方向、卫星分布和观测时间，避免把差异全部归因于一个因素。

四、讨论

两个点位不足以代表整个校园。下一轮可增加不同朝向的点位，并在不同时段重复观测，检查结果是否稳定。`,
  },
  {
    name: '开源社区贡献指南（示例）',
    text: `开源社区贡献指南
示例项目维护组　虚构的课程材料

一、提出变更

提交代码前，贡献者应搜索现有议题。如果同一问题已经有人报告，可在原议题补充环境信息、实际结果和最小复现步骤。

二、代码评审

每次合并请求只解决一个独立问题。涉及行为变化时，应同时更新使用说明和测试用例。评审人应在合并前说明尚未验证的场景。

三、质量检查

合并前应运行单元测试和集成测试。修复缺陷时，先编写能重现问题的测试，再提交修复代码。

四、发布记录

发布说明应列出用户可感知的变化。若配置项发生调整，应给出旧版配置和新版配置的对应关系，便于用户迁移。`,
  },
]
const builtins = [
  { name: '空白文档', sections: [], insert: 0, desc: '从空白页开始，按所选顺序插入引用。' },
  {
    name: '文献综述',
    sections: ['研究背景', '已有研究与证据', '方法比较与局限', '结论与展望'],
    insert: 1,
    desc: '围绕研究问题归纳文献，比较证据与局限。',
  },
  {
    name: '实验报告',
    sections: ['实验目的', '实验环境与方法', '结果与分析', '讨论与总结'],
    insert: 2,
    desc: '按实验流程组织正文，集中呈现数据和分析。',
  },
  {
    name: '开题报告',
    sections: ['选题背景与意义', '研究现状', '研究内容与技术路线', '进度安排与预期成果'],
    insert: 1,
    desc: '从背景到方案，搭建开题报告提纲。',
  },
  {
    name: '阅读笔记',
    sections: ['阅读目的', '关键摘录', '个人思考', '待核实的问题'],
    insert: 1,
    desc: '区分原文、个人理解和需要继续查证的问题。',
  },
]

export const fonts = [
  '宋体',
  '黑体',
  '仿宋',
  '楷体',
  '微软雅黑',
  '等线',
  'Times New Roman',
  'Arial',
  'Calibri',
]
export const sizes = [
  ['初号', 42],
  ['小初', 36],
  ['一号', 26],
  ['小一', 24],
  ['二号', 22],
  ['小二', 18],
  ['三号', 16],
  ['小三', 15],
  ['四号', 14],
  ['小四', 12],
  ['五号', 10.5],
  ['小五', 9],
  ['六号', 7.5],
  ['小六', 6.5],
  ['七号', 5.5],
  ['八号', 5],
] as const
export const defaults: Layout = {
  refStyle: 'trace',
  refPattern: '{作者}. {标题}. {年份}. {位置}. {链接}',
  font: '宋体',
  size: 12,
  heading: '黑体',
  headingSize: 16,
  indent: 0,
  line: 1.5,
  paper: 'A4',
  margin: 25,
  header: '',
  footer: '',
  pages: false,
}
builtins.push(
  {
    name: '毕业论文',
    desc: '梳理研究问题、方法与主要贡献。',
    sections: ['摘要', '绪论', '相关工作', '研究方法', '实验与分析', '结论与展望', '致谢'],
    insert: 2,
  },
  {
    name: '项目申请书',
    desc: '围绕需求、目标和实施条件组织申请材料。',
    sections: ['项目概述', '立项依据', '研究目标', '实施方案', '工作进度', '经费预算', '预期成果'],
    insert: 1,
  },
)
export function normalize(p: Partial<Preset>): Preset {
  const sections = p.sections || []
  return {
    name: p.name || '',
    desc: p.desc || '',
    insert: Math.max(0, Math.min(p.insert || 0, sections.length - 1)),
    layout: { ...defaults, ...p.layout },
    sections: [...sections],
    levels: sections.map((_, i) => p.levels?.[i] || 1),
    hints: sections.map((_, i) => p.hints?.[i] || ''),
    images: sections.map((_, i) => p.images?.[i] || 0),
  }
}
export const templates = computed(() => [
  ...builtins.map((v, i) => ({ ...normalize(v), key: 'base' + i, id: 0 })),
  ...state.value.templates
    .filter((t) => !t.deleted_at)
    .map((t) => ({ ...normalize({ ...t.config, name: t.name }), id: t.id, key: 'user' + t.id })),
])
export const defaultKey = ref(localStorage.getItem('trace-default') || 'base0')
export const presetIndex = (key = defaultKey.value) =>
  Math.max(
    0,
    templates.value.findIndex((t) => t.key === key),
  )
export const newChoice = ref('')
export function block(kind: Block['kind'], content = '', meta: NonNullable<Block['meta']> = {}): Block {
  return { kind, content, heading_level: 1, entry_version_id: null, meta }
}
export function outline(template: number, records: Entry[]): Block[] {
  const t = templates.value[template]
  const qs = records.map((e) => ({ ...block('quote'), entry_version_id: current(e).id }))
  if (!t.sections.length) return qs
  const blocks: Block[] = []
  t.sections.forEach((title, i) => {
    blocks.push({ ...block('heading', title), heading_level: t.levels[i] })
    if (i === t.insert) blocks.push(...qs)
    blocks.push(block('paragraph', '', { hint: t.hints[i] }))
    for (let n = 0; n < t.images[i]; n++) blocks.push(block('image', '', { width: 80 }))
  })
  return blocks
}
export function paragraphStyle(b: Block, l: Layout) {
  const m = b.meta || {},
    heading = b.kind === 'heading'
  return {
    fontFamily: heading ? l.heading : l.font,
    fontSize: (heading ? Math.max(5, l.headingSize - b.heading_level + 1) : l.size) + 'pt',
    fontWeight: heading ? 'bold' : 'normal',
    textAlign: (m.align || 'left') as any,
    lineHeight: m.line || l.line,
    textIndent: (m.indent ?? (b.kind === 'paragraph' ? l.indent : 0)) + 'em',
    paddingTop: (m.before || 0) + 'pt',
    paddingBottom: (m.after || 0) + 'pt',
  }
}
