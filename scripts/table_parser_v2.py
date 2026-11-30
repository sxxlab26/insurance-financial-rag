# -*- coding: utf-8 -*-
"""第三阶段第一部分：改进表格解析器。

只读取第二阶段已下载的 4 份 PDF 与原始数据，输出新的 improved 文件，
不覆盖 sample_text.jsonl / sample_tables.jsonl，不下载任何文件。
"""
import csv
import json
import os
import re
from collections import Counter

import pdfplumber

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "data", "raw")
PROCESSED = os.path.join(BASE, "data", "processed")
MANIFEST = os.path.join(BASE, "data", "report_manifest.csv")
OUT_TABLES = os.path.join(PROCESSED, "sample_tables_improved.jsonl")
OUT_COMPARE = os.path.join(PROCESSED, "table_parser_comparison.json")
OUT_STATS = os.path.join(PROCESSED, "table_improvement_stats.json")
OUT_REJECTED = os.path.join(PROCESSED, "table_parser_rejected.jsonl")

COMPANIES = ["中国平安", "中国太保", "中国再保险", "友邦保险"]
KEY_PAGES = {
    "中国平安": [187, 188, 189, 190, 191],
    "中国太保": [158, 159, 160, 161],
    "中国再保险": [152, 153, 154, 155, 156],
    "友邦保险": [154, 155, 156, 157, 158, 159, 160, 161],
}

# 只从报告正文明确写出的单位文字中提取，不从公司名称推断
UNIT_PATTERNS = [
    (re.compile(r"人民币百万元|人民幣百萬元"), "人民币", "百万元"),
    (re.compile(r"人民币千元|人民幣千元"), "人民币", "千元"),
    (re.compile(r"人民币元|人民幣元(?!百|千)"), "人民币", "元"),
    (re.compile(r"百萬美元|百万美元"), "美元", "百万美元"),
]

# 简繁统一后的财务报表标题识别
TITLE_RULES = [
    (re.compile(r"公司资产负债表|公司資產負債表|公司财务状况表|公司財務狀況表"), "公司资产负债表"),
    (re.compile(r"公司利润表|公司利潤表|公司收入表"), "公司利润表"),
    (re.compile(r"公司现金流量表|公司現金流量表"), "公司现金流量表"),
    (re.compile(r"合并资产负债表|合併資產負債表|合并财务状况表|合併財務狀況表"), "资产负债表/财务状况表"),
    (re.compile(r"合并利润表|合併利潤表|合并收入表|合併收入表"), "利润表/收入表"),
    (re.compile(r"合并现金流量表|合併現金流量表"), "现金流量表"),
    (re.compile(r"合并综合收益表|合併綜合收益表|合并全面收入表|合併全面收入表"), "综合收益表/全面收入表"),
    (re.compile(r"合并权益变动表|合併權益變動表"), "权益变动表"),
]

# 非主表但属于重点财务科目的独立短标题
FOCUS_KEYWORDS = [
    "保险服务收入", "保險服務收入", "保险服务费用", "保險服務費用", "保险服务开支", "保險服務開支",
    "投资收益", "投資收益", "保险合同负债", "保險合約負債", "投资回报", "投資回報",
    "利息收入", "利息收益", "净利润", "淨利潤", "营业收入", "營業收入", "营业支出", "營業支出",
]

NUM_TOKEN_RE = re.compile(r"^[（(]?[-–—]?[\d,]+(?:\.\d+)?[）)]?$|^[–—-]+$")
YEAR_LINE_RE = re.compile(r"20\d{2}\s*年|截至|於|12月31日|附註|附注|百萬|百万|人民币|人民幣|千元|(%|％)")


def num_kind(text):
    t = (text or "").strip()
    if not NUM_TOKEN_RE.fullmatch(t):
        return None
    digits = re.sub(r"\D", "", t)
    if t.rstrip().endswith(",") and len(digits) <= 2:
        return "small"  # 附註编号片段，如 "8,"
    if "," in t or "(" in t or "（" in t or len(digits) >= 3 or t in ("–", "—", "-"):
        return "value"
    return "small"


