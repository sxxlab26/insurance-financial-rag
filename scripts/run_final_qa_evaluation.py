#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按老师 PPT 作业 A 口径，对 10 道题生成最终评测记录。

记录内容：问题、三路召回块、引用来源、真实模型回答、证据/数字/页码核验、错误/限制原因。
Key 只从环境变量或本地 .env 读取（优先复用 XINYUN_API_KEY）；未配置时不调用模型、不虚构答案。
不重新下载/提取/切块/建索引，不修改原始数据、历史报告与索引。
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from hybrid_retrieval import HybridRetriever, describe_filters, extract_filters
from qa_engine import answer_question, format_pages, get_api_config, unverified_numbers

QUESTIONS = ROOT / "reports" / "qa_test_questions_10.txt"
OUTPUT = ROOT / "reports" / "qa_final_test_results_10.md"

# 评测口径：只作为“证据是否可支撑”的核对基准，不代替模型标准答案。
EXPECTATIONS = {
    "中国平安2025年的净利润是多少？": {
        "keywords": ["净利润", "淨利潤"], "expected_company": "中国平安", "expected_year": 2025, "cross": False,
    },
    "中国人保资产负债表中的货币资金和保险合同资产是多少？": {
        "keywords": ["货币资金", "貨幣資金", "保险合同资产", "保險合同資產"],
        "expected_company": "中国人保", "cross": False, "expect_table": True,
    },
    "中国太保2025年中期报告的保险服务收入是多少？": {
        "keywords": ["保险服务收入", "保險服務收入"],
        "expected_company": "中国太保", "expected_year": 2025, "cross": False,
    },
    "友邦保险2025年的新业务价值增长情况如何？": {
        "keywords": ["新业务价值", "新業務價值", "内含价值", "內涵價值"],
        "expected_company": "友邦保险", "expected_year": 2025, "cross": False,
    },
    "众安在线的保险服务收入主要来自哪些业务？": {
        "keywords": ["保险服务收入", "保險服務收入"], "expected_company": "众安在线", "cross": False,
    },
    "中国再保险2024年年报的归属于母公司股东的净利润是多少？": {
        "keywords": ["归属于母公司股东的净利润", "歸屬於母公司股東淨利潤", "净利润", "淨利潤"],
        "expected_company": "中国再保险", "expected_year": 2024, "cross": False,
    },
    "保险公司投资资产中债券和股票的配置情况如何？": {
        "keywords": ["债券", "債券", "股票"], "cross": False,
    },
    "现金流量表中经营活动产生的现金流量净额是多少？": {
        "keywords": ["经营活动产生的现金流量净额", "經營活動產生的現金流量淨額", "现金流量净额", "現金流量淨額"],
        "cross": False, "expect_table": True,
    },
    "2025年年度报告中，各保险公司的保险服务收入披露金额有什么差异？": {
        "keywords": ["保险服务收入", "保險服務收入"], "expected_year": 2025, "cross": True, "min_companies": 2,
    },
    "不同保险公司的新业务价值披露口径有哪些差异？": {
        "keywords": ["新业务价值", "新業務價值", "内含价值", "內涵價值"], "cross": True, "min_companies": 2,
    },
}


def norm(text):
    return " ".join(str(text or "").split())


