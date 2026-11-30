# -*- coding: utf-8 -*-
"""全量表格提取：对 60 份 PDF 产出原始表格与改进表格。

设计原则：
1. 直接 import scripts/table_parser_v2.py 的核心函数（build_page_candidate /
   same_columns / merge_cross_page / 标题与单位规则），不另起一套解析逻辑。
2. 用 PyMuPDF 文本预筛候选页，再把候选页交给 pdfplumber 与原解析器处理，
   避免对 13200 页全部执行 pdfplumber；预筛规则见 screen_candidate_pages。
3. 输出结构与 sample_tables.jsonl / sample_tables_improved.jsonl 兼容，并补入
   report_period / pdf_file_name / source_url 以及空的注释字段。
4. 只读 PDF 与清单；不修改 v4 及任何历史样本，不覆盖既有文件。
5. --test 只处理原有 4 份样本，输出到 reports/extraction_compat_tables*.jsonl。
"""
import argparse
import csv
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pdfplumber
import pymupdf

BASE = Path(__file__).resolve().parent.parent
SCRIPTS = BASE / "scripts"
MANIFEST = BASE / "data" / "report_manifest.csv"
DEFAULT_RAW = BASE / "data" / "processed" / "all_tables_raw.jsonl"
DEFAULT_IMPROVED = BASE / "data" / "processed" / "all_tables_improved.jsonl"
TEST_RAW = BASE / "reports" / "extraction_compat_tables_raw.jsonl"
TEST_IMPROVED = BASE / "reports" / "extraction_compat_tables_improved.jsonl"

TEST_COMPANIES = {"中国平安", "中国太保", "中国再保险", "友邦保险"}
TEST_PERIOD = "2025年度"

NUM_RE = re.compile(r"\d[\d,]*")
NUM_WORD_RE = re.compile(r"\d[\d,]*")
MIN_NUMERIC_WORDS = 6
STATEMENT_HEAD_RE = re.compile(
    r"(合并|合併|母公司|公司)?\s*(资产负债表|資產負債表|利润表|利潤表|现金流量表|現金流量表|"
    r"综合收益表|綜合收益表|全面收入表|权益变动表|權益變動表|财务状况表|財務狀況表|损益表|損益表)"
)
FOCUS_TEXT_RE = re.compile(
    r"投资收益|投資收益|保险服务收入|保險服務收入|保险服务费用|保險服務費用|"
    r"保险合同负债|保險合約負債|净利润|淨利潤|营业收入|營業收入|投资回报|投資回報"
)
TABLE_SETTINGS = {"vertical_strategy": "text", "horizontal_strategy": "text"}

# ---------------------------------------------------------------------------
# 复用现有解析器：只加载模块，不修改 table_parser_v2.py
# ---------------------------------------------------------------------------
_spec = importlib.util.spec_from_file_location("table_parser_v2", SCRIPTS / "table_parser_v2.py")
tp2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tp2)


def derive_year(period: str):
    m = re.search(r"(20\d{2})", period or "")
    return int(m.group(1)) if m else None