def join_words(words):
    s = ""
    for w in words:
        if s and s[-1].isascii() and w and w[0].isascii():
            s += " "
        s += w
    return s.strip()


def filtered_words(page):
    ws = page.extract_words(use_text_flow=False, keep_blank_chars=False)
    out = []
    for w in ws:
        if w["top"] < 20 or w["top"] > page.height - 30:
            continue
        if w["x0"] > page.width - 30:  # 页边竖排导航/栏外文字
            continue
        out.append(w)
    return out


def group_lines(words, tol=2.5):
    lines = []
    for w in sorted(words, key=lambda x: (x["top"], x["x0"])):
        if lines and abs(lines[-1]["top"] - w["top"]) <= tol:
            lines[-1]["words"].append(w)
            lines[-1]["top"] = sum(x["top"] for x in lines[-1]["words"]) / len(lines[-1]["words"])
        else:
            lines.append({"top": w["top"], "words": [w]})
    for line in lines:
        line["words"].sort(key=lambda x: x["x0"])
        line["text"] = join_words([w["text"] for w in line["words"]])
    lines.sort(key=lambda l: l["top"])
    return lines


def cluster_edges(counter, tol=3.0):
    items = sorted(counter.items())
    clusters = []
    for x, c in items:
        if clusters and x - clusters[-1]["end"] <= tol:
            clusters[-1]["end"] = x
            clusters[-1]["sum"] += c
            clusters[-1]["weighted"] += x * c
        else:
            clusters.append({"start": x, "end": x, "sum": c, "weighted": x * c})
    for cl in clusters:
        cl["center"] = round(cl["weighted"] / cl["sum"], 1)
    return clusters


def detect_columns(lines):
    value_edges = Counter()
    small_edges = Counter()
    for line in lines:
        for w in line["words"]:
            k = num_kind(w["text"])
            x1 = round(w["x1"])
            if k == "value":
                value_edges[x1] += 1
            elif k == "small":
                small_edges[x1] += 1
    raw_anchors = sorted(c["center"] for c in cluster_edges(value_edges) if c["sum"] >= 6)
    # 同一列可能因字体差异出现两个相邻锚点，先合并
    value_anchors = []
    for a in raw_anchors:
        if value_anchors and a - value_anchors[-1] <= 6:
            value_anchors[-1] = round((value_anchors[-1] + a) / 2, 1)
        else:
            value_anchors.append(a)
    if len(value_anchors) < 2:
        return [], None
    note_anchor = None
    for c in cluster_edges(small_edges):
        if c["sum"] >= 5 and c["center"] < min(value_anchors) - 15:
            note_anchor = c["center"]
            break
    return value_anchors, note_anchor


def assign_word(word, anchors, note_anchor, header=False):
    x1 = word["x1"]
    k = num_kind(word["text"])
    if k == "small" and note_anchor is not None:
        if abs(x1 - note_anchor) <= 4.0:
            return 1
        # 附註编号可能被 PDF 拆成 "8," + "24" 两个 word
        if word["text"].rstrip().endswith(",") and note_anchor - 22 <= x1 <= note_anchor:
            return 1
    if k in ("value", "small"):
        for i, a in enumerate(anchors):
            if abs(x1 - a) <= 4.5:
                return i + 2
    if header:
        if note_anchor is not None and abs(x1 - note_anchor) <= 7.0:
            return 1
        for i, a in enumerate(anchors):
            if abs(x1 - a) <= 7.0:
                return i + 2
    return 0


def detect_unit(text):
    for pat, cur, unit in UNIT_PATTERNS:
        if pat.search(text):
            return cur, unit
    return "", ""


def detect_title(text):
    norm = re.sub(r"\s+", "", text)
    for pat, canonical in TITLE_RULES:
        if pat.search(norm):
            return canonical
    return ""


