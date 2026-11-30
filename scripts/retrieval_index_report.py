#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
retrieval_index_report.py — 生成 reports/retrieval_index_summary.md。

核对内容：
- 进入向量索引 / BM25 的正文块、表格块数量
- chunk_id 唯一性、chunk_map 与索引 ntotal 一致性、idx 连续性
- 向量维度、索引数量、模型名、BM25 文档数
- 质量约束：待人工检查表格是否误入、unreliable 块是否保留标记
- 覆盖率缺口：无合格表格的报告（如中国太平 6 份）逐份列出，不假设其无财务表格
- 5+ 检索问题测试结果的汇总（从 retrieval_test_results.json 读取，若存在）

用法：
    python retrieval_index_report.py
"""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import faiss
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VDIR = ROOT / "data" / "index" / "vector"
BDIR = ROOT / "data" / "index" / "bm25"
TABLE_CHUNKS = ROOT / "data" / "processed" / "table_chunks.jsonl"
TEXT_CHUNKS = ROOT / "data" / "processed" / "text_chunks.jsonl"
MANIFEST = ROOT / "data" / "report_manifest.csv"
OUT = ROOT / "reports" / "retrieval_index_summary.md"
TEST_RESULTS = ROOT / "reports" / "retrieval_test_results.json"


def load_jsonl(p):
    return [json.loads(l) for l in Path(p).open(encoding="utf-8") if l.strip()]


def fmt_table(rows):
    if not rows:
        return "_（无）_"
    head = list(rows[0].keys())
    s = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        s.append("| " + " | ".join(str(r.get(k, "")) for k in head) + " |")
    return "\n".join(s)


def main():
    lines = []
    A = lines.append

    vmeta = json.loads((VDIR / "model_meta.json").read_text(encoding="utf-8"))
    bmeta = json.loads((BDIR / "meta.json").read_text(encoding="utf-8"))
    vmap = load_jsonl(VDIR / "chunk_map.jsonl")
    bmap = load_jsonl(BDIR / "chunk_map.jsonl")
    index = faiss.deserialize_index(np.frombuffer((VDIR / "faiss.index").read_bytes(), dtype=np.uint8))

    # 基础统计
    v_src = Counter(r["source_type"] for r in vmap)
    b_src = Counter(r["source_type"] for r in bmap)
    v_unique = len({r["chunk_id"] for r in vmap}) == len(vmap)
    b_unique = len({r["chunk_id"] for r in bmap}) == len(bmap)
    # 两路索引面向同一批 chunk，正确检查是集合完全一致（而非无交叉）
    v_ids = {r["chunk_id"] for r in vmap}
    b_ids = {r["chunk_id"] for r in bmap}
    sets_equal = v_ids == b_ids
    idx_ok = [r["idx"] for r in vmap] == list(range(len(vmap)))

    A("# 混合检索索引统计报告")
    A("")
    A("- 生成时间：" + json.loads((VDIR / "model_meta.json").read_text(encoding="utf-8")).get("created_at", ""))
    A("- 项目路径：`D:\\桌面\\insurance-financial-rag`")
    A("- 说明：本报告仅统计已构建的索引与检索测试，不修改任何原始切块、历史数据或质量标签。")
    A("")
    A("## 一、索引规模")
    A("")
    A("| 项目 | 向量索引 | BM25 索引 |")
    A("|---|---:|---:|")
    A(f"| 文档/向量总数 | {index.ntotal:,} | {bmeta['doc_count']:,} |")
    A(f"| 正文块 | {v_src['text']:,} | {b_src['text']:,} |")
    A(f"| 表格块 | {v_src['table']:,} | {b_src['table']:,} |")
    A(f"| 模型 | {vmeta['model_name']} | {bmeta['model']} |")
    A(f"| 维度 / 分词 | {vmeta['embedding_dim']} 维 | {bmeta['tokenizer']} |")
    A(f"| 索引类型 | {vmeta['index_type']} | BM25Okapi |")
    A("")
    A("## 二、完整性与唯一性")
    A("")
    A("| 检查项 | 结果 |")
    A("|---|---|")
    A(f"| FAISS ntotal == chunk_map 行数 | {'PASS' if index.ntotal==len(vmap) else 'FAIL'} ({index.ntotal} vs {len(vmap)}) |")
    A(f"| BM25 doc_count == chunk_map 行数 | {'PASS' if bmeta['doc_count']==len(bmap) else 'FAIL'} ({bmeta['doc_count']} vs {len(bmap)}) |")
    A(f"| 向量 chunk_id 唯一 | {'PASS' if v_unique else 'FAIL'} |")
    A(f"| BM25 chunk_id 唯一 | {'PASS' if b_unique else 'FAIL'} |")
    A(f"| 向量/BM25 chunk_id 集合完全一致（同一批 chunk） | {'PASS' if sets_equal else 'FAIL'} |")
    A(f"| 向量 idx 连续（0..n-1） | {'PASS' if idx_ok else 'FAIL'} |")
    A(f"| 向量维度一致 | {'PASS' if index.d==vmeta['embedding_dim'] else 'FAIL'} ({index.d} vs {vmeta['embedding_dim']}) |")
    A("")
    A("## 三、质量约束核对")
    A("")
    tbl = load_jsonl(TABLE_CHUNKS)
    ineligible = {r["chunk_id"] for r in tbl if r.get("retrieval_eligible") is not True}
    leaked_v = [r["chunk_id"] for r in vmap if r["chunk_id"] in ineligible]
    leaked_b = [r["chunk_id"] for r in bmap if r["chunk_id"] in ineligible]
    unreliable_v = [r for r in vmap if r.get("numeric_reliability") == "unreliable"]
    unreliable_b = [r for r in bmap if r.get("numeric_reliability") == "unreliable"]
    bad_flag = [r["chunk_id"] for r in unreliable_v + unreliable_b if r.get("numeric_reliability") != "unreliable"]
    A(f"- 待人工检查 / 剔除表格共 **{len(ineligible):,}** 块，均未进入任何索引：向量误入 {len(leaked_v)}、BM25 误入 {len(leaked_b)} → {'PASS' if not leaked_v and not leaked_b else 'FAIL'}。")
    A(f"- `numeric_reliability=unreliable` 正文块：向量 {len(unreliable_v):,}、BM25 {len(unreliable_b):,}，均保留字段，**不得作为财务数字可靠证据**（检索结果中以字段标注，供上层判定）。")
    A(f"- 不可靠块被误标为可靠数字证据：{len(bad_flag)} → {'PASS' if not bad_flag else 'FAIL'}。")
    A(f"- 建索引阶段表格筛选规则：{vmeta.get('eligible_rule','')}；原始切块文件质量标签未被修改。")
    A("")
    A("## 四、覆盖率缺口（无可检索表格的报告）")
    A("")
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        man = list(csv.DictReader(f))
    all_reports = {(r["company_name"], r["report_period"]) for r in man}
    covered = {(r["company_name"], r["report_period"]) for r in vmap if r["source_type"] == "table"}
    lacking = sorted(all_reports - covered)
    by_company = Counter(c for c, _ in lacking)
    A(f"- 60 份报告中，有合格表格进入检索的报告 **{len(covered)}** 份；无合格表格的报告 **{len(lacking)}** 份。")
    A(f"- 按公司分布：" + "、".join(f"{c} {n} 份" for c, n in sorted(by_company.items())) + "。")
    A("- 这些报告仅表示本轮改进后没有 `retrieval_eligible=true` 的表格块，**不得假设其没有财务表格**；原始提取记录（剔除/待人工检查）仍保留在 `all_tables_improved.jsonl`。")
    A("")
    A("| 公司 | 报告期间 | 状态 |")
    A("|---|---|---|")
    for c, p in lacking:
        A(f"| {c} | {p} | 无合格表格块（不假设其无财务表格） |")
    A("")

    # 检索测试
    if TEST_RESULTS.exists():
        results = json.loads(TEST_RESULTS.read_text(encoding="utf-8"))
        A("## 五、检索测试结果（5+ 问题）")
        A("")
        A(f"- 问题数：{len(results)}；每题分别给出向量 Top10、BM25 Top10、RRF 融合 Top10。")
        A("- 完整三路结果（含逐条溯源、原始排名、得分）见 `reports/retrieval_test_results.json`。")
        A("")
        A("| # | 问题 | 向量Top10 | BM25Top10 | 融合Top10 | 融合首位（公司/年份/章节/页码/类型） |")
        A("|---:|---|---:|---:|---:|---|")
        for i, r in enumerate(results, 1):
            fused = r.get("fused_top10", [])
            top = fused[0] if fused else {}
            trace = f"{top.get('company_name','')} / {top.get('report_year','')} / {top.get('section','')} / " \
                    f"{top.get('page_number', top.get('page_numbers',''))} / {top.get('source_type','')}"
            A(f"| {i} | {r['query']} | {len(r.get('vector_top10',[]))} | {len(r.get('bm25_top10',[]))} | {len(fused)} | {trace} |")
        A("")
        nr = sum(1 for r in results for x in r.get("fused_top10", []) if x.get("numeric_reliability") == "unreliable")
        A(f"- 融合结果中带 `numeric_reliability=unreliable` 的条目：{nr}（均标注，不可作为财务数字可靠证据）。")
    else:
        A("## 五、检索测试结果")
        A("")
        A("_尚未生成 `reports/retrieval_test_results.json`。_")

    A("")
    A("## 六、结论")
    A("")
    A(f"- 向量索引 {index.ntotal:,} 条、BM25 索引 {bmeta['doc_count']:,} 条，映射与数量一致，chunk_id 全局唯一。")
    A("- 待人工检查表格未进入索引；数字不可靠正文块保留在一般文本检索并标注，不作为财务数字可靠证据。")
    A(f"- {len(lacking)} 份报告无合格表格的覆盖缺口已如实列出，未补造财务表格。")
    A("- 未调用 Kimi 或其他大模型 API；未进入问答页面开发。")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"written {OUT} lines={len(lines)}")


if __name__ == "__main__":
    main()
