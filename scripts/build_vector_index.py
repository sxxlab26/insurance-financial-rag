#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_vector_index.py — 用本地 BGE-small-zh-v1.5 在 CPU 上分批编码并构建 FAISS 向量索引。

设计要点：
- 只用本地模型目录 models/bge-small-zh-v1.5，不调用在线 API。
- CPU 分批编码（batch_size 从 4 起），每片向量落盘为 .npy，避免一次性占用大量内存。
- 支持断点续跑：已编码的 chunk_id 从分片元数据恢复，跳过不重复编码。
- 正文块全部入索引（保留 numeric_reliability）；表格块仅 retrieval_eligible=true 入索引。
- 最终合并分片向量建 FAISS IndexFlatIP（向量已 L2 归一化，内积即余弦相似度）。
- chunk_id -> 索引位置映射写入 chunk_map.jsonl，含溯源与质量字段。

用法：
    python build_vector_index.py --test                 # 200 块小规模测试，输出到 reports/vector_test/
    python build_vector_index.py                        # 全量，输出到 data/index/vector/
    python build_vector_index.py --batch-size 4 --part-size 200
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "bge-small-zh-v1.5"
TEXT_CHUNKS = ROOT / "data" / "processed" / "text_chunks.jsonl"
TABLE_CHUNKS = ROOT / "data" / "processed" / "table_chunks.jsonl"
INDEX_DIR = ROOT / "data" / "index" / "vector"
TEST_DIR = ROOT / "reports" / "vector_test"

QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


def load_jsonl(path):
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def make_doc_text(rec, source_type):
    """构造用于编码的文本文档。表格块把标题/表头/行文本化，保持行列语义。"""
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
            parts.append("表头：" + " | ".join(str(x) for x in header))
        for r in rows:
            parts.append(" | ".join(str(x) for x in (r if isinstance(r, (list, tuple)) else [r])))
        body = "\n".join(p for p in parts if p)
    return (head + "\n" + body).strip()


def map_row(rec, source_type, idx):
    """写入 chunk_map 的最小充分字段：溯源 + 质量 + 原文。"""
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


def collect_rows(test_mode):
    rows = []
    text = load_jsonl(TEXT_CHUNKS)
    for r in text:
        rows.append((r, "text"))
    table = load_jsonl(TABLE_CHUNKS)
    n_table_skip = 0
    for r in table:
        if r.get("retrieval_eligible") is not True:
            n_table_skip += 1
            continue
        rows.append((r, "table"))
    if test_mode:
        # 测试模式：取正文 150 + 表格 50（若表格不足则正文补齐到 200）
        texts = [x for x in rows if x[1] == "text"][:150]
        tables = [x for x in rows if x[1] == "table"][:50]
        rows = texts + tables
        if len(rows) < 200:
            extra = [x for x in rows if x[1] == "text" and x not in texts][: 200 - len(rows)]
            rows += extra
    return rows, n_table_skip


def existing_ids(parts_dir):
    done = set()
    if not parts_dir.exists():
        return done
    for mp in sorted(parts_dir.glob("part_*_meta.jsonl")):
        with mp.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        done.add(json.loads(line)["chunk_id"])
                    except Exception:
                        pass
    return done


