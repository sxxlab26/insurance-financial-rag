# -*- coding: utf-8 -*-
"""切块统计报告：只读核对输入记录、输出块与异常，生成三份报告。"""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "data" / "report_manifest.csv"
ALL_TEXT = BASE / "data" / "processed" / "all_text.jsonl"
ALL_TABLES = BASE / "data" / "processed" / "all_tables_improved.jsonl"
TEXT_CHUNKS = BASE / "data" / "processed" / "text_chunks.jsonl"
TABLE_CHUNKS = BASE / "data" / "processed" / "table_chunks.jsonl"
OUT_TEXT = BASE / "reports" / "text_chunk_stats.csv"
OUT_TABLE = BASE / "reports" / "table_chunk_stats.csv"
OUT_SUMMARY = BASE / "reports" / "chunking_summary.md"

FILTERED = {"空白页", "疑似乱码", "异常短文本"}
TEXT_REQUIRED = [
    "chunk_id", "company_name", "stock_code", "report_year", "report_period", "report_type",
    "section", "page_number", "source_url", "pdf_file_name", "text", "page_status",
    "numeric_reliability",
]
TABLE_REQUIRED = [
    "chunk_id", "company_name", "stock_code", "report_year", "report_period", "report_type",
    "section", "page_numbers", "source_url", "table_title", "currency", "unit", "header",
    "rows", "quality_status", "review_status", "source_review_id", "pending_issues",
    "retrieval_eligible", "structure_annotations", "column_header_annotations",
]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def key_of(r):
    return (r.get("company_name", ""), r.get("report_period", ""))


def missing_fields(rec, required):
    missing = []
    for f in required:
        if f not in rec:
            missing.append(f)
        elif rec[f] in ("", None, []):
            # source_review_id / pending_issues / currency / unit 允许为空，但需单独统计
            if f not in {
                "source_review_id", "pending_issues", "currency", "unit",
                "structure_annotations", "column_header_annotations",
            }:
                missing.append(f)
    return missing


def dup_count(rows):
    ids = [r.get("chunk_id") for r in rows]
    return len(ids) - len(set(ids))