def is_short_heading(text):
    t = text.strip()
    if not t or len(t) > 26:
        return False
    if re.search(r"[。；;]", t) or YEAR_LINE_RE.search(t):
        return False
    return True


def build_page_candidate(page, meta, page_text):
    words = filtered_words(page)
    lines = group_lines(words)
    anchors, note_anchor = detect_columns(lines)
    if len(anchors) < 2:
        return None
    ncol = len(anchors) + 2
    currency, unit = detect_unit(page_text)

    data_idx = []
    for idx, line in enumerate(lines):
        filled = sum(1 for w in line["words"] if assign_word(w, anchors, note_anchor) >= 2)
        if filled >= 1 and line["text"]:
            data_idx.append(idx)
    if not data_idx:
        return None
    first = data_idx[0]

    # 标题：只认数据行之前的独立短行，避免正文关键词误命中
    canonical = ""
    heading = ""
    has_own_heading = False
    for line in reversed(lines[:first]):
        txt = line["text"].strip()
        if line["top"] > 150:
            continue  # 正文中的表格名称引用不是标题
        c = detect_title(txt)
        if c and len(txt) <= 32:
            canonical = c
            break
        if re.match(r"^\d{1,2}[\.、．]", txt):
            has_own_heading = True
        if is_short_heading(txt):
            h = next((k for k in FOCUS_KEYWORDS if k in txt), "")
            if h and not heading:
                heading = h
    title = canonical or heading

    # 表头：仅取数据行之前、包含列信息的短行；按原始顺序拼接
    header = [""] * ncol
    header_lines = []
    for line in lines[:first]:
        txt = line["text"].strip()
        if not txt or len(txt) > 85:
            continue
        if detect_title(txt):
            continue
        if re.search(r"[。；;]", txt):
            continue
        if any(assign_word(w, anchors, note_anchor, header=True) >= 1 for w in line["words"]):
            header_lines.append(line)
    for line in header_lines[-4:]:
        txt = line["text"].strip()
        if re.match(r"^(财务报告|財務報表|财务报告及附注|財務報表及附註)", txt):
            continue  # 页眉，不属于表格
        for w in line["words"]:
            col = assign_word(w, anchors, note_anchor, header=True)
            header[col] = (header[col] + w["text"]).strip()
    for i, h in enumerate(header):
        for pat, _, _ in UNIT_PATTERNS:
            header[i] = pat.sub("", header[i]).strip()
        header[i] = re.sub(r"（除特别注明外，?金额单位均?为?）|（除另有列明外，?金額均以?）", "", header[i]).strip()

    rows = []
    pending_label = ""
    for line in lines:
        cells = [""] * ncol
        has_value = False
        for w in line["words"]:
            col = assign_word(w, anchors, note_anchor)
            cells[col] = (cells[col] + w["text"]).strip()
            if col >= 2:
                has_value = True
        if not has_value:
            text = line["text"].strip()
            if text and is_short_heading(text) and len(text) > 4:
                pending_label = text
            continue
        label = cells[0]
        if len(label) > 85:
            continue
        if not label and pending_label:
            cells[0] = pending_label + cells[0]
            pending_label = ""
        elif label:
            pending_label = ""
        rows.append(cells)

    if len(rows) < 4:
        return None
    two_value_rows = sum(1 for r in rows if sum(1 for c in r[2:] if c) >= 2)
    if two_value_rows < len(rows) * 0.7:
        return None

    quality = "通过" if canonical else "待人工检查"
    issues = []
    if not canonical:
        issues.append("未识别到规范财务报表标题，仅按独立财务科目短标题定位")
    if two_value_rows < len(rows) * 0.85:
        quality = "待人工检查"
        issues.append("部分行缺少两期数值，需人工核对空值行")
    if any(not r[0] for r in rows):
        issues.append("存在无科目名称的数值行")
        if quality == "通过":
            quality = "待人工检查"
    if any(len(r[0]) >= 40 for r in rows):
        quality = "待人工检查"
        issues.append("存在超长科目名称，可能为跨行说明与附註编号混排")
    if has_own_heading and canonical:
        quality = "待人工检查"
        issues.append("附注页内的表格，规范标题来自附注行文，需人工核对归属")
    mdna = ["管理層討論與分析", "管理层讨论与分析", "財務及營運回顧", "财务及营运回顾",
            "业绩综述", "經營業績回顧與分析", "经营业绩回顾与分析"]
    if any(k in page_text for k in mdna):
        quality = "待人工检查"
        issues.append("位于管理层讨论与分析章节，为摘要表而非审计财务报表主表")
    if not any(header[2:]):
        quality = "待人工检查"
        issues.append("表头年份列未识别")

    return {
        "company_name": meta["company_name"],
        "stock_code": meta["stock_code"],
        "report_year": meta["report_year"],
        "report_type": meta["report_type"],
        "table_title": title,
        "canonical_title": canonical,
        "page_numbers": [meta["page_number"]],
        "currency": currency,
        "unit": unit,
        "header": header,
        "rows": rows,
        "extraction_method": "pdfplumber.word_coordinate_reconstruction",
        "quality_status": quality,
        "quality_issues": issues,
        "_anchors": anchors,
        "_note_anchor": note_anchor,
        "_has_own_heading": has_own_heading,
        "_row_count": len(rows),
        "_two_value_rows": two_value_rows,
    }