def write_part(parts_dir, part_no, vecs, metas):
    vpath = parts_dir / f"part_{part_no:04d}.npy"
    mpath = parts_dir / f"part_{part_no:04d}_meta.jsonl"
    np.save(vpath, np.asarray(vecs, dtype=np.float32))
    with mpath.open("w", encoding="utf-8") as f:
        for m in metas:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    return vpath


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="200 块小规模测试")
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--part-size", type=int, default=200, help="每个落盘分片的向量数")
    ap.add_argument("--max-text", type=int, default=512, help="模型最大序列长度")
    args = ap.parse_args()

    out_dir = TEST_DIR if args.test else INDEX_DIR
    parts_dir = out_dir / "parts"
    out_dir.mkdir(parents=True, exist_ok=True)
    parts_dir.mkdir(parents=True, exist_ok=True)

    rows, n_table_skip = collect_rows(args.test)
    done = existing_ids(parts_dir)
    pending = [(r, t) for (r, t) in rows if r.get("chunk_id", "") not in done]
    print(f"[collect] total={len(rows)} already_encoded={len(done)} pending={len(pending)} "
          f"table_skipped(ineligible)={n_table_skip}", flush=True)
    if args.test:
        print("[mode] TEST — 输出到 reports/vector_test/", flush=True)

    if not pending:
        print("[info] 无待编码记录，直接进入合并阶段", flush=True)
    else:
        from sentence_transformers import SentenceTransformer
        import torch
        torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
        print(f"[model] loading {MODEL_PATH} on CPU ...", flush=True)
        model = SentenceTransformer(str(MODEL_PATH), device="cpu")
        model.max_seq_length = args.max_text
        dim = model.get_sentence_embedding_dimension()
        print(f"[model] loaded, dim={dim}, max_seq_length={model.max_seq_length}", flush=True)

        buf_vecs, buf_metas = [], []
        part_no = 0
        for p in sorted(parts_dir.glob("part_*_meta.jsonl")):
            k = int(p.stem.split("_")[1])
            part_no = max(part_no, k + 1)
        t0 = time.time()
        for i in range(0, len(pending), args.batch_size):
            batch = pending[i : i + args.batch_size]
            docs = [make_doc_text(r, t) for (r, t) in batch]
            vecs = model.encode(
                docs,
                batch_size=len(batch),
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            for (r, t), v in zip(batch, vecs):
                buf_vecs.append(v)
                buf_metas.append(map_row(r, t, -1))  # idx 在合并阶段统一赋值
            if len(buf_vecs) >= args.part_size:
                write_part(parts_dir, part_no, buf_vecs, buf_metas)
                part_no += 1
                buf_vecs, buf_metas = [], []
            if (i // args.batch_size + 1) % 25 == 0:
                el = time.time() - t0
                done_n = len(done) + i + len(batch)
                print(f"[encode] {done_n}/{len(rows)} elapsed={el:.1f}s", flush=True)
        if buf_vecs:
            write_part(parts_dir, part_no, buf_vecs, buf_metas)
            part_no += 1
        print(f"[encode] DONE, parts={part_no}, elapsed={time.time()-t0:.1f}s", flush=True)

    # ---- 合并分片 -> FAISS 索引 + chunk_map ----
    import faiss
    map_path = out_dir / "chunk_map.jsonl"
    idx = 0
    total_added = 0
    with map_path.open("w", encoding="utf-8") as mf:
        for vp in sorted(parts_dir.glob("part_*.npy")):
            vecs = np.load(vp)
            mp = parts_dir / (vp.stem + "_meta.jsonl")
            metas = [json.loads(l) for l in mp.open(encoding="utf-8") if l.strip()]
            assert len(vecs) == len(metas), (vp, len(vecs), len(metas))
            if total_added == 0:
                index = faiss.IndexFlatIP(vecs.shape[1])
            index.add(np.ascontiguousarray(vecs, dtype=np.float32))
            for m in metas:
                m["idx"] = idx
                mf.write(json.dumps(m, ensure_ascii=False) + "\n")
                idx += 1
            total_added += len(vecs)
    if total_added == 0:
        print("[ERROR] 没有可合并的向量", flush=True)
        sys.exit(2)
    # faiss.write_index 在 Windows 下无法直接写含中文的路径；
    # 先在内存序列化为 bytes，再由 Python 写文件（读取端用 faiss.deserialize_index 对应）。
    idx_bytes = faiss.serialize_index(index)
    (out_dir / "faiss.index").write_bytes(bytes(idx_bytes))
    dim = index.d

    meta = {
        "model_name": "BAAI/bge-small-zh-v1.5",
        "model_path": str(MODEL_PATH),
        "device": "cpu",
        "embedding_dim": dim,
        "index_type": "IndexFlatIP (L2-normalized, cosine)",
        "query_instruction": QUERY_INSTRUCTION,
        "document_instruction": "",
        "total_vectors": total_added,
        "text_vectors": None,  # 下方统计
        "table_vectors": None,
        "test_mode": bool(args.test),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    src_count = {"text": 0, "table": 0}
    with map_path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                src_count[json.loads(line)["source_type"]] += 1
    meta["text_vectors"] = src_count["text"]
    meta["table_vectors"] = src_count["table"]
    meta["eligible_rule"] = "text: all (numeric_reliability preserved); table: retrieval_eligible==true only"
    (out_dir / "model_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] index={out_dir/'faiss.index'} vectors={total_added} dim={dim} "
          f"text={meta['text_vectors']} table={meta['table_vectors']}", flush=True)


if __name__ == "__main__":
    main()
