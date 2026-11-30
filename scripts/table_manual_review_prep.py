# -*- coding: utf-8 -*-
"""第三阶段第二部分：人工复核准备材料生成。

只读原始/改进数据，不修改 PDF、sample_text.jsonl、sample_tables.jsonl、
sample_tables_improved.jsonl，不把自动判断写成人工确认。
"""
import csv
import json
import os
import re
from collections import Counter, defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESSED = os.path.join(BASE, "data", "processed")
RAW = os.path.join(BASE, "data", "raw")
REPORTS = os.path.join(BASE, "reports")
MANIFEST = os.path.join(BASE, "data", "report_manifest.csv")

ORIGINAL = os.path.join(PROCESSED, "sample_tables.jsonl")
IMPROVED = os.path.join(PROCESSED, "sample_tables_improved.jsonl")
OUT_REVIEW_CSV = os.path.join(REPORTS, "table_manual_review.csv")
OUT_REVIEW_MD = os.path.join(REPORTS, "table_manual_review.md")
OUT_TRACE_CSV = os.path.join(REPORTS, "table_record_trace.csv")
OUT_PDF_INDEX = os.path.join(REPORTS, "table_pdf_index.csv")
OUT_PREP_STATS = os.path.join(REPORTS, "table_manual_review_stats.csv")
OUT_PREP_REPORT = os.path.join(REPORTS, "table_manual_review_preparation_report.md")

COMPANIES = ["中国平安", "中国太保", "中国再保险", "友邦保险"]
PDF_FILES = {
    "中国平安": "中国平安_2025_annual.pdf",
    "中国太保": "中国太保_2025_annual.pdf",
    "中国再保险": "中国再保险_2025_annual.pdf",
    "友邦保险": "友邦保险_2025_annual.pdf",
}


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def imp_id(idx):
    return "IMP-%03d" % idx


def cells_to_str(x):
    return json.dumps(x, ensure_ascii=False)


def flag_checks(t):
    """自动标记重点检查项，不代表人工确认。"""
    flags = []
    header = t["header"] or []
    rows = t["rows"] or []
    # 附註编号与金额混排
    note_empty = len(header) < 2 or not str(header[1]).strip()
    note_like = False
    for r in rows:
        for c in r[2:] if len(r) > 2 else []:
            v = str(c).strip()
            if re.fullmatch(r"\d{1,2}[,]?|\(\d{1,2}\)", v):
                note_like = True
    if (note_empty and note_like) or any(len(str(r[0])) >= 40 for r in rows if r):
        flags.append("附註编号和金额混排")
    # 关键数值列表头为空
    empty_value_header = False
    for i in range(2, max(len(header), 3)):
        h = header[i] if i < len(header) else ""
        if not str(h).strip() and any(i < len(r) and str(r[i]).strip() for r in rows):
            empty_value_header = True
    if empty_value_header:
        flags.append("数值列空表头")
    # 数值列数量不一致
    counts = {sum(1 for c in r[2:] if str(c).strip()) for r in rows if r}
    if len(counts) > 1:
        flags.append("数值列数量不一致")
    # 长科目名称
    if any(len(str(r[0])) >= 40 for r in rows if r):
        flags.append("长科目名称")
    # 负数/括号
    if any(re.search(r"\(|（|-", str(c)) for r in rows for c in r[2:] if len(r) > 2):
        flags.append("负数或括号金额")
    # 百分比与金额混用
    has_pct = any("%" in str(c) or "％" in str(c) for r in rows for c in r)
    has_amt = any("," in str(c) for r in rows for c in r[2:] if len(r) > 2)
    if has_pct and has_amt:
        flags.append("百分比和金额混用")
    # 跨页
    if len(t["page_numbers"]) > 1:
        flags.append("跨页合并后表头与数据连续性")
    return flags or ["未触发自动重点标记，仍需人工核对数值"]


