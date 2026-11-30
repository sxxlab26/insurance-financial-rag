#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_bm25_index.py — 用 jieba + rank-bm25 建立关键词检索索引。

规则：
- 正文块全部入索引（保留 numeric_reliability 字段）。
- 表格块仅 retrieval_eligible=true 入索引；待人工检查表格不入。
- 保留 chunk_id 与原始文本、公司/年份/类型/章节/页码等全部元数据。
- 索引以可 pickle 的形式落盘（语料 token + BM25Okapi 实例 + chunk_map）。

用法：
    python build_bm25_index.py            # 全量，输出 data/index/bm25/
    python build_bm25_index.py --test     # 200 块测试，输出 reports/bm25_test/
"""

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import jieba
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[1]
TEXT_CHUNKS = ROOT / "data" / "processed" / "text_chunks.jsonl"
TABLE_CHUNKS = ROOT / "data" / "processed" / "table_chunks.jsonl"
INDEX_DIR = ROOT / "data" / "index" / "bm25"
TEST_DIR = ROOT / "reports" / "bm25_test"


def load_jsonl(path):
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def doc_text(rec, source_type):
    head = " ".join(
        str(rec.get(k, "")) for k in ("company_name", "report_year", "report_period", "report_type", "section")
        if rec.get(k)
    )
    if source_type == "text":
        body = str(rec.get("text", ""))
    else:
        parts = [str(rec.get("table_title", "")), str(rec.get("canonical_title", ""))]
        header = rec.get("header") or []
        rows = rec.get("rows") or []
        if header:
            parts.append(" ".join(str(x) for x in header))
        for r in rows:
            parts.append(" ".join(str(x) for x in (r if isinstance(r, (list, tuple)) else [r])))
        body = "\n".join(p for p in parts if p)
    return (head + "\n" + body).strip()


def map_row(rec, source_type, idx):
    d = {
        "idx": idx,
        "chunk_id": rec.get("chunk_id", ""),
        "source_type": source_type,
        "company_name": rec.get("company_name", ""),
        "stock_code": rec.get("stock_code", ""),
        "report_year": rec.get("report_year", ""),
        "report_period": rec.get("report_period", ""),
        "report_type": rec.get("report_type", ""),
        "section": rec.get("section", ""),
        "page_number": rec.get("page_number", ""),
        "page_numbers": rec.get("page_numbers", []),
        "source_url": rec.get("source_url", ""),
        "pdf_file_name": rec.get("pdf_file_name", ""),
        "numeric_reliability": rec.get("numeric_reliability", ""),
        "quality_status": rec.get("quality_status", ""),
        "review_status": rec.get("review_status", ""),
        "retrieval_eligible": rec.get("retrieval_eligible", ""),
        "content": rec.get("text", "") if source_type == "text" else "",
    }
    if source_type == "table":
        d["table_title"] = rec.get("table_title", "")
        d["currency"] = rec.get("currency", "")
        d["unit"] = rec.get("unit", "")
        d["header"] = rec.get("header", [])
        d["rows"] = rec.get("rows", [])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    out_dir = TEST_DIR if args.test else INDEX_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    n_skip = 0
    for r in load_jsonl(TEXT_CHUNKS):
        rows.append((r, "text"))
    for r in load_jsonl(TABLE_CHUNKS):
        if r.get("retrieval_eligible") is not True:
            n_skip += 1
            continue
        rows.append((r, "table"))
    if args.test:
        rows = [x for x in rows if x[1] == "text"][:150] + [x for x in rows if x[1] == "table"][:50]
    print(f"[collect] docs={len(rows)} table_ineligible_skipped={n_skip}", flush=True)

    t0 = time.time()
    corpus, mapping = [], []
    for i, (rec, st) in enumerate(rows):
        text = doc_text(rec, st)
        toks = [w for w in jieba.lcut(text) if w.strip()]
        corpus.append(toks)
        mapping.append(map_row(rec, st, i))
        if (i + 1) % 5000 == 0:
            print(f"[tokenize] {i+1}/{len(rows)} elapsed={time.time()-t0:.1f}s", flush=True)
    print(f"[tokenize] DONE elapsed={time.time()-t0:.1f}s", flush=True)

    print("[bm25] fitting ...", flush=True)
    bm25 = BM25Okapi(corpus)
    with (out_dir / "bm25.pkl").open("wb") as f:
        pickle.dump({"bm25": bm25, "corpus": corpus}, f, protocol=pickle.HIGHEST_PROTOCOL)
    with (out_dir / "chunk_map.jsonl").open("w", encoding="utf-8") as f:
        for m in mapping:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    meta = {
        "model": "jieba + rank-bm25 (BM25Okapi)",
        "tokenizer": "jieba.lcut",
        "doc_count": len(corpus),
        "text_docs": sum(1 for _, t in rows if t == "text"),
        "table_docs": sum(1 for _, t in rows if t == "table"),
        "table_ineligible_skipped": n_skip,
        "eligible_rule": "text: all; table: retrieval_eligible==true only",
        "test_mode": bool(args.test),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] {out_dir} docs={len(corpus)} text={meta['text_docs']} table={meta['table_docs']}", flush=True)


if __name__ == "__main__":
    main()
