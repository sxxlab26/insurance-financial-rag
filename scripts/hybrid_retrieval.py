#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hybrid_retrieval.py — 统一混合检索接口（向量 + BM25 + RRF 融合）。

用法（命令行）：
    python hybrid_retrieval.py "中国平安2025年净利润是多少"
    python hybrid_retrieval.py --questions questions.txt      # 每行一个问题，输出 JSON
    python hybrid_retrieval.py --test                          # 用 reports 下的测试索引

作为模块：
    from hybrid_retrieval import HybridRetriever
    hr = HybridRetriever()
    result = hr.retrieve("问题", top_k=10)

RRF 融合实现：
    score(d) = Σ_over_lists  1 / (k + rank_list(d))，k=60（标准取值）。
    两路各自取 Top 10 参与融合；未出现在某路的结果该路贡献 0。
    每条结果保留原始排名（vector_rank / bm25_rank，未命中为 None）与得分。

质量约束：
    - numeric_reliability=unreliable 的正文块可参与一般文本检索，
      但在结果中标注 numeric_reliability，供上层判定“不得作为财务数字可靠证据”。
    - 表格块仅 retrieval_eligible=true 入索引（在建索引阶段已过滤），本接口不额外放行。
"""

import argparse
import json
import pickle
import re
import sys
from pathlib import Path

import faiss
import numpy as np
import jieba
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
VECTOR_DIR = ROOT / "data" / "index" / "vector"
BM25_DIR = ROOT / "data" / "index" / "bm25"
TEST_VECTOR_DIR = ROOT / "reports" / "vector_test"
TEST_BM25_DIR = ROOT / "reports" / "bm25_test"
MODEL_PATH = ROOT / "models" / "bge-small-zh-v1.5"
TOP_N = 10
RRF_K = 60

TRACE_FIELDS = (
    "chunk_id", "company_name", "report_year", "report_period", "report_type",
    "section", "page_number", "page_numbers", "source_url", "pdf_file_name",
    "source_type", "numeric_reliability", "quality_status", "review_status",
    "retrieval_eligible", "content", "table_title", "currency", "unit", "header", "rows",
)

# 用户显式提到公司/年份/报告类型时，在候选阶段严格过滤，而不是在 Top10 之后补过滤。
# 别名按长度倒序匹配，避免“太平/太保”等短词误命中。
COMPANY_ALIASES = {
    "中国平安": ("中国平安", "平安保险", "平安"),
    "中国人保": ("中国人保", "中国人民保险", "人保"),
    "中国太保": ("中国太保", "太平洋保险", "太保"),
    "友邦保险": ("友邦保险", "友邦", "AIA", "aia"),
    "众安在线": ("众安在线", "众安"),
    "中国再保险": ("中国再保险", "中国再保", "中再"),
    "中国人寿": ("中国人寿", "国寿"),
    "中国太平": ("中国太平", "太平保险", "太平"),
    "新华保险": ("新华保险", "新华"),
    "阳光保险": ("阳光保险", "阳光"),
}
_ALIAS_ITEMS = sorted(
    ((alias, company) for company, aliases in COMPANY_ALIASES.items() for alias in aliases),
    key=lambda item: -len(item[0]),
)
_YEAR_RE = re.compile(r"(20\d{2})")
_MIDTERM_WORDS = ("中期报告", "半年度报告", "半年报", "中报", "中期业绩")
_ANNUAL_WORDS = ("年度报告", "年度业绩", "年报")


def extract_filters(query):
    """从自然语言问题中提取显式元数据约束；未提及的字段保持为空（不强行过滤）。"""
    text = str(query or "")
    lower = text.lower()
    companies = []
    for alias, company in _ALIAS_ITEMS:
        if alias.lower() in lower and company not in companies:
            companies.append(company)
    years = sorted({int(y) for y in _YEAR_RE.findall(text)})
    report_types = []
    if any(w in text for w in _MIDTERM_WORDS):
        report_types.append("中期报告/半年报")
    if any(w in text for w in _ANNUAL_WORDS):
        report_types.append("年度报告")
    return {"companies": companies, "years": years, "report_types": report_types}


def describe_filters(filters):
    parts = []
    if filters.get("companies"):
        parts.append("公司=" + "/".join(filters["companies"]))
    if filters.get("years"):
        parts.append("报告年份=" + "/".join(str(y) for y in filters["years"]))
    if filters.get("report_types"):
        parts.append("报告类型=" + "/".join(filters["report_types"]))
    return parts


class HybridRetriever:
    def __init__(self, test=False, top_n=TOP_N, rrf_k=RRF_K):
        self.vdir = TEST_VECTOR_DIR if test else VECTOR_DIR
        self.bdir = TEST_BM25_DIR if test else BM25_DIR
        self.top_n = top_n
        self.rrf_k = rrf_k
        # 向量索引（中文路径：先读 bytes -> uint8 数组 -> deserialize）
        self.index = faiss.deserialize_index(np.frombuffer((self.vdir / "faiss.index").read_bytes(), dtype=np.uint8))
        self.vec_map = [json.loads(l) for l in (self.vdir / "chunk_map.jsonl").open(encoding="utf-8") if l.strip()]
        self.vec_meta = json.loads((self.vdir / "model_meta.json").read_text(encoding="utf-8"))
        # 模型
        self.model = SentenceTransformer(str(MODEL_PATH), device="cpu")
        self.model.max_seq_length = 512
        self.instruction = self.vec_meta.get("query_instruction", "")
        # BM25
        with (self.bdir / "bm25.pkl").open("rb") as f:
            blob = pickle.load(f)
        self.bm25 = blob["bm25"]
        self.bm_map = [json.loads(l) for l in (self.bdir / "chunk_map.jsonl").open(encoding="utf-8") if l.strip()]

    def _trace(self, rec, extra):
        d = {k: rec.get(k) for k in TRACE_FIELDS}
        d.update(extra)
        return d

    def _make_mask(self, filters):
        """生成候选文档布尔掩码；无显式约束时返回 None（不强行过滤）。"""
        if not (filters.get("companies") or filters.get("years") or filters.get("report_types")):
            return None
        mask = np.ones(len(self.vec_map), dtype=bool)
        if filters.get("companies"):
            mask &= np.array([r.get("company_name") in filters["companies"] for r in self.vec_map], dtype=bool)
        if filters.get("years"):
            mask &= np.array([str(r.get("report_year")) in {str(y) for y in filters["years"]} for r in self.vec_map], dtype=bool)
        if filters.get("report_types"):
            mask &= np.array([r.get("report_type") in filters["report_types"] for r in self.vec_map], dtype=bool)
        return mask

    def vector_search(self, query, top_n=None, mask=None):
        n = top_n or self.top_n
        # 过滤时在候选阶段扩大召回池，保证拿到的是“符合条件且语义最相关”的文档，
        # 而不是先取 Top10 再看运气是否碰巧匹配。
        pool = min(len(self.vec_map), max(n * 30, 500)) if mask is not None else n
        q = (self.instruction + query) if self.instruction else query
        v = self.model.encode([q], normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
        D, I = self.index.search(np.ascontiguousarray(v, dtype=np.float32), pool)
        out = []
        for score, idx in zip(D[0], I[0]):
            if idx < 0 or idx >= len(self.vec_map):
                continue
            if mask is not None and not mask[idx]:
                continue
            rank = len(out) + 1
            out.append(self._trace(self.vec_map[idx], {
                "vector_rank": rank,
                "vector_score": round(float(score), 6),
                "bm25_rank": None,
                "bm25_score": None,
            }))
            if len(out) >= n:
                break
        return out

    def bm25_search(self, query, top_n=None, mask=None):
        n = top_n or self.top_n
        toks = [w for w in jieba.lcut(query) if w.strip()]
        scores = self.bm25.get_scores(toks)
        if mask is not None:
            scores = np.where(mask, scores, -1.0)
        order = np.argsort(-scores)[:n]
        out = []
        for rank, idx in enumerate(order, start=1):
            if idx < 0 or idx >= len(self.bm_map) or scores[idx] <= 0:
                continue
            out.append(self._trace(self.bm_map[idx], {
                "vector_rank": None,
                "vector_score": None,
                "bm25_rank": rank,
                "bm25_score": round(float(scores[idx]), 6),
            }))
        return out

    def rrf_fuse(self, vec_results, bm_results, top_n=None):
        n = top_n or self.top_n
        scores, hit = {}, {}
        for r in vec_results:
            cid = r["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (self.rrf_k + r["vector_rank"])
            hit.setdefault(cid, {"v": None, "b": None})["v"] = r
        for r in bm_results:
            cid = r["chunk_id"]
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (self.rrf_k + r["bm25_rank"])
            hit.setdefault(cid, {"v": None, "b": None})["b"] = r
        order = sorted(scores, key=lambda c: (-scores[c], c))
        fused = []
        for rank, cid in enumerate(order[:n], start=1):
            h = hit[cid]
            base = h["v"] or h["b"]
            d = self._trace(base, {
                "rrf_rank": rank,
                "rrf_score": round(scores[cid], 8),
                "vector_rank": h["v"]["vector_rank"] if h["v"] else None,
                "vector_score": h["v"]["vector_score"] if h["v"] else None,
                "bm25_rank": h["b"]["bm25_rank"] if h["b"] else None,
                "bm25_score": h["b"]["bm25_score"] if h["b"] else None,
            })
            fused.append(d)
        return fused

    def retrieve(self, query, top_n=None, apply_filters=True):
        n = top_n or self.top_n
        filters = extract_filters(query) if apply_filters else {"companies": [], "years": [], "report_types": []}
        mask = self._make_mask(filters)
        v = self.vector_search(query, n, mask)
        b = self.bm25_search(query, n, mask)
        f = self.rrf_fuse(v, b, n)
        applied = bool(filters["companies"] or filters["years"] or filters["report_types"])
        if not applied:
            message = "问题未显式指定公司/年份/报告类型，未应用元数据过滤。"
        elif not f:
            message = "已按 " + "、".join(describe_filters(filters)) + " 严格过滤，但没有找到匹配证据；不会放宽条件，也不会使用不匹配结果作答。"
        elif len(f) < n:
            message = "已按 " + "、".join(describe_filters(filters)) + f" 严格过滤，仅找到 {len(f)} 条匹配证据（少于 Top{n}）；未放宽条件。"
        else:
            message = "已按 " + "、".join(describe_filters(filters)) + f" 严格过滤，找到 {len(f)} 条匹配证据。"
        return {
            "query": query,
            "vector_top10": v,
            "bm25_top10": b,
            "fused_top10": f,
            "filter_info": {
                "applied": applied,
                "filters": filters,
                "matched_docs": int(mask.sum()) if mask is not None else len(self.vec_map),
                "vector_hits": len(v),
                "bm25_hits": len(b),
                "fused_hits": len(f),
                "insufficient": applied and len(f) == 0,
                "message": message,
            },
        }


def brief(r):
    return {
        "chunk_id": r["chunk_id"],
        "source_type": r["source_type"],
        "company": r["company_name"],
        "year": r["report_year"],
        "report_type": r["report_type"],
        "section": r["section"],
        "page": r["page_number"] if r["source_type"] == "text" else r["page_numbers"],
        "numeric_reliability": r.get("numeric_reliability", ""),
        "vector_rank": r.get("vector_rank"),
        "bm25_rank": r.get("bm25_rank"),
        "rrf_rank": r.get("rrf_rank"),
        "content": (r.get("content") or "")[:120].replace("\n", " "),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--questions", help="问题文件，每行一个")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--top-k", type=int, default=TOP_N)
    args = ap.parse_args()

    hr = HybridRetriever(test=args.test, top_n=args.top_k)
    if args.questions:
        questions = [l.strip() for l in Path(args.questions).read_text(encoding="utf-8").splitlines() if l.strip()]
        out = [hr.retrieve(q, args.top_k) for q in questions]
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.question:
        out = hr.retrieve(args.question, args.top_k)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("请提供问题，或使用 --questions 指定问题文件", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