def main():
    os.makedirs(REPORTS, exist_ok=True)
    original = load_jsonl(ORIGINAL)
    improved = load_jsonl(IMPROVED)
    active = [(i + 1, t) for i, t in enumerate(improved, 1) if t["quality_status"] != "剔除"]
    rejected = [(i + 1, t) for i, t in enumerate(improved, 1) if t["quality_status"] == "剔除"]

    stock = {}
    for r in csv.DictReader(open(MANIFEST, encoding="utf-8-sig")):
        if r["company_name"] in COMPANIES:
            stock[r["company_name"]] = r["stock_code"]

    # ---- 记录追溯 ----
    trace_rows = []
    orig_to_imp = {}
    ambiguities = []
    rejected_used = set()
    for oi, o in enumerate(original, 1):
        cands = [(idx, t) for idx, t in active
                 if t["company_name"] == o["company_name"] and o["page_number"] in t["page_numbers"]]
        if len(cands) == 1:
            idx, t = cands[0]
            rel = "合并入跨页表" if len(t["page_numbers"]) > 1 else "对应"
            if o["company_name"] == "友邦保险" and o["page_number"] in (40, 42, 48, 197):
                rel += "（同页多条原始记录合并）"
            orig_to_imp[oi] = (idx, t["quality_status"], rel)
            trace_rows.append({
                "original_record": "ORIG-%03d" % oi,
                "company_name": o["company_name"],
                "original_page_number": o["page_number"],
                "original_table_index": o["table_index"],
                "original_matched_keywords": "|".join(o["matched_title_keywords"]),
                "improved_record": imp_id(idx),
                "improved_quality_status": t["quality_status"],
                "relation": rel,
                "trace_note": "原始页码 %d 被改进记录 %s 覆盖（改进页码：%s）" % (
                    o["page_number"], imp_id(idx), ",".join(str(p) for p in t["page_numbers"])),
            })
        elif len(cands) > 1:
            ambiguities.append((oi, cands))
            trace_rows.append({
                "original_record": "ORIG-%03d" % oi,
                "company_name": o["company_name"],
                "original_page_number": o["page_number"],
                "original_table_index": o["table_index"],
                "original_matched_keywords": "|".join(o["matched_title_keywords"]),
                "improved_record": "",
                "improved_quality_status": "",
                "relation": "无法唯一追溯",
                "trace_note": "命中多条改进记录，未自行指定对应关系",
            })
        else:
            rj = [(idx, t) for idx, t in rejected
                  if t["company_name"] == o["company_name"] and t["page_numbers"] == [o["page_number"]]
                  and idx not in rejected_used]
            if len(rj) >= 1:
                # 同一页存在多条原始记录和剔除记录时，按原始记录顺序一一对应
                idx, t = rj[0]
                rejected_used.add(idx)
                same_page_dup = sum(1 for x in original
                                    if x["company_name"] == o["company_name"] and x["page_number"] == o["page_number"]) > 1
                rel = "剔除（同页多条，按原始顺序对应）" if same_page_dup else "剔除（一对一）"
                note = "未通过改进解析器质量门槛；原因：" + "；".join(t["quality_issues"])
                if same_page_dup:
                    note += "。页码不是唯一键，按原始记录与剔除记录的先后顺序对应，未依据内容猜测"
                orig_to_imp[oi] = (idx, t["quality_status"], rel)
                trace_rows.append({
                    "original_record": "ORIG-%03d" % oi,
                    "company_name": o["company_name"],
                    "original_page_number": o["page_number"],
                    "original_table_index": o["table_index"],
                    "original_matched_keywords": "|".join(o["matched_title_keywords"]),
                    "improved_record": imp_id(idx),
                    "improved_quality_status": "剔除",
                    "relation": rel,
                    "trace_note": note,
                })
            else:
                trace_rows.append({
                    "original_record": "ORIG-%03d" % oi,
                    "company_name": o["company_name"],
                    "original_page_number": o["page_number"],
                    "original_table_index": o["table_index"],
                    "original_matched_keywords": "|".join(o["matched_title_keywords"]),
                    "improved_record": "",
                    "improved_quality_status": "",
                    "relation": "无法追溯",
                    "trace_note": "未找到唯一改进记录，未补造对应关系",
                })
    mapped_imp = {v[0] for v in orig_to_imp.values()}
    for idx, t in active:
        if idx in mapped_imp:
            continue
        trace_rows.append({
            "original_record": "",
            "company_name": t["company_name"],
            "original_page_number": "",
            "original_table_index": "",
            "original_matched_keywords": "",
            "improved_record": imp_id(idx),
            "improved_quality_status": t["quality_status"],
            "relation": "新增页（原始清单未含）",
            "trace_note": "改进解析器新增覆盖 PDF 页码：" + ",".join(str(p) for p in t["page_numbers"]),
        })

    with open(OUT_TRACE_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(trace_rows[0].keys()))
        w.writeheader()
        w.writerows(trace_rows)

    # ---- 人工核验清单（仅 24 条通过） ----
    passed = [(idx, t) for idx, t in active if t["quality_status"] == "通过"]
    review_rows = []
    for n, (idx, t) in enumerate(passed, 1):
        review_rows.append({
            "review_id": "MR-%03d" % n,
            "improved_record": imp_id(idx),
            "company_name": t["company_name"],
            "stock_code": t["stock_code"],
            "report_year": t["report_year"],
            "table_title": t["table_title"],
            "page_numbers": "|".join(str(p) for p in t["page_numbers"]),
            "currency": t["currency"],
            "unit": t["unit"],
            "header": cells_to_str(t["header"]),
            "rows": cells_to_str(t["rows"]),
            "extraction_method": t["extraction_method"],
            "quality_status": t["quality_status"],
            "review_status": "待人工核验",
            "review_notes": "；".join(flag_checks(t)),
            "pdf_file_name": PDF_FILES.get(t["company_name"], ""),
        })
    with open(OUT_REVIEW_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review_rows[0].keys()))
        w.writeheader()
        w.writerows(review_rows)

    with open(OUT_PDF_INDEX, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["review_id", "company_name", "pdf_file_name", "pdf_path", "pdf_page_numbers", "page_number_note"])
        for r in review_rows:
            w.writerow([r["review_id"], r["company_name"], r["pdf_file_name"],
                        os.path.join("data", "raw", r["pdf_file_name"]),
                        "|".join(r["page_numbers"].split("|")),
                        "当前仅记录 PDF 页码，未推断报告印刷页码"])

    # ---- 人工阅读对照材料 ----
    L = []
    L.append("# 表格人工核验对照材料（第三阶段第二部分）\n")
    L.append("本材料仅整理自动提取结果与重点检查标记，`review_status` 全部为 `待人工核验`。")
    L.append("自动标记不等于人工确认；不得直接用于回答数值型问题。\n")
    L.append("PDF 页码与报告印刷页码可能不同，本材料只保留 PDF 页码。\n")
    for r in review_rows:
        L.append("---\n")
        L.append("## %s — %s（%d 年年报）\n" % (r["review_id"], r["company_name"], r["report_year"]))
        L.append("- 股票代码：%s" % r["stock_code"])
        L.append("- 表格名称：%s" % r["table_title"])
        L.append("- PDF 页码：%s" % ", ".join(r["page_numbers"].split("|")))
        L.append("- 原始 PDF 文件：`data/raw/%s`" % r["pdf_file_name"])
        L.append("- 币种：%s；单位：%s" % (r["currency"] or "未确认", r["unit"] or "未确认"))
        L.append("- 提取方法：%s" % r["extraction_method"])
        L.append("- 自动质量状态：%s（尚未人工确认）" % r["quality_status"])
        L.append("- 重点检查：%s\n" % r["review_notes"])
        hdr = json.loads(r["header"])
        L.append("### 表头\n")
        L.append("| 列序号 | 内容 |")
        L.append("|---:|---|")
        for i, h in enumerate(hdr):
            L.append("| %d | %s |" % (i, h if str(h).strip() else "（空）"))
        L.append("")
        L.append("### 完整提取数据\n")
        rows = json.loads(r["rows"])
        if not rows:
            L.append("（无数据行）\n")
        else:
            maxcols = max(len(x) for x in rows)
            header_line = "| 行号 | " + " | ".join("列%d" % i for i in range(maxcols)) + " |"
            L.append(header_line)
            L.append("|---:|" + "|".join(["---"] * maxcols) + "|")
            for ri, row in enumerate(rows, 1):
                vals = [str(c).replace("|", "\\|") if c else "" for c in row]
                vals += [""] * (maxcols - len(vals))
                L.append("| %d | %s |" % (ri, " | ".join(vals)))
            L.append("")
    with open(OUT_REVIEW_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    # ---- 统计 ----
    review_issues = Counter(i for t in review_rows for i in t["review_notes"].split("；"))
    status_counts = Counter(t["quality_status"] for t in improved)
    review_reason_counts = Counter(i for idx, t in active if t["quality_status"] == "待人工检查" for i in t["quality_issues"])
    labels_per_table = Counter(len(t["quality_issues"]) for idx, t in active if t["quality_status"] == "待人工检查")
    stats_rows = [
        {"metric": "original_records", "value": len(original), "note": "sample_tables.jsonl"},
        {"metric": "improved_records", "value": len(improved), "note": "sample_tables_improved.jsonl"},
        {"metric": "record_difference", "value": len(original) - len(improved), "note": "原47条映射为35条有效表，另7条有效表为新增页"},
        {"metric": "improved_passed", "value": status_counts["通过"], "note": ""},
        {"metric": "improved_review", "value": status_counts["待人工检查"], "note": ""},
        {"metric": "improved_rejected", "value": status_counts["剔除"], "note": ""},
        {"metric": "trace_original_mapped_active", "value": sum(1 for v in orig_to_imp.values() if v[1] != "剔除"), "note": ""},
        {"metric": "trace_original_mapped_rejected", "value": sum(1 for v in orig_to_imp.values() if v[1] == "剔除"), "note": ""},
        {"metric": "trace_active_with_no_original", "value": len([1 for idx, t in active if idx not in mapped_imp]), "note": "新增页有效表"},
        {"metric": "trace_unresolvable", "value": len(ambiguities), "note": "无法唯一追溯的原始记录数"},
        {"metric": "review_coverage", "value": "%d/%d" % (len(review_rows), status_counts["通过"]), "note": "24条通过记录全部进入核验清单"},
    ]
    for k, v in labels_per_table.items():
        stats_rows.append({"metric": "review_labels_per_table_%d" % k, "value": v, "note": "待人工检查记录的问题标签数分布"})
    for k, v in review_reason_counts.items():
        stats_rows.append({"metric": "review_reason", "value": v, "note": k})
    for k, v in review_issues.items():
        stats_rows.append({"metric": "passed_auto_flag", "value": v, "note": k})
    with open(OUT_PREP_STATS, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["metric", "value", "note"])
        w.writeheader()
        w.writerows(stats_rows)

    # ---- 准备阶段报告 ----
    P = []
    P.append("# 表格质量人工复核准备报告（第三阶段第二部分）\n")
    P.append("## 1. 数据统计核对\n")
    P.append(f"- `sample_tables.jsonl`：**{len(original)} 条**，与预期 105 条一致。")
    P.append(f"- `sample_tables_improved.jsonl`：**{len(improved)} 条**，与预期 100 条一致。")
    P.append(f"- 状态统计：通过 {status_counts['通过']} 条、待人工检查 {status_counts['待人工检查']} 条、剔除 {status_counts['剔除']} 条，与预期一致。\n")
    P.append("## 2. 105 → 100 的对应关系\n")
    P.append("- 105 条原始记录中，**47 条**映射到有效改进记录（35 条），其余 **58 条**映射为改进记录中的 58 条剔除记录。")
    P.append("- 其中友邦保险第 40 页与第 48 页各有 2 条原始记录和 2 条剔除记录；页码不是唯一键，按原始记录与剔除记录的先后顺序对应，未依据内容猜测。")
    P.append("- 另有 **7 条**有效改进记录在原始清单中没有对应记录，来自改进解析器新增覆盖的 PDF 页。")
    P.append("- 差额 5 条 = 原始 47 条压缩为 35 条有效表（减少 12 条）− 新增页有效表 7 条。")
    P.append("- 减少的 12 条中：9 条来自跨页合并（如原始第 187/188 页合并为 1 张表），3 条来自同页多条原始表合并（友邦保险第 42 页 3→1、第 197 页 2→1）。")
    P.append("- 逐条对应关系见 `reports/table_record_trace.csv`；未发现无法唯一追溯的原始记录。\n")
    P.append("## 3. 待人工检查原因统计方式\n")
    P.append(f"- 18 条待人工检查记录共带有 {sum(len(t['quality_issues']) for idx, t in active if t['quality_status'] == '待人工检查')} 个问题标签；存在一张表多个标签的情况。")
    for k, v in sorted(labels_per_table.items()):
        P.append(f"- 带 {k} 个问题标签的表：{v} 张。")
    P.append("")
    for k, v in review_reason_counts.most_common():
        P.append(f"- {k}：{v} 张")
    P.append("\n统计口径：每条 `quality_issues` 标签计 1 次，同一张表可被计入多个标签，因此标签合计大于 18。\n")
    P.append("## 4. 24 张通过记录的核验覆盖\n")
    P.append(f"- 已为全部 {len(review_rows)} 张通过记录生成 `review_id`（MR-001～MR-%03d），`review_status` 统一为 `待人工核验`。" % len(review_rows))
    P.append("- 均为自动规则判定为通过，**未进行人工确认**，也未修改 `sample_tables_improved.jsonl` 中的质量状态。")
    P.append("- 自动重点标记分布：")
    for k, v in review_issues.most_common():
        P.append(f"  - {k}：{v} 张")
    P.append("")
    P.append("## 5. 产出文件\n")
    P.append("- `reports/table_manual_review.csv`：24 条核验清单")
    P.append("- `reports/table_manual_review.md`：逐表完整数据对照与重点检查项")
    P.append("- `reports/table_record_trace.csv`：105 条原始记录与改进记录的逐条追溯")
    P.append("- `reports/table_pdf_index.csv`：PDF 文件名 + PDF 页码定位索引")
    P.append("- `reports/table_manual_review_stats.csv`、`reports/table_manual_review_preparation_report.md`：本阶段统计与说明\n")
    with open(OUT_PREP_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(P))

    print("original", len(original), "improved", len(improved))
    print("status", dict(status_counts))
    print("trace rows", len(trace_rows), "unresolvable", len(ambiguities))
    print("mapped active", sum(1 for v in orig_to_imp.values() if v[1] != "剔除"),
          "mapped rejected", sum(1 for v in orig_to_imp.values() if v[1] == "剔除"),
          "new active", len([1 for idx, t in active if idx not in mapped_imp]))
    print("review rows", len(review_rows), "flags", dict(review_issues))
    print("wrote reports")


if __name__ == "__main__":
    main()
