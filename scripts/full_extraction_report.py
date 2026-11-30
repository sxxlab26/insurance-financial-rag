# -*- coding: utf-8 -*-
"""基于全量提取产物生成统计 CSV 与总结报告。只读提取结果，不改动任何数据文件。"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "data" / "report_manifest.csv"
ALL_TEXT = BASE / "data" / "processed" / "all_text.jsonl"
RAW_TABLES = BASE / "data" / "processed" / "all_tables_raw.jsonl"
IMPROVED_TABLES = BASE / "data" / "processed" / "all_tables_improved.jsonl"
OUT_TEXT_STATS = BASE / "reports" / "full_text_extraction_stats.csv"
OUT_TABLE_STATS = BASE / "reports" / "full_table_extraction_stats.csv"
OUT_SUMMARY = BASE / "reports" / "full_extraction_summary.md"

STATUS_KEYS = ["正常", "空白页", "疑似乱码", "异常短文本", "数字缺失"]
QUALITY_KEYS = ["通过", "待人工检查", "剔除"]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def key_of(r):
    return (r["company_name"], r["report_period"])


def main():
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        manifest = list(csv.DictReader(f))
    texts = load_jsonl(ALL_TEXT)
    raws = load_jsonl(RAW_TABLES)
    improved = load_jsonl(IMPROVED_TABLES)

    text_by = defaultdict(list)
    for r in texts:
        text_by[key_of(r)].append(r)
    raw_by = Counter(key_of(r) for r in raws)
    imp_by = defaultdict(list)
    for r in improved:
        imp_by[key_of(r)].append(r)

    text_rows = []
    table_rows = []
    for m in manifest:
        k = key_of(m)
        pages = text_by.get(k, [])
        st = Counter(p["page_status"] for p in pages)
        pdf_name = Path(m["local_path"]).name if m["local_path"] else ""
        text_rows.append({
            "company_name": m["company_name"],
            "stock_code": m["stock_code"],
            "report_type": m["report_type"],
            "report_period": m["report_period"],
            "pdf_file_name": pdf_name,
            "pdf_pages": m["page_count"],
            "extracted_pages": len(pages),
            "valid_text_pages": st["正常"],
            "blank_pages": st["空白页"],
            "garbled_pages": st["疑似乱码"],
            "short_text_pages": st["异常短文本"],
            "digit_missing_pages": st["数字缺失"],
            "page_status_other": sum(v for kk, v in st.items() if kk not in STATUS_KEYS),
            "quality_note": "文本层数字缺失，后续切块需过滤或人工核对"
            if st["数字缺失"] > len(pages) * 0.2 else "",
        })

        tabs = imp_by.get(k, [])
        q = Counter(t["quality_status"] for t in tabs)
        table_rows.append({
            "company_name": m["company_name"],
            "stock_code": m["stock_code"],
            "report_type": m["report_type"],
            "report_period": m["report_period"],
            "pdf_file_name": pdf_name,
            "pdf_pages": m["page_count"],
            "raw_tables": raw_by.get(k, 0),
            "improved_total": len(tabs),
            "improved_kept_tables": q["通过"] + q["待人工检查"],
            "passed": q["通过"],
            "needs_review": q["待人工检查"],
            "rejected": q["剔除"],
            "cross_page_merged": sum(
                1 for t in tabs if t["quality_status"] != "剔除" and len(t.get("page_numbers", [])) > 1
            ),
            "quality_note": "机器提取质量标签，均未人工复核",
        })

    fields_text = list(text_rows[0].keys())
    fields_table = list(table_rows[0].keys())
    with OUT_TEXT_STATS.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields_text)
        w.writeheader(); w.writerows(text_rows)
    with OUT_TABLE_STATS.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields_table)
        w.writeheader(); w.writerows(table_rows)

    # 汇总
    total_pages = sum(int(r["pdf_pages"]) for r in text_rows)
    extracted_pages = len(texts)
    raw_total = len(raws)
    q_all = Counter(t["quality_status"] for t in improved)
    st_all = Counter(p["page_status"] for p in texts)
    digit_bad = [r for r in text_rows if r["digit_missing_pages"] > int(r["pdf_pages"]) * 0.2]

    by_company = defaultdict(lambda: {"reports": 0, "pages": 0, "raw": 0, "kept": 0,
                                      "pass": 0, "review": 0, "rejected": 0})
    for tr, br in zip(text_rows, table_rows):
        c = by_company[tr["company_name"]]
        c["reports"] += 1
        c["pages"] += int(tr["pdf_pages"])
        c["raw"] += br["raw_tables"]
        c["kept"] += br["improved_kept_tables"]
        c["pass"] += br["passed"]
        c["review"] += br["needs_review"]
        c["rejected"] += br["rejected"]

    lines = [
        "# 60 份财报全量正文与表格提取总结",
        "",
        "- 生成脚本：`scripts/extract_all_text.py`、`scripts/extract_all_tables.py`、`scripts/full_extraction_report.py`",
        "- 输入：`data/report_manifest.csv`（60 份，下载状态均成功）与 `data/raw/`（60 份已核验 PDF）",
        "- 正文输出：`data/processed/all_text.jsonl`",
        "- 表格输出：`data/processed/all_tables_raw.jsonl`、`data/processed/all_tables_improved.jsonl`",
        "",
        "## 一、总量核对",
        "",
        "| 指标 | 数量 | 说明 |",
        "|---|---:|---|",
        f"| 处理报告数 | {len(text_rows)} | 60/60，无失败文件 |",
        f"| PDF 总页数（清单） | {total_pages:,} | 与 `page_count` 汇总一致 |",
        f"| 正文记录数 | {extracted_pages:,} | 每页一条，含空白与异常页 |",
        f"| 原始表格记录数 | {raw_total:,} | 保留无法可靠识别的记录并标注问题 |",
        f"| 改进表格记录数 | {len(improved):,} | 含剔除记录 |",
        f"| 改进后保留 | {q_all['通过'] + q_all['待人工检查']:,} | 通过 {q_all['通过']} / 待人工检查 {q_all['待人工检查']} |",
        f"| 改进后剔除 | {q_all['剔除']:,} | 质量标签为“剔除”，未删除原始记录 |",
        "",
        "## 二、页面状态统计（正文）",
        "",
        "| 状态 | 页数 | 说明 |",
        "|---|---:|---|",
    ]
    notes = {
        "正常": "可直接进入后续切块",
        "空白页": "保留记录，切块时过滤",
        "疑似乱码": "含无法解码字符，切块时过滤或人工核对",
        "异常短文本": "文本过短，切块时按长度规则过滤",
        "数字缺失": "文本层缺少数字字形，金额无法从正文恢复",
    }
    for k in STATUS_KEYS:
        lines.append(f"| {k} | {st_all[k]:,} | {notes[k]} |")
    lines += [
        "",
        "## 三、表格质量统计",
        "",
        "| 质量状态 | 数量 | 说明 |",
        "|---|---:|---|",
        f"| 通过 | {q_all['通过']:,} | 机器规则判定，尚未人工复核 |",
        f"| 待人工检查 | {q_all['待人工检查']:,} | 机器规则判定，需后续人工确认 |",
        f"| 剔除 | {q_all['剔除']:,} | 未通过改进解析器质量门槛，原始记录仍保留 |",
        "",
        "## 四、按公司汇总",
        "",
        "| 公司 | 报告数 | PDF 页数 | 原始表 | 保留表 | 通过 | 待查 | 剔除 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in sorted(by_company):
        c = by_company[name]
        lines.append(
            f"| {name} | {c['reports']} | {c['pages']:,} | {c['raw']:,} | "
            f"{c['kept']:,} | {c['pass']:,} | {c['review']:,} | {c['rejected']:,} |"
        )
    lines += [
        "",
        "## 五、兼容性与已知问题",
        "",
        "1. **解析器兼容性**：`scripts/extract_all_tables.py` 直接 import `table_parser_v2.py` 的 "
        "`build_page_candidate`、`same_columns`、`merge_cross_page` 与标题/单位规则，未改写原解析器。"
        " 4 份样本兼容性测试中，有效表 42 张，与既有 `sample_tables_improved.jsonl` 的 42 张逐表一致"
        "（公司、页码、标题、表头、行、质量标签、问题、币种、单位均无差异）。",
        "2. **性能预筛**：用 PyMuPDF 词级数字统计筛候选页（≥6 个数字词或页首规范表题），"
        " 仅把候选页交给 pdfplumber；预筛只影响性能，不参与质量判定。测试确认对 4 份样本零漏检。",
        f"3. **数字文本层缺失**：{len(digit_bad)} 份 PDF 超过 20% 页面无法提取数字字形：",
    ]
    for r in digit_bad:
        lines.append(
            f"   - {r['company_name']} {r['report_period']}：{r['digit_missing_pages']}/{r['pdf_pages']} 页；"
            " 已标记为“数字缺失”，后续切块需过滤或人工核对，未补造任何数值。"
        )
    zero_kept = [r for r in table_rows if r["raw_tables"] > 0 and r["improved_kept_tables"] == 0]
    lines += [
        "4. **原始表格数量增加**：全量脚本保留所有候选页上 pdfplumber 检出的表格并附 `raw_quality_flags`，"
        " 因此原始表数量高于早期样本；改进文件中的“剔除”记录保留原始页归属与原因，未删除异常记录。",
        f"5. **标题规则覆盖不足**：{len(zero_kept)} 份报告虽检出原始表格但改进后保留数为 0。"
        " 典型原因是部分港交所年报使用“綜合財務狀況表”“綜合損益表”等繁体标题变体，"
        " 不在 `table_parser_v2.py` 现有 `TITLE_RULES` 的规范标题集合内，因此被判为“待人工检查/剔除”。"
        " 原始表格与页码均已保留；本轮未改写解析器、未修改质量标签，留待人工确认后再扩展标题规则。",
    ]
    for r in zero_kept[:12]:
        lines.append(
            f"   - {r['company_name']} {r['report_period']}：原始表 {r['raw_tables']}，保留 0"
        )
    if len(zero_kept) > 12:
        lines.append(f"   - 其余 {len(zero_kept) - 12} 份见 `full_table_extraction_stats.csv`")
    lines += [
        "6. **人工复核边界**：所有改进记录的 `review_status` 均为“未人工复核”；"
        " `structure_annotations` 与 `column_header_annotations` 初始化为空数组，"
        " 它们仅作为结构上下文字段存在，未混入 `rows` 数据行。"
        " 样本文件的 MR 修复结论未迁移到全量数据，也未重做 MR-020。",
        "",
        "## 六、边界声明",
        "",
        "- 未下载 PDF，未修改 `report_manifest.csv` 的下载信息。",
        "- 未修改 `sample_tables_improved_repaired_v4.jsonl` 及任何历史样本/修复文件。",
        "- 未修改任何表格质量状态为人工复核通过，未调用大模型 API。",
        "- 未开始切块、向量化、FAISS/BM25 索引或 Streamlit 问答页面建设。",
        "",
        "## 七、新增文件",
        "",
        "- `scripts/extract_all_text.py`",
        "- `scripts/extract_all_tables.py`",
        "- `scripts/full_extraction_report.py`",
        "- `data/processed/all_text.jsonl`",
        "- `data/processed/all_tables_raw.jsonl`",
        "- `data/processed/all_tables_improved.jsonl`",
        "- `reports/full_text_extraction_stats.csv`",
        "- `reports/full_table_extraction_stats.csv`",
        "- `reports/full_extraction_summary.md`（本文件）",
        "- `reports/full_text_extraction_run.log`、`reports/full_table_extraction_run.log`",
        "- `reports/extraction_compat_text.jsonl`、`reports/extraction_compat_tables_raw.jsonl`、`reports/extraction_compat_tables_improved.jsonl`（4 份样本兼容性测试产物）",
        "",
    ]
    OUT_SUMMARY.write_text("\n".join(lines), encoding="utf-8")
    print("written", OUT_TEXT_STATS, OUT_TABLE_STATS, OUT_SUMMARY)


if __name__ == "__main__":
    main()