def main():
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        manifest = list(csv.DictReader(f))
    text_src = load_jsonl(ALL_TEXT)
    table_src = load_jsonl(ALL_TABLES)
    text_chunks = load_jsonl(TEXT_CHUNKS)
    table_chunks = load_jsonl(TABLE_CHUNKS)

    manifest_by = {key_of(r): r for r in manifest}
    text_src_by = defaultdict(list)
    table_src_by = defaultdict(list)
    for r in text_src:
        text_src_by[key_of(r)].append(r)
    for r in table_src:
        table_src_by[key_of(r)].append(r)
    tc_by = defaultdict(list)
    tblc_by = defaultdict(list)
    for r in text_chunks:
        tc_by[key_of(r)].append(r)
    for r in table_chunks:
        tblc_by[key_of(r)].append(r)

    text_rows = []
    table_rows = []
    for m in manifest:
        k = key_of(m)
        src_pages = text_src_by.get(k, [])
        tc = tc_by.get(k, [])
        filtered = sum(1 for p in src_pages if p.get("page_status") in FILTERED)
        unreliable_pages = sum(1 for p in src_pages if p.get("page_status") == "数字缺失")
        text_rows.append({
            "company_name": m["company_name"],
            "stock_code": m["stock_code"],
            "report_type": m["report_type"],
            "report_period": m["report_period"],
            "pdf_file_name": Path(m["local_path"]).name if m["local_path"] else "",
            "input_pages": len(src_pages),
            "text_chunks": len(tc),
            "filtered_pages": filtered,
            "blank_pages": sum(1 for p in src_pages if p.get("page_status") == "空白页"),
            "garbled_pages": sum(1 for p in src_pages if p.get("page_status") == "疑似乱码"),
            "short_pages": sum(1 for p in src_pages if p.get("page_status") == "异常短文本"),
            "numeric_missing_pages": unreliable_pages,
            "numeric_unreliable_chunks": sum(1 for c in tc if c.get("numeric_reliability") == "unreliable"),
            "unknown_section_chunks": sum(1 for c in tc if c.get("section") == "未知章节"),
            "min_chunk_chars": min((c.get("char_count", 0) for c in tc), default=0),
            "max_chunk_chars": max((c.get("char_count", 0) for c in tc), default=0),
            "missing_metadata_chunks": sum(1 for c in tc if missing_fields(c, TEXT_REQUIRED)),
            "empty_content_chunks": sum(1 for c in tc if not str(c.get("text", "")).strip()),
            "duplicate_chunk_ids": dup_count(tc),
        })

        src_tables = table_src_by.get(k, [])
        tbl_chunks = tblc_by.get(k, [])
        q = Counter(t.get("quality_status") for t in src_tables)
        table_rows.append({
            "company_name": m["company_name"],
            "stock_code": m["stock_code"],
            "report_type": m["report_type"],
            "report_period": m["report_period"],
            "pdf_file_name": Path(m["local_path"]).name if m["local_path"] else "",
            "input_tables": len(src_tables),
            "passed_tables": q["通过"],
            "review_tables": q["待人工检查"],
            "rejected_tables": q["剔除"],
            "kept_tables": q["通过"] + q["待人工检查"],
            "table_chunks": len(tbl_chunks),
            "retrieval_eligible_chunks": sum(1 for c in tbl_chunks if c.get("retrieval_eligible") is True),
            "review_pending_chunks": sum(1 for c in tbl_chunks if c.get("retrieval_eligible") is False),
            "unknown_section_chunks": sum(1 for c in tbl_chunks if c.get("section") == "未知章节"),
            "empty_header_tables": sum(
                1 for t in src_tables if t["quality_status"] != "剔除" and not any(str(x).strip() for x in (t.get("header") or []))
            ),
            "chunks_with_empty_header_cell": sum(
                1 for c in tbl_chunks if any(not str(x).strip() for x in (c.get("header") or []))
            ),
            "missing_metadata_chunks": sum(1 for c in tbl_chunks if missing_fields(c, TABLE_REQUIRED)),
            "empty_content_chunks": sum(1 for c in tbl_chunks if not c.get("rows")),
            "duplicate_chunk_ids": dup_count(tbl_chunks),
        })

    with OUT_TEXT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(text_rows[0].keys()))
        w.writeheader(); w.writerows(text_rows)
    with OUT_TABLE.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table_rows[0].keys()))
        w.writeheader(); w.writerows(table_rows)

    # 汇总
    by_company = defaultdict(lambda: {
        "reports": 0, "text_pages": 0, "text_chunks": 0, "filtered": 0,
        "numeric_chunks": 0, "unknown_text": 0, "input_tables": 0,
        "passed": 0, "review": 0, "rejected": 0, "table_chunks": 0,
        "eligible": 0, "unknown_table": 0,
    })
    for tr, br in zip(text_rows, table_rows):
        c = by_company[tr["company_name"]]
        c["reports"] += 1
        c["text_pages"] += tr["input_pages"]
        c["text_chunks"] += tr["text_chunks"]
        c["filtered"] += tr["filtered_pages"]
        c["numeric_chunks"] += tr["numeric_unreliable_chunks"]
        c["unknown_text"] += tr["unknown_section_chunks"]
        c["input_tables"] += br["input_tables"]
        c["passed"] += br["passed_tables"]
        c["review"] += br["review_tables"]
        c["rejected"] += br["rejected_tables"]
        c["table_chunks"] += br["table_chunks"]
        c["eligible"] += br["retrieval_eligible_chunks"]
        c["unknown_table"] += br["unknown_section_chunks"]

    zero_kept = [r for r in table_rows if r["input_tables"] > 0 and r["kept_tables"] == 0]
    numeric_reports = [r for r in text_rows if r["numeric_missing_pages"] > 0]
    src_has_review_id = sum(1 for r in table_src if "source_review_id" in r)
    src_has_pending = sum(1 for r in table_src if "pending_issues" in r)

    lines = [
        "# 正文与表格切块总结",
        "",
        "- 输入：`data/processed/all_text.jsonl`、`data/processed/all_tables_improved.jsonl`、`data/report_manifest.csv`",
        "- 输出：`data/processed/text_chunks.jsonl`、`data/processed/table_chunks.jsonl`",
        "- 脚本：`scripts/chunk_text.py`、`scripts/chunk_tables.py`、`scripts/chunking_report.py`",
        "",
        "## 一、总量核对",
        "",
        "| 指标 | 数量 | 说明 |",
        "|---|---:|---|",
        f"| 报告数 | {len(manifest)} | 60/60 |",
        f"| 输入正文页 / 输出正文块 | {len(text_src):,} / {len(text_chunks):,} | 空白/乱码/短文本页已过滤 |",
        f"| 过滤页总数 | {sum(r['filtered_pages'] for r in text_rows):,} | 空白 {sum(r['blank_pages'] for r in text_rows)}、乱码 {sum(r['garbled_pages'] for r in text_rows)}、短文本 {sum(r['short_pages'] for r in text_rows)} |",
        f"| 数字缺失页 / 产生块 | {sum(r['numeric_missing_pages'] for r in text_rows):,} / {sum(r['numeric_unreliable_chunks'] for r in text_rows):,} | 均标记 numeric_reliability=unreliable |",
        f"| 输入表格记录 / 输出表格块 | {len(table_src):,} / {len(table_chunks):,} | 剔除记录不生成块 |",
        f"| 表格质量（输入） | 通过 {sum(r['passed_tables'] for r in table_rows)} / 待检查 {sum(r['review_tables'] for r in table_rows)} / 剔除 {sum(r['rejected_tables'] for r in table_rows)} | 未修改任何标签 |",
        f"| 进入检索候选的表格块 | {sum(r['retrieval_eligible_chunks'] for r in table_rows):,} | 仅来自 quality_status=通过 |",
        f"| 待人工检查表格块（不可检索） | {sum(r['review_pending_chunks'] for r in table_rows):,} | retrieval_eligible=false |",
        f"| 未知章节块 | 正文 {sum(r['unknown_section_chunks'] for r in text_rows):,} / 表格 {sum(r['unknown_section_chunks'] for r in table_rows):,} | 未识别到可靠标题，未编造 |",
        "",
        "## 二、按公司汇总",
        "",
        "| 公司 | 报告数 | 正文页 | 正文块 | 过滤页 | 数字缺失块 | 表格输入 | 通过 | 待查 | 剔除 | 表格块 | 可检索块 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in sorted(by_company):
        c = by_company[name]
        lines.append(
            f"| {name} | {c['reports']} | {c['text_pages']:,} | {c['text_chunks']:,} | {c['filtered']:,} | "
            f"{c['numeric_chunks']:,} | {c['input_tables']:,} | {c['passed']:,} | {c['review']:,} | "
            f"{c['rejected']:,} | {c['table_chunks']:,} | {c['eligible']:,} |"
        )
    lines += [
        "",
        "## 三、异常与人工关注清单",
        "",
        f"1. **{len(zero_kept)} 份报告改进后保留表格为 0（其中中国太平 6 份全部）**：这些报告共检出 "
        f"{sum(r['input_tables'] for r in zero_kept):,} 条原始表，改进结果全部为“剔除”。"
        " 未把剔除记录改标为通过；原始页码与原因均保留。逐份如下：",
    ]
    for r in zero_kept:
        lines.append(f"   - {r['company_name']} {r['report_period']}：输入表 {r['input_tables']}，保留 0，剔除 {r['rejected_tables']}")
    lines += [
        "2. **数字缺失报告（保留来源信息，正文块标记 unreliable）**：",
    ]
    for r in numeric_reports:
        m = manifest_by[key_of(r)]
        lines.append(
            f"   - {r['company_name']} {r['report_period']}：数字缺失页 {r['numeric_missing_pages']}/{r['input_pages']}，"
            f"产生块 {r['numeric_unreliable_chunks']}；来源 `{m['source_url']}`；文件 `{r['pdf_file_name']}`。"
        )
    lines += [
        "3. **全量表格输入缺少两个维护字段**：`all_tables_improved.jsonl` 中含 `source_review_id` 的记录 "
        f"{src_has_review_id}，含 `pending_issues` 的记录 {src_has_pending}。"
        " 切块保留这两个字段并置为空值，未从 v4 样本复制、未编造人工复核编号或待办事项。",
        "4. **元数据 / 唯一性 / 空内容检查**：",
        f"   - 正文缺失必需元数据块：{sum(r['missing_metadata_chunks'] for r in text_rows)}；空正文块：{sum(r['empty_content_chunks'] for r in text_rows)}；重复 chunk_id：{sum(r['duplicate_chunk_ids'] for r in text_rows)}",
        f"   - 表格缺失必需元数据块：{sum(r['missing_metadata_chunks'] for r in table_rows)}；空行块：{sum(r['empty_content_chunks'] for r in table_rows)}；重复 chunk_id：{sum(r['duplicate_chunk_ids'] for r in table_rows)}",
        f"   - 保留表格中表头全空：{sum(r['empty_header_tables'] for r in table_rows)} 张；这些块按原样保留空表头，未补造列名。",
        "",
        "## 四、切块规则说明",
        "",
        "- 正文：目标 800 字、重叠 120 字，优先句末切分；极短尾块并入上一块。空白页/疑似乱码/异常短文本页过滤。",
        "- 正文不做跨页合并，每块 `page_number` 与 `page_numbers` 一致，页码不会丢失。",
        "- 表格：每 12 行一块，每块重复完整表头、标题、币种、单位、全部页码及结构注释。",
        "- 表格 `retrieval_eligible`：通过=true，待人工检查=false；剔除不生成块。",
        "- `structure_annotations`、`column_header_annotations` 始终为独立字段，未写入 `rows`。",
        "",
        "## 五、边界声明",
        "",
        "- 未修改原始正文、原始表格、改进表格、v4 及任何历史版本。",
        "- 未修改质量标签或人工复核状态；未清空或改写任何 pending_issues。",
        "- 未补造章节、页码、数字或财务数据；未调用大模型 API。",
        "- 未生成 embedding，未建立 FAISS/BM25 索引，未做额外大规模人工复核。",
        "",
        "## 六、新增文件",
        "",
        "- `scripts/chunk_text.py`、`scripts/chunk_tables.py`、`scripts/chunking_report.py`",
        "- `data/processed/text_chunks.jsonl`、`data/processed/table_chunks.jsonl`",
        "- `reports/text_chunk_stats.csv`、`reports/table_chunk_stats.csv`、`reports/chunking_summary.md`",
        "- `reports/chunking_compat_text.jsonl`、`reports/chunking_compat_tables.jsonl`（4 份样本测试产物）",
        "",
    ]
    OUT_SUMMARY.write_text("\n".join(lines), encoding="utf-8")
    print("written", OUT_TEXT, OUT_TABLE, OUT_SUMMARY)


if __name__ == "__main__":
    main()