def same_columns(a, b):
    """按列间距而非绝对横坐标判断，兼容续页版式整体平移。"""
    aa, ba = a["_anchors"], b["_anchors"]
    if len(aa) != len(ba):
        return False
    if not aa:
        return False
    return all(abs((x - aa[0]) - (y - ba[0])) <= 5.0 for x, y in zip(aa, ba))


def merge_cross_page(tables):
    merged = []
    for t in tables:
        if not merged:
            merged.append(t)
            continue
        prev = merged[-1]
        pages = prev["page_numbers"]
        same_page_next = t["page_numbers"][0] == pages[-1] + 1
        title_ok = (
            t["canonical_title"] == prev["canonical_title"]
            and bool(prev["canonical_title"])
        ) or (not t["canonical_title"] and bool(prev["canonical_title"]))
        if same_page_next and same_columns(t, prev) and title_ok and t["_row_count"] >= 3:
            prev["rows"].extend(t["rows"])
            prev["page_numbers"].extend(t["page_numbers"])
            prev["_row_count"] += t["_row_count"]
            prev["_two_value_rows"] += t["_two_value_rows"]
            substantive = [
                i for i in t["quality_issues"]
                if i != "无独立标题的续页，按上一页列结构继承"
            ]
            if substantive and t["quality_status"] == "待人工检查":
                prev["quality_status"] = "待人工检查"
            for iss in t["quality_issues"]:
                if iss not in prev["quality_issues"]:
                    prev["quality_issues"].append(iss)
        else:
            merged.append(t)
    return merged


