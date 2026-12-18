import test, { after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
globalThis.location = { hash: '' }
globalThis.window = { addEventListener() {} }
const { readRecords, exportRecords } = await server.ssrLoadModule('/src/biblio.ts')
const { state, occurrences, uses, atLocation } = await server.ssrLoadModule('/src/store.ts')
const { claims, measurements, inspectClaim, summary } =
  await server.ssrLoadModule('/src/evidence.ts')
const { draftContent } = await server.ssrLoadModule('/src/citations.ts')
const drafting = await server.ssrLoadModule('/src/drafting.ts')
const chart = await server.ssrLoadModule('/src/chartData.ts')
test('无需引用可独立写作，切换时保留原引用但不发送或输出', () => {
  const p = { keep: true, sentences: [{ text: '独立总结。', ids: [17], issues: ['待核实'] }] }
  const s = { title: '总结', mode: 'none', ids: [17], paragraphs: [p], limit: 3, hint: '' }
  const restored = drafting.restoreSection(s)
  assert.equal(restored.mode, 'none')
  assert.equal(drafting.readyForDraft({ ...restored, ids: [] }), true)
  const { chapters, ids } = drafting.allocation([restored], [17, 19])
  assert.deepEqual(ids, [])
  assert.deepEqual(chapters[0].refs, [])
  assert.deepEqual(drafting.stats(restored, [17]).errors, [])
  assert.deepEqual(drafting.outputLines(restored, p)[0].ids, [])
  assert.deepEqual(drafting.outputLines({ ...restored, mode: 'strict' }, p)[0].ids, [17])
  assert.deepEqual(drafting.unpack({ text: '新句。', refs: [1] }, [17], chapters[0]).ids, [])
})
test('前文只发更早章节的最新保留段落，重排、取消保留和关闭开关立即生效', () => {
  const chapter = (title, text) => ({
    title,
    hint: '',
    mode: 'none',
    ids: [],
    paragraphs: [
      { keep: true, sentences: [{ text, ids: [] }] },
      { keep: false, sentences: [{ text: '备选稿', ids: [] }] },
    ],
  })
  const a = chapter('甲', '甲正文。'),
    b = chapter('乙', '乙正文。'),
    c = chapter('丙', '丙正文。')
  const plan = [a, b, c]
  const context = () => drafting.allocation([b], [], plan, true).previous
  assert.deepEqual(context(), [{ title: '甲', position: 1, text: '甲正文。', pending: false }])
  a.paragraphs[0].sentences[0].text = '已编辑。'
  assert.equal(context()[0].text, '已编辑。')
  a.paragraphs[0].keep = false
  assert.deepEqual(context(), [])
  plan.reverse()
  assert.equal(context()[0].text, '丙正文。')
  assert.equal(drafting.allocation([b], [], plan, false).previous, undefined)
  const batch = drafting.allocation([c, a], [], plan, true)
  assert.deepEqual(
    batch.previous.map((s) => s.title),
    ['乙'],
  )
  assert.deepEqual(
    batch.chapters.map((s) => s.position),
    [1, 3],
  )
})
const { allocation, unpack, restoreSection, pending, stats } =
  await server.ssrLoadModule('/src/drafting.ts')
test('严格引用和智能扩展均允许段中穿插无引用句，仅为有依据的句子编号', () => {
  for (const mode of ['strict', 'expand']) {
    const pool = [17, 19]
    const s = { title: '方法', hint: '', mode, ids: [17], limit: 1, paragraphs: [] }
    const { ids, chapters } = allocation([s], pool)
    const lines = [
      { text: '先看路网。', refs: [], issues: ['本句缺少引用，请选择依据'] },
      { text: '模型聚合邻域特征。', refs: [1] },
      { text: '接下来讨论时延。', refs: [] },
      { text: '短期误差较小。', refs: [1] },
    ].map((line) => unpack(line, ids, chapters[0]))
    const p = { keep: true, sentences: lines }
    s.paragraphs.push(p)
    assert.deepEqual(stats(s, pool).errors, [])
    assert.equal(stats(s, pool).unresolved, 0)
    assert.equal(drafting.preceding([s], pool, 1)[0].pending, false)
    const doc = draftContent(drafting.outputLines(s, p))
    assert.deepEqual(
      doc.content[0].content.map((n) => n.text ?? n.attrs.versionId),
      ['先看路网。', '模型聚合邻域特征。', 17, '接下来讨论时延。', '短期误差较小。', 17],
    )
    lines[1].ids = []
    assert.deepEqual(stats(s, pool).errors, [])
    lines[3].ids = []
    assert.equal(stats(s, pool).unresolved, 0)
    assert.match(stats(s, pool).errors[0], /核心依据/)
  }
})
test('旧草稿只消除空引用提示，保留异常编号与手写编号警告', () => {
  const s = restoreSection({
    ids: [17],
    paragraphs: [
      {
        keep: true,
        sentences: [
          { text: '过渡。', ids: [], issues: ['本句缺少引用，请选择依据'] },
          {
            text: '需核实。',
            ids: [],
            issues: ['本句缺少引用', '材料 9 不在本节允许范围内，未引用'],
          },
          { text: '手写编号[1]。', ids: [] },
          { text: '有效。', ids: [17] },
        ],
      },
    ],
  })
  const [first, second] = s.paragraphs[0].sentences
  assert.deepEqual(first.issues, [])
  assert.deepEqual(second.issues, ['材料 9 不在本节允许范围内，未引用'])
  assert.equal(stats(s, [17]).unresolved, 2)
})
test('旧草稿默认严格引用，批量起草分别计算本节的材料编号', () => {
  const s = restoreSection({ title: '严格', hint: '', ids: [21], paragraphs: [] })
  const e = { ...s, title: '扩展', mode: 'expand', ids: [19] }
  const pool = [17, 19, 21]
  assert.equal(s.mode, 'strict')
  assert.equal(s.limit, 3)
  assert.deepEqual(allocation([s], pool).ids, [21])
  const { ids, chapters } = allocation([s, e], pool)
  assert.deepEqual(ids, [21, 19, 17])
  assert.deepEqual(chapters[0].extra, [])
  assert.deepEqual(chapters[1].extra, [3, 1])
  assert.deepEqual(chapters[1].refs, [2])
  const cross = unpack({ text: '这一句。', refs: [2] }, ids, chapters[0])
  assert.deepEqual(cross.ids, [])
  assert.ok(pending(s, cross, pool).length)
})
test('审核后刷新可恢复，切回严格模式拦截补充依据，未选段落不计入统计', () => {
  const pool = [17, 19, 21]
  const s = { title: '扩展', hint: '', mode: 'expand', limit: 1, ids: [19], paragraphs: [] }
  const { ids, chapters } = allocation([s], pool)
  const t = unpack(
    { text: '对比结果。', refs: [1, 2], reasons: { 2: '对比基准' } },
    ids,
    chapters[0],
  )
  assert.equal(t.reasons[17], '对比基准')
  assert.deepEqual(t.suggested, [17])
  s.paragraphs = [
    { keep: true, sentences: [t, t] },
    { keep: false, sentences: [{ text: '待核', ids: [] }] },
  ]
  assert.equal(stats(s, pool).unresolved, 2)
  t.accepted = [17]
  const loaded = restoreSection(JSON.parse(JSON.stringify(s)))
  assert.deepEqual(stats(loaded, pool).errors, [])
  assert.deepEqual(stats(loaded, pool).extra, [17])
  assert.equal(stats({ ...loaded, mode: 'strict' }, pool).unresolved, 2)
  assert.equal(stats(loaded, [19]).unresolved, 2)
})
test('跨多版保留内容也要检查补充上限与核心依据', () => {
  const s = {
    mode: 'expand',
    ids: [19],
    limit: 1,
    paragraphs: [17, 21].map((id) => ({
      keep: true,
      sentences: [{ text: '结论。', ids: [id], accepted: [id] }],
    })),
  }
  const result = stats(s, [17, 19, 21])
  assert.equal(result.errors.length, 2)
  assert.deepEqual(result.unused, [19])
})
const versions = [1, 2].map((id) => ({
  id,
  entry_id: id,
  author: '作者甲；作者乙',
  source_title: '研究报告' + id,
  locator: '第2页',
  publication: { kind: 'journal', journal: '中文期刊', doi: '10.1000/example', year: '2025' },
  source_ref: '',
  text:
    id === 1
      ? '2020年，基础研究经费为1467亿元，占比为6.01%。'
      : '2025年，基础研究经费为2834.6亿元，占比为7.21%。',
}))
const sentences = [
  { text: '2020年至2025年，基础研究经费翻倍有余。', ids: [1, 2] },
  { text: '2025年占比为7.21%。', ids: [2] },
  { text: '增长了50%。', ids: [] },
]
const block = {
  kind: 'paragraph',
  content: sentences.map((s) => s.text).join(''),
  meta: { refs: [1, 2], rich: draftContent(sentences) },
}
state.value = {
  ...state.value,
  versions,
  entries: versions.map((v) => ({ id: v.id, title: v.text.slice(0, 5) + '基础研究' })),
  documents: [{ id: 9, blocks: [block] }],
}

for (const format of ['bibtex', 'ris'])
  test(format + ' 保留多条中文题录和唯一标识', () => {
    const file = exportRecords(versions, format)
    assert.ok(file.includes('trace1') && file.includes('trace2'))
    const result = readRecords(file)
    assert.equal(result.length, 2)
    for (const [i, r] of result.entries()) {
      const original = versions[i]
      assert.equal(r.source_title, original.source_title)
      assert.equal(r.author, original.author)
      for (const field of ['doi', 'year', 'journal'])
        assert.equal(r.publication[field], original.publication[field])
    }
  })
test('图谱保留同一段落的重复引用及跳转位置', () => {
  assert.deepEqual(occurrences(block), [1, 2, 2])
  assert.deepEqual(uses(2).map(atLocation), ['editor/9/0/2/1', 'editor/9/0/2/2'])
  assert.deepEqual(
    claims([block]).map((c) => c.ids),
    [[1, 2], [2], []],
  )
})
test('检查翻倍、缺引用和小数，采纳后数值能通过核查', () => {
  const [first, second, third] = claims([block])
  const [issue] = inspectClaim(first)
  assert.equal(issue.topic, '计算不符')
  assert.match(issue.suggestion, /基础研究经费.*93\.22%/)
  assert.deepEqual(inspectClaim({ ...first, text: issue.suggestion }), [])
  assert.deepEqual(inspectClaim(second), [])
  assert.equal(inspectClaim(third)[0].topic, '缺少引用')
})
test('图表区分金额和占比，差值以百分点显示', () => {
  const rows = versions.flatMap(measurements)
  assert.match(summary(rows.filter((r) => r.unit === '亿元')), /增加1367\.6亿元，增长93\.22%/)
  assert.match(summary(rows.filter((r) => r.unit === '%')), /增加1\.2个百分点/)
  assert.deepEqual(inspectClaim({ ...claims([block])[0], text: '占比区间为6.01%-7.21%。' }), [])
})

const pe =
  '在同一张 PeMS 表中，15 分钟预测时 Graph WaveNet 的 MAE 为 1.30，GMAN 为 1.34。到 1 小时，两者分别为 1.95 和 1.86。'
const data = chart.markSources([
  { id: 47, text: pe },
  { id: 66, text: 'PeMS04 的 MAE 为 18.321。' },
])
const reply = {
  refs: [1, 2],
  text: [
    '1|D1|1.30|MAE|未注明|PeMS 速度|Graph WaveNet|15 分钟',
    '1|D2|1.34|MAE|未注明|PeMS 速度|GMAN|15 分钟',
    '1|D3|1.95|MAE|未注明|PeMS 速度|Graph WaveNet|1 小时',
    '1|D4|1.86|MAE|未注明|PeMS 速度|GMAN|1 小时',
    '2|D5|18.321|MAE|未注明|PeMS04 速度|PDFormer|1 小时',
  ].join('\n'),
}
const extracted = chart.parseAnnotations(reply, data)
test('图表只标注观测数字，保留来源版本、重复值的位置和小数位', () => {
  assert.deepEqual(
    data[0].points.map((p) => p.raw),
    ['1.30', '1.34', '1.95', '1.86'],
  )
  assert.deepEqual(
    data[1].points.map((p) => p.raw),
    ['18.321'],
  )
  const [s] = chart.markSources([
    {
      id: 4,
      text: '2020年，表 1（PDF 第 6 页），图2，Fig. 3，[4]，15 分钟、1 小时，STGCN 在 PeMS08 的 MAE 为 1.30 和 1.30，doi 10.1609/aaai.v34i01.5477',
    },
  ])
  assert.deepEqual(
    s.points.map((p) => p.raw),
    ['1.30', '1.30'],
  )
  for (const p of s.points) assert.equal(s.text.slice(p.offset, p.offset + p.raw.length), p.raw)
  assert.equal(extracted.rejected, 0)
  assert.deepEqual(
    extracted.rows.map((r) => r.id),
    [47, 47, 47, 47, 66],
  )
  assert.equal(chart.annualAmounts(data).length, 0)
})
test('拒收无效标记、越界或错配的材料编号、编造的数值与同一标记的矛盾解释', () => {
  const first = reply.text.split('\n')[0]
  for (const text of [
    first.replace('1.30', '11.30'),
    first.replace('D1', 'D5'),
    first.replace('D1', 'D0'),
    first.replace('1|D', '2|D'),
    '回复不符合格式',
    first + '\n' + first.replace('MAE', 'MAPE'),
  ]) {
    assert.deepEqual(chart.parseAnnotations({ text, refs: [1, 2] }, data).rows, [])
  }
  assert.equal(chart.parseAnnotations({ text: first, refs: [2] }, data).rows.length, 0)
})
test('不同指标、数据集、单位、时长分组。单位未知时不得跨篇合并', () => {
  const [a, b, c, d, e] = extracted.rows
  assert.equal(chart.groupsOf(extracted.rows, 'object').length, 3)
  assert.equal(chart.groupsOf(extracted.rows, 'period').length, 3)
  assert.equal(chart.groupsOf(extracted.rows, 'matrix').length, 2)
  assert.equal(chart.compareError([a, b], 'object'), '')
  assert.equal(chart.compareError([a, c], 'period'), '')
  assert.notEqual(chart.compareError([a, d], 'object'), '')
  assert.notEqual(chart.compareError([b, { ...b, token: 'D21' }], 'object'), '')
  assert.notEqual(chart.compareError([a, { ...b, metric: 'RMSE' }], 'object'), '')
  assert.notEqual(chart.compareError([a, { ...b, unit: '%' }], 'object'), '')
  assert.notEqual(chart.compareError([a, { ...b, id: e.id }], 'object'), '')
  assert.notEqual(chart.compareError([a, { ...c, period: '2021年' }], 'period'), '')
  assert.equal(
    chart.parseAnnotations({ text: reply.text.replaceAll('未注明', 'mph'), refs: [1] }, data)
      .rows[0].unit,
    '未注明',
  )
  assert.notEqual(chart.compareError([a, b, c], 'matrix'), '')
  assert.equal(chart.compareError([a, b, c, d], 'matrix'), '')
  assert.deepEqual(
    chart.toRows([c, a], 'period').map((r) => r.raw),
    ['1.30', '1.95'],
  )
  assert.ok(chart.pieError([a, b], 'object'))
})
test('年度经费仅从完整表达提取，排除年份、增长率和百分比误配', () => {
  const annual = chart.markSources([
    { id: 35, text: '2025年，全国研发经费为39288.2亿元，比上年增长8.2%。' },
    { id: 31, text: '2024年，全国研发经费为36326.8亿元，比上年增长8.9%。' },
  ])
  const items = chart.annualAmounts(annual)
  assert.deepEqual(
    chart.toRows(items, 'period').map((r) => r.value),
    [36326.8, 39288.2],
  )
  assert.equal(chart.compareError(items, 'period'), '')
  assert.equal(
    chart.parseAnnotations({ refs: [1], text: '1|D2|8.2|研发经费|亿元|全国|总量|2025年' }, annual)
      .rows.length,
    0,
  )
  const parts = items.map((r, i) => ({
    ...r,
    metric: '经费占比',
    object: String(i),
    period: '2025年',
    unit: '%',
    suffix: '%',
    value: i ? 40 : 60,
  }))
  assert.equal(chart.pieError(parts, 'object'), '')
  assert.ok(chart.pieError([...parts, parts[0]], 'object'))
})
