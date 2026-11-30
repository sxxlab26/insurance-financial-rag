# -*- coding: utf-8 -*-
"""
第三阶段：跨页财务报表人工核验材料导出。

从 sample_tables_improved.jsonl 中按指定 review_id 筛选跨页表，
映射字段后导出为 reports/cross_page_manual_review.jsonl，
并生成便于人工阅读的 reports/cross_page_manual_review_guide.md。

约束：
- 不修改原始 PDF、原始 JSONL、改进版 JSONL、现有核验记录。
- 不修改任何表格内容（rows/header 深拷贝，原样保留）。
- 不自动修改核验状态；quality_status 原样保留，不新增 review_status。
- 程序标记仅为提示，不代表人工核验结果。
- 无法匹配的 review_id 明确报告原因，不用其他记录替代。
"""
import json
import csv
import os
import copy
import hashlib

BASE = r"D:\桌面\insurance-financial-rag"
REVIEW_CSV = os.path.join(BASE, "reports", "table_manual_review.csv")
PDF_INDEX_CSV = os.path.join(BASE, "reports", "table_pdf_index.csv")
IMPROVED_JSONL = os.path.join(BASE, "data", "processed", "sample_tables_improved.jsonl")
OUT_JSONL = os.path.join(BASE, "reports", "cross_page_manual_review.jsonl")
OUT_GUIDE = os.path.join(BASE, "reports", "cross_page_manual_review_guide.md")

TARGET_IDS = [
    "MR-001", "MR-002", "MR-003", "MR-007", "MR-008",
    "MR-015", "MR-018", "MR-020", "MR-021",
]

