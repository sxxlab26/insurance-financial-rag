# -*- coding: utf-8 -*-
"""表格切块：从 all_tables_improved.jsonl 生成按行切分的表格块。

- 输入只使用 data/processed/all_tables_improved.jsonl。
- 每个块重复完整表头、标题、币种、单位、全部页码与结构注释。
- 质量规则：通过 -> retrieval_eligible=true；待人工检查 -> false；剔除 -> 不生成块，仅统计。
- 不修改任何质量标签、复核状态、pending_issues；不补造章节、页码或数字。
- --test 只处理原有 4 份样本，输出到 reports/chunking_compat_tables.jsonl。
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ALL_TABLES = BASE / "data" / "processed" / "all_tables_improved.jsonl"
DEFAULT_OUT = BASE / "data" / "processed" / "table_chunks.jsonl"
TEST_OUT = BASE / "reports" / "chunking_compat_tables.jsonl"

TEST_COMPANIES = {"中国平安", "中国太保", "中国再保险", "友邦保险"}
TEST_PERIOD = "2025年度"
ROWS_PER_CHUNK = 12


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def chunk_id(rec, start, end):
    basis = "|".join([
        "table", rec.get("pdf_file_name", ""), rec.get("report_period", ""),
        str(rec.get("table_index", "")), ",".join(str(p) for p in rec.get("page_numbers", [])),
        str(start), str(end),
    ])
    return "TBL-" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def derive_section(rec):
    """仅依据表内已存在的规范标题推导；不做跨文件猜测。"""
    canonical = (rec.get("canonical_title") or "").strip()
    if canonical:
        return canonical
    return "未知章节"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ALL_TABLES))
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    ap.add_argument("--rows-per-chunk", type=int, default=ROWS_PER_CHUNK)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    out_path = Path(args.output)
    if args.test and args.output == str(DEFAULT_OUT):
        out_path = TEST_OUT
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rows = load_jsonl(Path(args.input))
    stats = Counter()
    rejected_reasons = Counter()
    seen_ids = set()
    duplicate_ids = 0

    with out_path.open("w", encoding="utf-8") as fout:
        for rec in rows:
            if args.test and not (
                rec.get("company_name") in TEST_COMPANIES and rec.get("report_period") == TEST_PERIOD
            ):
                continue
            quality = rec.get("quality_status", "")
            stats[f"table_{quality}"] += 1
            if quality == "剔除":
                for issue in rec.get("quality_issues", []) or []:
                    rejected_reasons[str(issue)] += 1
                continue

            table_rows = rec.get("rows", []) or []
            header = rec.get("header", []) or []
            if not table_rows:
                stats["kept_tables_without_rows"] += 1
                continue
            if not any(str(c).strip() for c in header):
                stats["kept_tables_without_header"] += 1

            page_numbers = rec.get("page_numbers", []) or []
            section = derive_section(rec)
            if section == "未知章节":
                stats["chunks_unknown_section_tables"] += 1
            review_status = rec.get("review_status", "")
            retrieval_eligible = quality == "通过"
            structure = rec.get("structure_annotations", []) or []
            column_struct = rec.get("column_header_annotations", []) or []

            n = args.rows_per_chunk
            for start in range(0, len(table_rows), n):
                end = min(start + n, len(table_rows))
                cid = chunk_id(rec, start, end)
                if cid in seen_ids:
                    duplicate_ids += 1
                    continue
                seen_ids.add(cid)
                out = {
                    "chunk_id": cid,
                    "company_name": rec.get("company_name", ""),
                    "stock_code": rec.get("stock_code", ""),
                    "report_year": rec.get("report_year"),
                    "report_period": rec.get("report_period", ""),
                    "report_type": rec.get("report_type", ""),
                    "section": section,
                    "page_numbers": list(page_numbers),
                    "source_url": rec.get("source_url", ""),
                    "pdf_file_name": rec.get("pdf_file_name", ""),
                    "table_title": rec.get("table_title", ""),
                    "canonical_title": rec.get("canonical_title", ""),
                    "currency": rec.get("currency", ""),
                    "unit": rec.get("unit", ""),
                    "header": list(header),
                    "rows": [list(r) for r in table_rows[start:end]],
                    "quality_status": quality,
                    "review_status": review_status,
                    "quality_issues": list(rec.get("quality_issues", []) or []),
                    "source_review_id": rec.get("source_review_id", ""),
                    "pending_issues": list(rec.get("pending_issues", []) or []),
                    "retrieval_eligible": retrieval_eligible,
                    "structure_annotations": list(structure),
                    "column_header_annotations": list(column_struct),
                    "row_start": start,
                    "row_end": end,
                    "row_count": end - start,
                    "source_table_index": rec.get("table_index"),
                    "extraction_method": rec.get("extraction_method", ""),
                    "chunking_method": "row_window_12_full_header",
                }
                fout.write(json.dumps(out, ensure_ascii=False) + "\n")
                stats["chunks"] += 1
                if retrieval_eligible:
                    stats["chunks_eligible"] += 1
                else:
                    stats["chunks_review_pending"] += 1
                if any(not str(c).strip() for c in header):
                    stats["chunks_with_empty_header_cell"] += 1

    print("DONE", json.dumps({
        "input_tables": len(rows),
        "quality": {k: v for k, v in stats.items() if k.startswith("table_")},
        "chunks": stats["chunks"],
        "retrieval_eligible_chunks": stats["chunks_eligible"],
        "review_pending_chunks": stats["chunks_review_pending"],
        "unknown_section_chunks": stats["chunks_unknown_section_tables"],
        "kept_tables_without_header": stats["kept_tables_without_header"],
        "duplicate_ids": duplicate_ids,
        "top_reject_reasons": rejected_reasons.most_common(8),
        "output": str(out_path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
