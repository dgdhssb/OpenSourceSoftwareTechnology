"""从仓库内公开示例重新创建操作手册中的演示，不依赖原作者的数据库。"""
from hashlib import sha256
from pathlib import Path

from .materials import import_file
from .models import Collection, Document, Entry, Material, Picture, Template
from .schemas import DocInput, EntryInput, LibraryInput, TemplateInput
from .service import set_collection, set_document, set_entry, set_template
from .studio import picture_data


def _paragraph(lines):
    # 教学示范中句末编号按首次出现排序。测试也覆盖同段重复引用。
    content = []
    for text, ids in lines:
        content.append({"type": "text", "text": text})
        content.extend({"type": "citation", "attrs": {"versionId": v}} for v in ids)
    return dict(kind="paragraph", content="".join(t for t, _ in lines),
                meta=dict(rich={"type": "doc", "content": [{"type": "paragraph", "content": content}]}))


def add_course_demo(db):
    examples = Path(__file__).resolve().parents[1] / "examples"
    library = Collection()
    set_collection(db, library, LibraryInput(
        name="全国研发投入（2020—2025）",
        description="按全国总量、基础研究、企业研发整理六份公报数据卡，用于练习摘录与版本追踪。"))
    years = range(2020, 2026)
    author = "国家统计局、科学技术部、财政部"
    ids = {}
    for year in years:
        file = examples / "年度数据卡" / f"{year}年全国研发投入数据卡.txt"
        mid = import_file(db, file.name, file.read_bytes())["id"]
        material = db.get(Material, mid)
        material.author = author
        section = material.sections[0]
        link = section.split("原始公报")[-1].strip()
        lines = [line for line in section.splitlines() if line.startswith(f"{year}年，")]
        if len(lines) != 3 or not link.startswith("https://www.stats.gov.cn/"):
            raise ValueError(f"{year} 年数据卡的行数或来源不正确")
        for label, text, locator in zip(("全国总量", "基础研究", "企业研发"), lines,
                                        ("第一部分，总量段", "第二部分，基础研究段", "第三部分，企业研发段")):
            spec = EntryInput(
                collection_id=library.id, title=f"{year}年{label}",
                source=dict(text=text, source_title=f"{year}年全国科技经费投入统计公报（数据整理）",
                            locator=locator, author=author, source_ref=link),
                origin=dict(material_id=mid, page=1, excerpt=text,
                            start=len(section.split(text, 1)[0].encode("utf-16-le")) // 2),
                notes=dict(tags=[label, str(year)], favorite=year >= 2024 and label != "企业研发"))
            entry = Entry()
            set_entry(db, entry, spec)
            ids[year, label] = entry.current_version_id
            if year == 2025 and label == "全国总量":
                latest, latest_spec = entry, spec

    set_template(db, Template(), TemplateInput(
        name="研发投入年度对比简报", desc="按指标对比两年研发投入和基础研究占比。",
        sections=["全国研发经费", "基础研究占比"], insert=0, levels=[1, 1], images=[0, 0],
        hints=["比较两年的经费总量及同比增速。", "比较金额和占比，区分百分比与百分点。"]))
    set_document(db, Document(), DocInput(title="全国研发经费六年摘录（归档）", blocks=[
        dict(kind="quote", entry_version_id=ids[y, "全国总量"]) for y in years]))
    latest_spec.source.locator = "第一部分第1段（全国总量）"
    set_entry(db, latest, latest_spec)
    ids[2025, "全国总量"] = latest.current_version_id

    png = picture_data((examples / "全国研发经费趋势.png").read_bytes())
    picture = Picture(data=png, digest=sha256(png).hexdigest())
    db.add(picture)
    db.flush()
    set_document(db, Document(), DocInput(
        title="2024与2025年全国研发投入对比", layout=dict(margin=18),
        blocks=[
            dict(kind="heading", content="全国研发经费"),
            _paragraph([
                ("2024年，全国研发经费为36326.8亿元，同比增长8.9%。", [ids[2024, "全国总量"]]),
                ("2025年，全国研发经费增至39288.2亿元，同比增长8.2%。", [ids[2025, "全国总量"]]),
            ]),
            dict(kind="image", content="六年全国研发经费变化",
                 meta=dict(image=picture.id, width=70, source="据六年全国科技经费投入统计公报整理")),
            dict(kind="heading", content="基础研究占比"),
            _paragraph([
                ("2024年，基础研究经费为2500.9亿元，占全国研发经费的6.88%。", [ids[2024, "基础研究"]]),
                ("2025年，基础研究经费为2834.6亿元，占比升至7.21%。", [ids[2025, "基础研究"]]),
                ("两年占比相差0.33个百分点。", [ids[2024, "基础研究"], ids[2025, "基础研究"]]),
            ]),
        ]))
