"""按语料版本格式化文末著录，预览与导出共用。缺少的出版信息不从摘录中的年份猜测。"""

import re
from sqlalchemy import select
from .models import PublicationInfo


def metadata(db, ids):
    return {
        p.version_id: p.fields
        for p in db.scalars(
            select(PublicationInfo).where(PublicationInfo.version_id.in_(ids))
        )
    }


def join(sep, *values):
    return sep.join(x.strip() for x in values if x and x.strip())


def describe(v):
    return "，".join(
        filter(
            None,
            (
                v.author,
                f"《{v.source_title}》",
                v.locator,
                v.source_ref,
                f"语料 E{v.entry_id:03d}",
                f"第 {v.version_no} 版",
            ),
        )
    )


def format_ref(v, info, layout):
    style = layout.get("refStyle", "trace")
    if style == "trace":
        return describe(v)
    title, author, loc = v.source_title.strip(), v.author.strip(), v.locator.strip()
    y, j, vol, issue, pages, pub, place, doi, date = [
        info.get(k, "").strip()
        for k in (
            "year",
            "journal",
            "volume",
            "issue",
            "pages",
            "publisher",
            "place",
            "doi",
            "accessed",
        )
    ]
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi.org/|doi:\s*)", "", doi, flags=re.I)
    link = v.source_ref.strip() if re.match(r"https?://", v.source_ref, re.I) else ""
    url = ("https://doi.org/" + doi) if doi else link
    kind = info.get("kind", "auto")
    if kind == "auto":
        kind = "journal" if j else "web" if link else "report"
    if style == "custom":
        vals = {
            "作者": author,
            "标题": title,
            "链接": v.source_ref,
            "位置": loc,
            "年份": y,
            "期刊": j,
            "卷": vol,
            "期": issue,
            "页码": pages,
            "出版社": pub,
            "出版地": place,
            "DOI": doi,
            "访问日期": date,
        }
        text = re.sub(
            r"\{([^{}]+)\}",
            lambda m: vals.get(m[1], m[0]),
            layout.get("refPattern", ""),
        ).strip()
        return text if re.search(r"\w", text) else title
    volume = vol + (f"({issue})" if issue else "")
    press = join(": ", place, pub)
    if style == "gb":
        code = {
            "journal": "J",
            "web": "EB",
            "book": "M",
            "report": "R",
            "thesis": "D",
            "conference": "C",
        }[kind]
        code += "/OL" if link or kind == "web" else ""
        imprint = join(", ", j or press, y, volume)
        if pages:
            imprint = join(": ", imprint, pages)
        if date:
            imprint += f"[{date}]"
        return join(
            ". ",
            author,
            f"{title}[{code}]",
            imprint,
            loc,
            link,
            "DOI: " + doi if doi and link != url else "",
        )
    if style == "apa":
        lead = join(" ", author or title, f"({y or 'n.d.'})")
        return join(
            ". ",
            lead,
            title if author else "",
            join(", ", j or pub, volume, pages),
            loc,
            url,
        )
    container = join(
        ", ",
        j or press,
        f"vol. {vol}" if vol else "",
        f"no. {issue}" if issue else "",
        f"pp. {pages}" if pages else "",
        y,
        loc,
    )
    return join(
        ". ",
        join(
            ", ",
            author,
            f"“{title}”" if kind in ("journal", "web", "conference") else title,
            container,
        ),
        f"doi: {doi}" if doi else f"[Online]. Available: {link}" if link else "",
    )