def evaluate(q, ans, raw_by_id):
    fused = ans["retrieval"]["fused_top10"]
    info = ans["retrieval"]["filter_info"]
    exp = EXPECTATIONS.get(q, {"keywords": [], "cross": False})
    filters = extract_filters(q)

    company_ok = (not filters["companies"]) or all(
        d.get("company_name") in filters["companies"] for d in fused
    )
    year_ok = (not filters["years"]) or all(
        str(d.get("report_year")) in {str(y) for y in filters["years"]} for d in fused
    )
    if exp.get("expected_company") and fused:
        company_ok = company_ok and fused[0].get("company_name") == exp["expected_company"]
    if exp.get("expected_year") and fused:
        year_ok = year_ok and str(fused[0].get("report_year")) == str(exp["expected_year"])

    texts = [norm(d.get("content")) for d in fused]
    hits = [i + 1 for i, t in enumerate(texts) if any(k in t for k in exp.get("keywords", []))]
    hit_rate = len(hits) / len(fused) if fused else 0.0
    companies = sorted({d.get("company_name") for d in fused})
    distinct = len(companies)
    diversity_ok = (not exp.get("cross")) or distinct >= exp.get("min_companies", 2)

    page_issues = []
    for c in ans["citations"]:
        raw = raw_by_id.get(c["chunk_id"])
        if not raw or format_pages(raw) != c["pages"] or c["pages"] == "页码缺失（不伪造）":
            page_issues.append(c["chunk_id"])
    page_ok = not page_issues

    reliable = ans["reliable_count"]
    table_evidence = sum(1 for d in fused if d.get("source_type") == "table")
    bad_numbers = ans.get("unverified_numbers") or unverified_numbers(ans["answer"], [
        (raw_by_id.get(c["chunk_id"]) or {}).get("content", "")
        for c in ans["citations"] if c["numeric_reliability"] != "unreliable"
    ])

    answer_text = ans.get("answer") or ""
    answer_clean = answer_text.strip().rstrip("。.")
    is_refusal = bool(re.fullmatch(r"当前知识库无法确认[。.]?", answer_clean))
    partial_refusal = (not is_refusal) and ("当前知识库无法确认" in answer_text)
    markers = [int(m) for m in re.findall(r"\[(\d+)\]", answer_text)]
    valid_markers = all(1 <= m <= len(ans["citations"]) for m in markers)
    markers_ok = is_refusal or (bool(markers) and valid_markers)
    excluded_ids = {x["chunk_id"] for x in ans["excluded"]}
    cited = [ans["citations"][m - 1] for m in markers if 1 <= m <= len(ans["citations"])]
    unreliable_cited = [
        c["chunk_id"] for c in cited
        if c["numeric_reliability"] == "unreliable" or c["chunk_id"] in excluded_ids
    ]
    reliable_cited = [
        c["chunk_id"] for c in cited
        if c["numeric_reliability"] != "unreliable" and c["chunk_id"] not in excluded_ids
    ]
    usage = ans.get("api_usage") or {}
    model_real = bool(ans.get("api_response_id")) and int(usage.get("completion_tokens") or 0) > 0

    core_ok = company_ok and year_ok and page_ok and diversity_ok and reliable > 0 and hit_rate >= 0.4
    if core_ok:
        verdict = "较好（证据可支撑）"
    elif company_ok and year_ok and page_ok and reliable > 0:
        verdict = "一般（证据部分可支撑）"
    else:
        verdict = "较差（证据不足或元数据不匹配）"

    if ans["llm_status"] == "ok":
        if is_refusal:
            correctness = "模型按证据拒答（未给出具体结论）"
        elif partial_refusal:
            correctness = "部分回答（模型已标明部分信息无法确认）"
        elif markers_ok and not bad_numbers and page_ok and model_real and reliable_cited:
            correctness = "有证据支持（引用编号、数字、页码均核验通过）"
        else:
            correctness = "证据或引用核验未完全通过（见原因）"
    elif ans["llm_status"] == "rejected_numbers":
        correctness = "数字核验未通过，模型原文已拒绝展示"
    else:
        correctness = "未生成可用模型答案，无法评定"

    issues = []
    if ans["llm_status"] in ("no_api_key", "llm_disabled"):
        issues.append("未配置 XINYUN_API_KEY / KIMI_API_KEY，未生成模型答案（不虚构回答）")
    elif ans["llm_status"] in ("insufficient_evidence", "no_usable_evidence", "no_reliable_evidence"):
        issues.append("严格过滤后证据不足，按规定不作答")
    elif ans["llm_status"] == "api_error":
        issues.append("模型调用失败：" + ans["answer_source"])
    elif ans["llm_status"] in ("rejected_numbers", "empty_answer"):
        issues.append("模型链未产出可用答案：" + ans["llm_status"])
    if ans["llm_status"] == "ok":
        if is_refusal:
            issues.append("模型按证据不足拒答：未给出具体结论")
        elif partial_refusal:
            issues.append("模型对部分内容拒答：已说明无法确认完整信息")
        if not is_refusal and not markers:
            issues.append("模型回答未标注引用编号 [n]")
        elif markers and not valid_markers:
            issues.append("模型回答引用编号越界：" + "、".join(str(m) for m in markers))
        if unreliable_cited and not reliable_cited and any(ch.isdigit() for ch in answer_text):
            issues.append("数字结论只引用了不可靠/排除块：" + "、".join(unreliable_cited[:3]))
        if not model_real:
            issues.append("响应缺少真实调用元数据（id/completion_tokens）")
    if not company_ok:
        issues.append("公司元数据不匹配")
    if not year_ok:
        issues.append("年份元数据不匹配")
    if hit_rate < 0.4:
        issues.append(f"主题关键词命中率低（{len(hits)}/{len(fused)}）")
    if exp.get("cross") and not diversity_ok:
        issues.append(f"跨公司覆盖不足（仅 {distinct} 家）")
    if exp.get("expect_table") and table_evidence == 0:
        issues.append("Top10 无表格证据，数字只能通过正文定位")
    if ans["unreliable_count"]:
        issues.append(f"含 {ans['unreliable_count']} 条数字不可靠正文块，已排除出数字证据")
    if not page_ok:
        issues.append("引用页码与元数据不一致")
    if bad_numbers:
        issues.append("回答中数字未能在可靠原文核验：" + "、".join(bad_numbers))
    if not issues:
        issues.append("未发现检索、引用或数字可靠性问题")

    return {
        "company_ok": company_ok, "year_ok": year_ok, "page_ok": page_ok,
        "diversity_ok": diversity_ok, "companies": companies, "distinct": distinct,
        "hits": hits, "hit_rate": hit_rate, "verdict": verdict,
        "issues": issues, "table_evidence": table_evidence,
        "filter_desc": "、".join(describe_filters(filters)) or "无（未强行过滤）",
        "info": info, "expected": exp, "bad_numbers": bad_numbers,
        "answer_state": ans["llm_status"], "answer": ans["answer"],
        "correctness": correctness, "is_refusal": is_refusal, "partial_refusal": partial_refusal,
        "markers": markers, "markers_ok": markers_ok, "model_real": model_real,
        "response_id": ans.get("api_response_id") or "",
        "returned_model": ans.get("returned_model") or "",
        "usage": usage,
        "citations": ans["citations"], "retrieval": ans["retrieval"],
        "excluded": ans["excluded"], "unreliable_count": ans["unreliable_count"],
    }