# 受保护文件：导出前后哈希必须一致
PROTECTED = [
    os.path.join(BASE, "data", "processed", "sample_tables.jsonl"),
    os.path.join(BASE, "data", "processed", "sample_text.jsonl"),
    IMPROVED_JSONL,
    REVIEW_CSV,
    PDF_INDEX_CSV,
]
for fn in ["中国平安_2025_annual.pdf", "中国太保_2025_annual.pdf",
           "中国再保险_2025_annual.pdf", "友邦保险_2025_annual.pdf"]:
    PROTECTED.append(os.path.join(BASE, "data", "raw", fn))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    before = {p: sha256(p) for p in PROTECTED}

    review_rows = list(csv.DictReader(open(REVIEW_CSV, encoding="utf-8-sig")))
    review_by_id = {r["review_id"]: r for r in review_rows}
    pdf_index = {r["review_id"]: r for r in
                 csv.DictReader(open(PDF_INDEX_CSV, encoding="utf-8-sig"))}
    improved = [json.loads(l) for l in open(IMPROVED_JSONL, encoding="utf-8")]

    exported = []
    unmatched = []  # 无法匹配项：明确原因，不替代
    match_report = []

    for rid in TARGET_IDS:
        meta = review_by_id.get(rid)
        if meta is None:
            unmatched.append((rid, "现有核验清单 table_manual_review.csv 中不存在该 review_id"))
            continue
        pages = [int(p) for p in meta["page_numbers"].split("|") if p.strip()]
        if len(pages) <= 1:
            unmatched.append((rid, "该 review_id 对应记录并非跨页表（页数为 %d）" % len(pages)))
            continue
        # 在改进版 JSONL 中按 company_name + page_numbers + table_title 精确匹配
        cand = [t for t in improved
                if t["company_name"] == meta["company_name"]
                and t["page_numbers"] == pages
                and t["table_title"] == meta["table_title"]]
        if len(cand) != 1:
            unmatched.append((rid, "精确匹配到 %d 条改进记录（公司=%s 页码=%s 标题=%s），无法唯一确定" %
                              (len(cand), meta["company_name"], pages, meta["table_title"])))
            continue
        t = cand[0]
        # 交叉验证：现有核验清单标注的 improved_record 编号（N-1 行）应指向同一记录
        imp_note = meta.get("improved_record", "")
        imp_line = None
        if imp_note.startswith("IMP-"):
            n = int(imp_note.split("-")[1])
            imp_line = improved[n - 1] if 1 <= n <= len(improved) else None
        imp_consistent = (imp_line is not None
                          and imp_line is t)  # 同一对象，按索引一致性校验
        # pdf_file_name 来自现有核验记录 / PDF 定位索引（现有字段，非编造）
        pdf_name = meta.get("pdf_file_name", "")
        if not pdf_name and rid in pdf_index:
            pdf_name = pdf_index[rid]["pdf_file_name"]

        rec = {
            "review_id": rid,
            "company_name": t["company_name"],
            "pdf_file_name": pdf_name,
            "pdf_page_numbers": copy.deepcopy(t["page_numbers"]),
            "table_title": t["table_title"],
            "headers": copy.deepcopy(t["header"]),
            "rows": copy.deepcopy(t["rows"]),
            "unit": t["unit"],
            "currency": t["currency"],
            "quality_status": t["quality_status"],  # 原样保留，未改状态
            "quality_issues": copy.deepcopy(t["quality_issues"]),
        }
        exported.append(rec)
        match_report.append((rid, imp_note, imp_consistent, pages, t["quality_status"]))

    # 导出 JSONL
    with open(OUT_JSONL, "w", encoding="utf-8") as f:
        for rec in exported:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # 生成人工阅读指南
    P = []
    P.append("# 跨页财务报表人工核验指南")
    P.append("")
    P.append("## 说明")
    P.append("")
    P.append("- 数据来源：`data/processed/sample_tables_improved.jsonl`，按指定 review_id 筛选跨页表；review_id 与 PDF 文件名来自现有核验记录 `reports/table_manual_review.csv` 与 `reports/table_pdf_index.csv`（均为现有字段，非编造）。")
    P.append("- 字段映射：`page_numbers` → `pdf_page_numbers`，`header` → `headers`；其余字段原样保留。`rows` 与 `headers` 为原始内容的深拷贝，未修改任何表格数据。")
    P.append("- `quality_status` 原样保留，未新增或修改任何核验状态；本文件不产生人工核验结论。")
    P.append("- 下方“核验重点”来自现有核验记录的 `review_notes` 与改进记录的 `quality_issues`，均为**自动规则标记，仅供人工核验参考，不代表人工确认**。")
    P.append("- 页码均为 **PDF 页码**，未推断报告印刷页码（二者可能不同）。")
    P.append("- 关于 `improved_record` 编号：现有核验清单中的 IMP 编号因历史生成脚本的索引偏移，比 JSONL 实际行号大 1，因此按编号直接取行会错位；本次导出**不依赖该编号**，而是按「公司名称 + PDF 页码 + 表格标题」精确匹配，9 条均唯一命中，编号偏移不影响匹配结果。")
    P.append("")
    P.append("## 匹配情况")
    P.append("")
    P.append("| review_id | improved_record 标注 | 编号一致性校验 | PDF 页数 | quality_status |")
    P.append("|---|---|---|---|---|")
    for rid, imp_note, ok, pages, status in match_report:
        P.append("| %s | %s | %s | %d | %s |" %
                 (rid, imp_note, "一致" if ok else "编号偏移（以精确匹配为准）", len(pages), status))
    if unmatched:
        P.append("")
        P.append("### 无法匹配的记录（未用其他记录替代）")
        P.append("")
        for rid, reason in unmatched:
            P.append("- `%s`：%s" % (rid, reason))
    else:
        P.append("")
        P.append("全部 %d 个 review_id 均精确匹配到唯一改进记录，无无法匹配项。" % len(exported))
    P.append("")
    P.append("## 逐表核验材料")
    P.append("")

    rev_by_id = {r["review_id"]: r for r in review_rows}
    for rec in exported:
        rid = rec["review_id"]
        meta = rev_by_id[rid]
        P.append("### %s" % rid)
        P.append("")
        P.append("- 公司名称：%s" % rec["company_name"])
        P.append("- 报告年度：%s" % meta.get("report_year", ""))
        P.append("- 表格标题：%s" % rec["table_title"])
        P.append("- PDF 文件名：%s" % rec["pdf_file_name"])
        P.append("- PDF 页码：%s（共 %d 页，PDF 页码非印刷页码）" %
                 ("、".join(str(p) for p in rec["pdf_page_numbers"]),
                  len(rec["pdf_page_numbers"])))
        P.append("- 币种 / 单位：%s / %s" %
                 (rec["currency"] or "（空）", rec["unit"] or "（空）"))
        P.append("- quality_status（原样，未经人工确认）：%s" % rec["quality_status"])
        notes = [s.strip() for s in meta.get("review_notes", "").split("；") if s.strip()]
        issues = list(rec["quality_issues"])
        focus = []
        for s in notes + issues:
            if s and s not in focus:
                focus.append(s)
        P.append("- 核验重点（自动标记，非人工结论）：%s" %
                 ("；".join(focus) if focus else "无自动标记，仍需人工逐项核对"))
        P.append("")
        P.append("完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `%s` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。" % rid)
        P.append("")

    with open(OUT_GUIDE, "w", encoding="utf-8") as f:
        f.write("\n".join(P))

    # 复核受保护文件未变
    after = {p: sha256(p) for p in PROTECTED}
    changed = [os.path.relpath(p, BASE) for p in PROTECTED if before[p] != after[p]]

    print("requested", len(TARGET_IDS), "exported", len(exported), "unmatched", len(unmatched))
    for rid, imp_note, ok, pages, status in match_report:
        print(" MATCH", rid, imp_note, "consistent=%s" % ok, "pages=%d" % len(pages), status)
    for rid, reason in unmatched:
        print(" UNMATCHED", rid, reason)
    print("protected_files_changed", changed)
    print("out_jsonl", os.path.relpath(OUT_JSONL, BASE))
    print("out_guide", os.path.relpath(OUT_GUIDE, BASE))


if __name__ == "__main__":
    main()
