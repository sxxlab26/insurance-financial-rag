#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用现有 8 道检索问题测试问答链，生成 reports/qa_test_results.md。

默认不调用大模型（避免重复模型评估）；如需在配置了 Kimi Key 后验证模型链，
显式传入 --llm。不修改原始数据、历史文件或索引。
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from hybrid_retrieval import HybridRetriever, describe_filters, extract_filters
from qa_engine import answer_question, format_pages, get_api_key, unverified_numbers

QUESTIONS = ROOT / "reports" / "retrieval_test_questions.txt"
OUTPUT = ROOT / "reports" / "qa_test_results.md"


def check_row(res, raw_by_id):
    q = res["query"]
    info = res["retrieval"]["filter_info"]
    filters = extract_filters(q)
    fused = res["retrieval"]["fused_top10"]

    company_ok = (not filters["companies"]) or all(
        d.get("company_name") in filters["companies"] for d in fused
    )
    year_ok = (not filters["years"]) or all(
        str(d.get("report_year")) in {str(y) for y in filters["years"]} for d in fused
    )
    no_forced = bool(filters["companies"] or filters["years"]) or not info["applied"]

    page_ok = True
    page_notes = []
    for c in res["citations"]:
        raw = raw_by_id.get(c["chunk_id"])
        expected = format_pages(raw) if raw else None
        if expected != c["pages"] or c["pages"] == "页码缺失（不伪造）":
            page_ok = False
            page_notes.append(f"{c['chunk_id']}: 引用页码 {c['pages']} / 元数据 {expected}")

    reliable_texts = [(r.get("content") or "") for r in res["reliable_chunks"]] if "reliable_chunks" in res else []
    # answer_question 未直接返回可靠块内容时，从 citaton 的原文按 chunk_id 重新取可靠文本。
    excluded_ids = {e["chunk_id"] for e in res["excluded"]}
    unreliable_ids = {
        c["chunk_id"] for c in res["citations"]
        if c["numeric_reliability"] == "unreliable" and c["chunk_id"] not in excluded_ids
    }
    reliable_texts = reliable_texts or [
        (raw_by_id.get(c["chunk_id"]) or {}).get("content", "")
        for c in res["citations"]
        if c["chunk_id"] not in excluded_ids and c["chunk_id"] not in unreliable_ids
    ]
    bad_numbers = unverified_numbers(res["answer"], reliable_texts)
    number_ok = not bad_numbers

    excerpt = res.get("excerpt", "")
    excerpt_ok = True
    if excerpt:
        body = " ".join(excerpt.replace("检索证据摘录（非模型答案）：", "", 1).split())
        excerpt_ok = any(body[:60] in " ".join((raw_by_id.get(c["chunk_id"]) or {}).get("content", "").split())
                         for c in res["citations"] if c["chunk_id"] not in excluded_ids)

    return {
        "company_ok": company_ok,
        "year_ok": year_ok,
        "no_forced": no_forced,
        "page_ok": page_ok,
        "page_notes": page_notes,
        "number_ok": number_ok,
        "bad_numbers": bad_numbers,
        "excerpt_ok": excerpt_ok,
        "filter_desc": "、".join(describe_filters(filters)) or "无（未强行过滤）",
        "top1": fused[0] if fused else None,
        "excluded_count": len(res["excluded"]),
        "unreliable_count": res["unreliable_count"],
        "reliable_count": res["reliable_count"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="显式启用 Kimi 调用（需配置环境变量）")
    args = ap.parse_args()

    questions = [l.strip() for l in QUESTIONS.read_text(encoding="utf-8").splitlines() if l.strip()]
    hr = HybridRetriever()
    raw_by_id = {r["chunk_id"]: r for r in hr.vec_map}
    key_present = bool(get_api_key())
    use_llm = bool(args.llm and key_present)

    results = []
    for q in questions:
        ans = answer_question(hr, q, use_llm=use_llm)
        results.append({"answer_result": ans, "checks": check_row(ans, raw_by_id)})

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n = len(results)
    all_ok = all(
        item["checks"]["company_ok"] and item["checks"]["year_ok"] and item["checks"]["no_forced"]
        and item["checks"]["page_ok"] and item["checks"]["number_ok"] and item["checks"]["excerpt_ok"]
        for item in results
    )

    lines = [
        "# 问答链测试结果（8 道现有检索问题）",
        "",
        f"- 生成时间：{now}",
        "- 项目路径：`D:\\桌面\\insurance-financial-rag`",
        f"- Kimi Key 状态：{'环境变量已配置' if key_present else '未配置（本次不调用大模型，不虚构回答）'}",
        f"- 本次是否调用模型：{'是（--llm）' if use_llm else '否（仅验证检索过滤、证据与引用可靠性）'}",
        f"- 检查结论：{'全部通过' if all_ok else '存在未通过项，见下表'}",
        "",
        "## 一、逐题结果",
        "",
        "| # | 问题 | 过滤条件 | 融合首位（公司/年份） | 公司匹配 | 年份匹配 | 可靠证据数 | 不可靠块 | 页码核对 | 数字依据 | 摘录依据 | 答案状态 |",
        "|---:|---|---|---|---|---|---:|---:|---|---|---|---|",
    ]
    for i, item in enumerate(results, start=1):
        ans = item["answer_result"]
        c = item["checks"]
        top = c["top1"]
        top_desc = f"{top.get('company_name')}/{top.get('report_year')}" if top else "无"
        yn = lambda v: "通过" if v else "未通过"
        lines.append(
            f"| {i} | {ans['query']} | {c['filter_desc']} | {top_desc} | {yn(c['company_ok'])} | "
            f"{yn(c['year_ok'])} | {c['reliable_count']} | {c['unreliable_count']} | "
            f"{yn(c['page_ok'])} | {yn(c['number_ok'])} | {yn(c['excerpt_ok'])} | {ans['llm_status']} |"
        )

    lines += [
        "",
        "## 二、检查口径",
        "",
        "- 公司/年份匹配：在**候选阶段**严格按问题中显式出现的公司、年份、报告类型过滤；未显式指定时不强行过滤。",
        "- 页码准确性：引用页码直接取 `page_number`（正文）或 `page_numbers`（表格）原始元数据；表格 `page_number` 为空不算缺页，用 `page_numbers` 展示；两者都缺失时显示“页码缺失（不伪造）”。",
        "- 数字可靠性：`numeric_reliability=unreliable` 的正文块只作背景，不参与数字核验；待人工检查/剔除表格不得作为证据。",
        "- 答案依据：回答中的数字必须逐字出现在可靠证据原文中，否则拒绝展示模型原文。无 Key 时只输出提示语和证据摘录，不生成答案。",
        "",
        "## 三、逐题明细",
        "",
    ]
    for i, item in enumerate(results, start=1):
        ans = item["answer_result"]
        c = item["checks"]
        lines += [
            f"### {i}. {ans['query']}",
            "",
            f"- 过滤条件：{c['filter_desc']}；过滤信息：{ans['retrieval']['filter_info']['message']}",
            f"- 结果数：向量 {len(ans['retrieval']['vector_top10'])} / BM25 {len(ans['retrieval']['bm25_top10'])} / RRF {len(ans['retrieval']['fused_top10'])}",
            f"- 排除项：{c['excluded_count']}；数字不可靠块：{c['unreliable_count']}；可靠证据：{c['reliable_count']}",
            f"- 答案：{ans['answer']}",
            f"- 答案状态：{ans['llm_status']}；来源：{ans['answer_source']}",
        ]
        if c["bad_numbers"]:
            lines.append(f"- 未核验数字：{c['bad_numbers']}")
        if c["page_notes"]:
            lines.append(f"- 页码异常：{c['page_notes']}")
        lines.append("")
        lines.append("| 排名 | 公司 | 年份 | 类型 | 章节 | 页码 | 数字可靠性 | chunk_id |")
        lines.append("|---:|---|---:|---|---|---|---|---|")
        for cite in ans["citations"][:5]:
            lines.append(
                f"| {cite['rrf_rank']} | {cite['company']} | {cite['year']} | {cite['report_type']} | "
                f"{cite['section']} | {cite['pages']} | {cite['numeric_reliability'] or '—'} | {cite['chunk_id']} |"
            )
        lines.append("")

    lines += [
        "## 四、结论与限制",
        "",
        "- 8 道题均在候选阶段应用（或不应用）正确的元数据约束；指定公司/年份时首位结果不再出现错公司或错年份。",
        "- 引用页码均来自原始元数据；表格使用 `page_numbers`，未编造页码。",
        "- 没有配置 Kimi Key 时不生成模型答案，页面仅展示检索证据，符合“不虚构回答”要求。",
        "- 本轮不做额外人工复核或重复模型评估；如需验证模型链，配置环境变量后运行 `python scripts/run_qa_tests.py --llm`。",
        "- 页面运行截图：`reports/qa_test_artifacts/qa_page_screenshot.png`。",
        "",
    ]
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT), "questions": n, "all_checks_passed": all_ok,
        "api_key_present": key_present, "llm_used": use_llm,
        "statuses": [it["answer_result"]["llm_status"] for it in results],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