def load_manifest(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def iter_reports(rows, test_mode: bool):
    for r in rows:
        if r["download_status"] != "成功" or not r["local_path"].strip():
            continue
        if test_mode and not (r["company_name"] in TEST_COMPANIES and r["report_period"] == TEST_PERIOD):
            continue
        yield r


def screen_candidate_pages(pdf_path: Path):
    """用 PyMuPDF 词坐标低成本筛出可能含表格的页号（1 基）。

    规则：页首 8 行出现规范财务报表标题，或页面含 >=6 个独立数字词。
    词级统计比按行统计召回更高（可捕获数字与文字在同一行被拆分的情况）。
    被筛掉的页不会进入 pdfplumber；这是性能预筛，不是质量判定。
    """
    candidates = []
    with pymupdf.open(str(pdf_path)) as doc:
        total = doc.page_count
        for i in range(total):
            page = doc.load_page(i)
            numeric_words = sum(
                1 for w in page.get_text("words") if NUM_WORD_RE.fullmatch(w[4].strip())
            )
            has_head_title = False
            if numeric_words < MIN_NUMERIC_WORDS:
                lines = page.get_text("text").splitlines()
                head = [re.sub(r"\s+", "", line) for line in lines[:8] if line.strip()]
                has_head_title = any(STATEMENT_HEAD_RE.search(line) for line in head)
            if numeric_words >= MIN_NUMERIC_WORDS or has_head_title:
                candidates.append(i + 1)
    return candidates, total


def normalize_cell(value):
    if value is None:
        return ""
    return str(value).strip()


def numeric_cell_count(table):
    return sum(1 for row in table for cell in row if tp2.NUM_TOKEN_RE.fullmatch(normalize_cell(cell)))


def numeric_row_count(table):
    return sum(1 for row in table if any(tp2.NUM_TOKEN_RE.fullmatch(normalize_cell(c)) for c in row))


def title_keywords(page_text: str):
    """与原 sample_tables.jsonl 的 matched_title_keywords / page_text_evidence 对齐。"""
    norm = re.sub(r"\s+", "", page_text or "")
    matched = []
    for pattern, canonical in tp2.TITLE_RULES:
        m = pattern.search(norm)
        if m:
            matched.append(canonical)
    for kw in tp2.FOCUS_KEYWORDS:
        if kw in norm and kw not in matched:
            matched.append(kw)
    # 原 Extraction 记录保留页面实际用词；找不到规范标题时保留命中的关键词自身
    evidence = list(matched)
    if not evidence:
        m = STATEMENT_HEAD_RE.search(norm)
        if m:
            evidence = [m.group(0)]
    return matched, evidence[:6]


def build_raw_record(meta, page_no, idx, table, page_text, flags):
    content = [[normalize_cell(c) for c in row] for row in table]
    matched, evidence = title_keywords(page_text)
    rec = {
        "company_name": meta["company_name"],
        "stock_code": meta["stock_code"],
        "report_year": meta["report_year"],
        "report_type": meta["report_type"],
        "report_period": meta["report_period"],
        "page_number": page_no,
        "table_index": idx,
        "table_content": content,
        "extraction_method": "pdfplumber.text",
        "rows": len(content),
        "cols": max((len(row) for row in content), default=0),
        "numeric_cells": numeric_cell_count(content),
        "numeric_rows": numeric_row_count(content),
        "matched_title_keywords": matched,
        "page_text_evidence": evidence,
        "source_url": meta["source_url"],
        "pdf_file_name": meta["pdf_file_name"],
        "raw_quality_flags": flags,
    }
    return rec


def raw_flags(table, page_text):
    flags = []
    rows = len(table)
    cols = max((len(row) for row in table), default=0)
    nc = numeric_cell_count(table)
    if rows < 8:
        flags.append("行数偏少，可能为摘要小表")
    if cols < 3:
        flags.append("列数偏少，可能为单列文本被误判为表格")
    if nc < 8:
        flags.append("数值单元格偏少，可能为说明性表格")
    if not title_keywords(page_text)[0]:
        flags.append("未命中表格标题关键词")
    if any(len(normalize_cell(c)) == 1 and re.match(r"[\u4e00-\u9fff]", normalize_cell(c))
           for row in table for c in row):
        flags.append("存在页边单字，可能混入竖排栏目或页眉")
    return flags


def base_record(r, meta):
    return {
        "company_name": r["company_name"],
        "stock_code": r["stock_code"],
        "report_year": meta["report_year"],
        "report_type": r["report_type"],
        "report_period": r["report_period"],
        "source_url": r["source_url"],
        "pdf_file_name": meta["pdf_file_name"],
        "review_status": "未人工复核",
        "structure_annotations": [],
        "column_header_annotations": [],
    }


def finalize_improved(t, base, table_index):
    out = dict(base)
    for k in [
        "table_title", "canonical_title", "page_numbers", "currency", "unit",
        "header", "rows", "extraction_method", "quality_status", "quality_issues",
    ]:
        out[k] = t.get(k)
    for k in ["_anchors", "_note_anchor", "_has_own_heading", "_row_count", "_two_value_rows"]:
        out.pop(k, None)
    out["table_index"] = table_index
    return out


def rejected_record(base, page_no, idx, reasons):
    out = dict(base)
    out.update({
        "table_title": "",
        "canonical_title": "",
        "page_numbers": [page_no],
        "currency": "",
        "unit": "",
        "header": [],
        "rows": [],
        "extraction_method": "rejected_by_table_parser_v2",
        "quality_status": "剔除",
        "quality_issues": reasons,
        "table_index": idx,
        "source_page_record": "data/processed/all_tables_raw.jsonl",
    })
    return out


def process_report(r, test_mode):
    pdf_path = BASE / r["local_path"]
    meta_base = {
        "company_name": r["company_name"],
        "stock_code": r["stock_code"],
        "report_year": derive_year(r["report_period"]),
        "report_type": r["report_type"],
        "report_period": r["report_period"],
        "source_url": r["source_url"],
        "pdf_file_name": pdf_path.name,
    }
    candidates, total_pages = screen_candidate_pages(pdf_path)
    cand_set = set(candidates)
    raw_records = []
    page_candidates = {}
    candidate_page_stats = Counter()

    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_no in candidates:
            page = pdf.pages[page_no - 1]
            try:
                page_text = page.extract_text(x_tolerance=1, y_tolerance=2) or ""
            except Exception as e:
                candidate_page_stats["text_error"] += 1
                page_text = ""
            # 改进解析器：完全复用 table_parser_v2 的候选构建逻辑
            try:
                cand = tp2.build_page_candidate(
                    page, dict(meta_base, page_number=page_no), page_text
                )
            except Exception as e:
                candidate_page_stats["improved_error"] += 1
                cand = None
            if cand:
                page_candidates[page_no] = cand
                candidate_page_stats["improved_candidate"] += 1

            # 原始表格：保留无法可靠识别的记录并标注问题，不伪造行列
            try:
                tables = page.extract_tables(table_settings=TABLE_SETTINGS) or []
            except Exception as e:
                candidate_page_stats["raw_error"] += 1
                tables = []
            for idx, table in enumerate(tables):
                if not table or not any(any(normalize_cell(c) for c in row) for row in table):
                    continue
                rec = build_raw_record(
                    meta_base, page_no, idx, table, page_text, raw_flags(table, page_text)
                )
                raw_records.append(rec)
                candidate_page_stats["raw_table"] += 1

    # 与原解析器一致的续页归属与跨页合并逻辑
    accepted = []
    last = None
    for pno in sorted(page_candidates):
        cand = page_candidates[pno]
        if cand["canonical_title"] or cand["table_title"]:
            accepted.append(cand)
            last = cand
        elif (last and pno == last["page_numbers"][-1] + 1
              and tp2.same_columns(cand, last) and not cand["_has_own_heading"]):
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

    merged = tp2.merge_cross_page(accepted)
    improved_records = []
    base = base_record(r, meta_base)
    for idx, t in enumerate(merged):
        improved_records.append(finalize_improved(t, base, idx))

    # 原始表中未被改进结果覆盖的页，保留为"剔除"记录并说明原因
    covered_pages = set()
    for t in merged:
        covered_pages.update(t["page_numbers"])
    rejected_by_page = {}
    for rec in raw_records:
        pno = rec["page_number"]
        if pno in cand_set and pno not in covered_pages:
            reasons = [
                f for f in rec["raw_quality_flags"]
                if f != "未命中表格标题关键词"
            ] or ["未通过改进解析器质量门槛"]
            reasons.append("改进解析器未在该页构建出合格表格候选")
            rejected_by_page.setdefault(pno, reasons)
    for idx, (pno, reasons) in enumerate(sorted(rejected_by_page.items()), start=len(merged)):
        improved_records.append(rejected_record(base, pno, idx, reasons))

    return {
        "company": r["company_name"],
        "period": r["report_period"],
        "page_count": total_pages,
        "candidate_pages": len(candidates),
        "raw_records": raw_records,
        "improved_records": improved_records,
        "stats": dict(candidate_page_stats),
        "merged_cross_page": sum(1 for t in merged if len(t["page_numbers"]) > 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--raw-output", default=str(DEFAULT_RAW))
    ap.add_argument("--improved-output", default=str(DEFAULT_IMPROVED))
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    raw_out = Path(args.raw_output)
    imp_out = Path(args.improved_output)
    if args.test:
        raw_out = TEST_RAW
        imp_out = TEST_IMPROVED
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    imp_out.parent.mkdir(parents=True, exist_ok=True)

    rows = load_manifest(Path(args.manifest))
    reports = list(iter_reports(rows, args.test))
    print(f"reports={len(reports)} raw={raw_out} improved={imp_out}")

    summary = []
    with raw_out.open("w", encoding="utf-8") as fr, imp_out.open("w", encoding="utf-8") as fi:
        for r in reports:
            result = process_report(r, args.test)
            for rec in result["raw_records"]:
                fr.write(json.dumps(rec, ensure_ascii=False) + "\n")
            for rec in result["improved_records"]:
                fi.write(json.dumps(rec, ensure_ascii=False) + "\n")
            q = Counter(x["quality_status"] for x in result["improved_records"])
            summary.append({
                "company": result["company"],
                "period": result["period"],
                "page_count": result["page_count"],
                "candidate_pages": result["candidate_pages"],
                "raw_tables": len(result["raw_records"]),
                "improved_total": len(result["improved_records"]),
                "quality": dict(q),
                "cross_page_merged": result["merged_cross_page"],
                "candidate_stats": result["stats"],
            })
            print(f"  {result['company']} {result['period']}: pages={result['page_count']} "
                  f"cand={result['candidate_pages']} raw={len(result['raw_records'])} "
                  f"improved={len(result['improved_records'])} quality={dict(q)}")

    print("DONE", json.dumps({
        "reports": len(reports),
        "raw_total": sum(x["raw_tables"] for x in summary),
        "improved_total": sum(x["improved_total"] for x in summary),
        "quality": dict(Counter({
            k: sum(x["quality"].get(k, 0) for x in summary)
            for k in ["通过", "待人工检查", "剔除"]
        })),
        "raw_output": str(raw_out),
        "improved_output": str(imp_out),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