def rank_ids(items, key):
    field = "vector_rank" if key == "vector_top10" else ("bm25_rank" if key == "bm25_top10" else "rrf_rank")
    return "、".join(f"{d.get(field)}:{d.get('chunk_id')}" for d in items) or "无"


def main():
    questions = [l.strip() for l in QUESTIONS.read_text(encoding="utf-8").splitlines() if l.strip()]
    hr = HybridRetriever()
    raw_by_id = {r["chunk_id"]: r for r in hr.vec_map}
    cfg = get_api_config()
    key_present = bool(cfg)
    use_llm = key_present  # 有 Key 才运行完整问答测试
    rows = []
    for q in questions:
        ans = answer_question(hr, q, use_llm=use_llm)
        rows.append((q, ans, evaluate(q, ans, raw_by_id)))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n = len(rows)
    good = sum(1 for _, _, e in rows if e["verdict"].startswith("较好"))
    mid = sum(1 for _, _, e in rows if e["verdict"].startswith("一般"))
    bad = sum(1 for _, _, e in rows if e["verdict"].startswith("较差"))

    L = [
        "# 10 道测试题最终评测记录（PPT 作业 A 口径）",
        "",
        f"- 生成时间：{now}",
        "- 项目路径：`D:\\桌面\\insurance-financial-rag`",
        "- 题库：`reports/qa_test_questions_10.txt`（保留原 8 题，新增第 9、10 题为跨公司全景题）",
        f"- API Key：{'已复用本机已有 XINYUN_API_KEY' if key_present else '未配置；未调用模型，未虚构答案'}（Key 值不写入本报告）",
        f"- 请求地址：{cfg['endpoint'] if cfg else '—'}；请求模型：{cfg['model'] if cfg else '—'}",
        "- 评测口径：逐题记录三路召回块、引用来源、真实模型回答、证据/数字/页码核验、答案正确性与错误/限制原因。",
        "",
        f"汇总：较好 {good} 题 / 一般 {mid} 题 / 较差 {bad} 题，共 {n} 题。",
        "",
        "## 一、汇总表",
        "",
        "| # | 问题 | 跨公司 | 首位公司/年份 | 页码 | 检索评价 | 答案状态 | 返回模型 | 响应ID | 答案正确性 | 数字核验 | 引用编号 | 错误/限制原因 |",
        "|---:|---|:---:|---|---:|:---:|---|---|---|---|---|---|---|",
    ]
    for i, (q, ans, e) in enumerate(rows, start=1):
        top = e["retrieval"]["fused_top10"][0] if e["retrieval"]["fused_top10"] else None
        top_desc = f"{top.get('company_name')}/{top.get('report_year')}" if top else "无"
        L.append(
            f"| {i} | {q} | {'是' if e['expected'].get('cross') else '否'} | {top_desc} | "
            f"{'通过' if e['page_ok'] else '异常'} | {e['verdict']} | {e['answer_state']} | "
            f"{e['returned_model'] or '—'} | {(e['response_id'] or '—')[:12]} | {e['correctness']} | "
            f"{'通过' if not e['bad_numbers'] else '未通过'} | "
            f"{'通过' if e['markers_ok'] else '缺失/越界'} | {'；'.join(e['issues'])} |"
        )

    L += [
        "",
        "## 二、逐题明细",
        "",
    ]
    for i, (q, ans, e) in enumerate(rows, start=1):
        L += [
            f"### {i}. {q}",
            "",
            f"- 元数据过滤：{e['info']['message']}",
            f"- 检索可支撑性：**{e['verdict']}**（公司匹配 {'是' if e['company_ok'] else '否'}；年份匹配 {'是' if e['year_ok'] else '否'}；跨公司覆盖 {'是' if e['diversity_ok'] else '否'}；页码 {'是' if e['page_ok'] else '否'}）",
            f"- 答案状态：{e['answer_state']}；答案：{ans['answer']}",
            f"- 答案正确性：{e['correctness']}",
            f"- 模型调用证据：返回模型 {e['returned_model'] or '—'}；响应ID {e['response_id'] or '—'}；"
            f"prompt_tokens={e['usage'].get('prompt_tokens')}, completion_tokens={e['usage'].get('completion_tokens')}",
            f"- 证据核验：引用编号 {e['markers'] or '无'}（{'有效' if e['markers_ok'] else '缺失/越界'}）；"
            f"数字核验 {'通过' if not e['bad_numbers'] else '未通过：' + '、'.join(e['bad_numbers'])}；"
            f"页码 {'通过' if e['page_ok'] else '异常'}；真实调用 {'是' if e['model_real'] else '否'}",
            f"- 错误/限制原因：{'；'.join(e['issues'])}",
            "",
            "**召回块（chunk_id，按各路排名）**",
            "",
            f"- 向量 Top10：{rank_ids(e['retrieval']['vector_top10'], 'vector_top10')}",
            f"- BM25 Top10：{rank_ids(e['retrieval']['bm25_top10'], 'bm25_top10')}",
            f"- RRF 融合 Top10：{rank_ids(e['retrieval']['fused_top10'], 'fused_top10')}",
            "",
            "**引用来源（RRF Top10，即送入证据层的引用）**",
            "",
            "| RRF | 公司 | 年份 | 类型 | 章节 | 页码 | 数字可靠性 | chunk_id |",
            "|---:|---|---:|---|---|---|---|---|",
        ]
        for c in e["citations"]:
            L.append(
                f"| {c['rrf_rank']} | {c['company']} | {c['year']} | {c['report_type']} | "
                f"{c['section']} | {c['pages']} | {c['numeric_reliability'] or '—'} | {c['chunk_id']} |"
            )
        L += [
            "",
            f"- 排除项：{len(e['excluded'])}；数字不可靠正文块：{ans['unreliable_count']}；表格证据：{e['table_evidence']}。",
            "",
        ]

    L += [
        "## 三、限制声明",
        "",
        f"- API Key 来源：{'复用本机已有 XINYUN_API_KEY（未创建新 Key，值不写入报告）' if key_present else '未配置，未调用模型'}。",
        "- 真实调用以响应 id、返回模型字段和 completion_tokens>0 为依据；不使用模拟回答。",
        "- 检索可支撑性只说明召回证据能否支撑回答，不等同于生成答案的事实正确性。",
        "- 跨公司综合题不做数值加总或跨币种换算；友邦保险以美元列报，直接比较金额需额外口径统一。",
        "- 本轮未重新下载、提取、切块或建索引，未修改原始数据、历史报告与索引文件。",
        "",
    ]
    OUTPUT.write_text("\n".join(L), encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT), "questions": n, "cross_company": sum(1 for _, _, e in rows if e["expected"].get("cross")),
        "api_key_present": key_present, "llm_used": use_llm,
        "verdicts": {"good": good, "medium": mid, "poor": bad},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