def main():
    manifest = {}
    with open(MANIFEST, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["company_name"] in COMPANIES and r["report_period"] == "2025年度":
                manifest[r["company_name"]] = r

    all_tables = []
    rejected = []
    per_company = {}
    for name in COMPANIES:
        pdf_path = os.path.join(RAW, name + "_2025_annual.pdf")
        m = manifest[name]
        meta_base = {
            "company_name": name,
            "stock_code": m["stock_code"],
            "report_year": 2025,
            "report_type": m["report_type"],
        }
        page_candidates = {}
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages, start=1):
                page_text = page.extract_text(x_tolerance=1, y_tolerance=2) or ""
                meta = dict(meta_base, page_number=i)
                cand = build_page_candidate(page, meta, page_text)
                if cand:
                    page_candidates[i] = cand
        # 无标题页：仅当紧接上一张已识别表且列锚点一致时，作为续页保留
        accepted = []
        last = None
        for pno in sorted(page_candidates):
            cand = page_candidates[pno]
            if cand["canonical_title"] or cand["table_title"]:
                # 短标题页也可能是正文小表；仍由标题与行数规则约束
                accepted.append(cand)
                last = cand
            elif (last and pno == last["page_numbers"][-1] + 1
                  and same_columns(cand, last) and not cand["_has_own_heading"]):
                cand["canonical_title"] = last["canonical_title"]
                cand["table_title"] = last["table_title"]
                cand["quality_status"] = last["quality_status"]
                cand["quality_issues"] = [
                    i for i in cand["quality_issues"]
                    if i != "未识别到规范财务报表标题，仅按独立财务科目短标题定位"
                ]
                cand["quality_issues"].append("无独立标题的续页，按上一页列结构继承")
                accepted.append(cand)
                last = cand
            else:
                rejected.append({"company_name": name, "page_number": pno, "reason": "无独立标题或列结构不匹配"})
        company_tables = merge_cross_page(accepted)
        for t in company_tables:
            t.pop("_anchors", None)
            t.pop("_note_anchor", None)
            t.pop("_has_own_heading", None)
            t.pop("_row_count", None)
            t.pop("_two_value_rows", None)
            t["table_index"] = 0
        per_company[name] = {"page_count": total, "tables": company_tables}
        all_tables.extend(company_tables)

    with open(OUT_TABLES, "w", encoding="utf-8") as f:
        for t in all_tables:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    with open(OUT_REJECTED, "w", encoding="utf-8") as f:
        for r in rejected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    original = [json.loads(l) for l in open(os.path.join(PROCESSED, "sample_tables.jsonl"), encoding="utf-8")]
    comparison = {
        "before_per_company": dict(Counter(r["company_name"] for r in original)),
        "after_per_company": dict(Counter(t["company_name"] for t in all_tables)),
        "key_pages": {},
    }
    for name, pages in KEY_PAGES.items():
        before = [r for r in original if r["company_name"] == name and r["page_number"] in pages]
        after = [t for t in all_tables if t["company_name"] == name and any(p in pages for p in t["page_numbers"])]
        comparison["key_pages"][name] = {
            "requested_pages": pages,
            "before": [
                {
                    "page_number": r["page_number"],
                    "method": r["extraction_method"],
                    "rows": r["rows"],
                    "cols": r["cols"],
                    "matched_keywords": r["matched_title_keywords"],
                    "first_rows": r["table_content"][:4],
                }
                for r in before
            ],
            "after": [
                {
                    "page_numbers": t["page_numbers"],
                    "table_title": t["table_title"],
                    "quality_status": t["quality_status"],
                    "header": t["header"],
                    "rows": t["rows"][:4],
                    "row_total": len(t["rows"]),
                }
                for t in after
            ],
        }
    with open(OUT_COMPARE, "w", encoding="utf-8") as f:
        json.dump(comparison, f, ensure_ascii=False, indent=1)

    stats = {
        "before_total": len(original),
        "after_total": len(all_tables),
        "before_per_company": comparison["before_per_company"],
        "after_per_company": comparison["after_per_company"],
        "quality_status": dict(Counter(t["quality_status"] for t in all_tables)),
        "cross_page_merged": [t for t in all_tables if len(t["page_numbers"]) > 1],
        "missing_currency": sorted({t["company_name"] for t in all_tables if not t["currency"]}),
        "page_counts": {n: per_company[n]["page_count"] for n in COMPANIES},
    }
    with open(OUT_STATS, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)

    print("before", len(original), "after", len(all_tables))
    print("quality", stats["quality_status"])
    print("merged", [(t["company_name"], t["page_numbers"], t["table_title"]) for t in stats["cross_page_merged"]])
    for name in COMPANIES:
        ts = per_company[name]["tables"]
        print("\n###", name, "tables", len(ts))
        for t in ts:
            if any(p in KEY_PAGES[name] for p in t["page_numbers"]):
                print(" ", t["page_numbers"], t["table_title"], t["quality_status"], "rows", len(t["rows"]), "header", t["header"][:4])


if __name__ == "__main__":
    main()
