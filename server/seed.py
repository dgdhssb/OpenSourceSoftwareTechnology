"""首次运行的虚构演示材料，不含真实论文或外部文件。"""
from datetime import datetime, timedelta, timezone

from .models import Collection, Document, Entry, Version
from .schemas import DocInput, EntryInput, LibraryInput
from .service import set_collection, set_document, set_entry

DATA = [
    ("开源软件技术", "社区协作、许可和项目维护", [
        ("开源社区的协作机制", "项目通过议题收集需求，贡献者在独立分支完成修改后提交合并请求，由维护者审阅。"),
        ("提交前的测试规范", "提交前请运行单元测试。"),
        ("贡献指南的结构", "贡献指南依次说明环境准备、本地调试、测试方法和提交示例。"),
        ("版本发布与变更记录", "每次发布都应提供版本标记和变更记录，列出修复内容、兼容性变化与迁移步骤。"),
        ("开源项目的治理模式", "社区通过公开讨论、维护者评审和提案表决分配项目的决策责任。"),
        ("许可证信息的记录", "依赖清单记录组件名称、使用版本、许可证名称和上游仓库地址。"),
    ]),
    ("自然语言处理", "课程笔记与小型语料实验", [
        ("语料库的构建流程", "本实验将语料构建分为采集、清洗、标注、校验四个步骤，为每条样本保留完整出处。"),
        ("文本分词与规范化", "在分词之前统一标点和空白，同时保留原文与标准化文本之间的位置映射。"),
        ("向量表示与语义检索", "检索模块按相似度排列候选片段，并将片段编号一并交给下游模块。"),
        ("语言模型的评估方法", "本组分别评估生成内容的可读性、引用覆盖率和来源一致性。"),
    ]),
    ("学术写作", "研究方法、引用与文献整理", [
        ("文献引用与溯源原则", "直接引用应保留原文和出处，标明来源的作者、标题及具体位置，便于读者核对。"),
        ("研究综述的组织方式", "先按研究问题整理材料，再比较不同方法所依赖的假设和证据。"),
        ("可复现实验记录", "每组结果都附带输入数据版本、处理步骤、参数及运行环境。"),
    ]),
    ("数据库系统", "数据库课程与实践记录", [
        ("数据版本管理策略", "更新语料时追加一个不可变版本，已有文档继续引用保存时的版本。"),
        ("事务与数据一致性", "新增版本与更新当前版本指针在同一事务中进行，任一步失败时一并回滚。"),
    ]),
]

DOCS = [
    ("开源项目协作与治理研究", [("社区协作机制", [0, 1]), ("治理与发布", [4, 3])],
     "本报告从一次代码提交出发，梳理项目成员如何协作，以及维护者如何组织发布。"),
    ("自然语言处理课程笔记", [("数据准备", [6, 7]), ("检索与评估", [8, 9, 12])],
     "课程实验从构建小规模语料库开始，逐步完成文本处理和检索。"),
    ("语料库构建方法综述", [("资料收集", [6, 10]), ("版本记录", [13])],
     "语料的质量不仅取决于采集范围，也取决于原始记录能否被准确定位。"),
    ("开源软件许可证对比分析", [("调研范围", [5, 2]), ("整理方法", [11, 10])],
     "调研从仓库现有依赖入手，记录需要逐项核对的信息。"),
    ("数据库系统实验报告", [("实验方案", [13, 14]), ("结果校验", [12])],
     "本次实验验证同一条记录发生变化后能否读取历史内容。"),
]


def populate(db):
    start = datetime.now(timezone.utc)

    def earlier(minutes):
        return (start - timedelta(minutes=minutes)).isoformat(timespec="milliseconds")

    entries = []
    for group_id, (name, description, rows) in enumerate(DATA):
        group = Collection()
        set_collection(db, group, LibraryInput(name=name, description=description))
        for pos, (title, text) in enumerate(rows):
            data = EntryInput(title=title, collection_id=group.id, source=dict(
                text=text, author="课程示例组", source_title=name + "学习手册",
                locator=f"第 {pos+1} 节，第 {pos*3+2} 页", source_ref=name + "学习手册.pdf"))
            obj = Entry()
            set_entry(db, obj, data)
            obj.updated_at = earlier([14, 120, 160, 450, 580, 670, 250, 490, 680, 820, 560, 910, 272, 390, 410][len(entries)] + 3000)
            db.get(Version, obj.current_version_id).created_at = obj.updated_at
            entries.append(obj)

    for i, (name, parts, intro) in enumerate(DOCS):
        blocks = [dict(kind="paragraph", content=intro)]
        for heading, refs in parts:
            blocks.append(dict(kind="heading", content=heading))
            blocks.extend(dict(kind="quote", entry_version_id=entries[j].current_version_id) for j in refs)
        doc = Document()
        set_document(db, doc, DocInput(title=name, blocks=blocks))
        doc.updated_at = earlier([8, 76, 245, 1440, 2880][i])

    # 让首次打开第一篇文档的用户可以立即体验旧引用与新版本的比较。
    target = entries[1]
    v = db.get(Version, target.current_version_id)
    set_entry(db, target, EntryInput(title=target.title, collection_id=target.collection_id,
        source=dict(text="提交前请运行单元测试和集成测试。", author=v.author,
                    source_title=v.source_title, source_ref=v.source_ref, locator=v.locator)))
    target.updated_at = earlier(3)
    db.get(Version, target.current_version_id).created_at = target.updated_at
