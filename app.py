#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Streamlit 问答页面：保险公司财报智能问答系统。

启动：
    python -m streamlit run app.py --server.port 8501

演示链接（自动填入并提问）：
    http://localhost:8501/?q=中国太保2025年中期保险服务收入是多少？&auto=1
"""

import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))

import streamlit as st

from qa_engine import answer_question, format_pages, get_api_label

st.set_page_config(page_title="保险公司财报智能问答系统", layout="wide")
st.title("保险公司财报智能问答系统")
st.caption("用财报原文回答问题；找不到可靠依据时，我会直接说明，不会猜一个数字。")


@st.cache_resource(show_spinner="正在准备财报资料…")
def load_retriever():
    from hybrid_retrieval import HybridRetriever
    return HybridRetriever()


retriever = load_retriever()
api_label = get_api_label()
st.caption(
    f"已收录 {len(retriever.vec_map):,} 处财报资料 · "
    f"回答服务：{'已就绪' if api_label != '未配置' else '未配置（仅展示资料）'}"
)

# 支持用 ?q=...&auto=1 直接演示一次完整问答（也便于生成页面截图）。
params = st.query_params
preset_q = params.get("q", "")
auto_token = params.get("auto", "")
if preset_q and auto_token and st.session_state.get("_auto_token") != (preset_q, auto_token):
    st.session_state["_auto_token"] = (preset_q, auto_token)
    st.session_state["question_input"] = preset_q
    st.session_state["pending_auto"] = True

st.subheader("问一个问题")
if "question_input" not in st.session_state:
    st.session_state["question_input"] = ""
question = st.text_input(
    "比如：中国太保2025年中期保险服务收入是多少？",
    key="question_input",
    placeholder="可以写上公司、年份或报告类型",
)
ask = st.button("提问", type="primary")


_NUMBER_RE = re.compile(r"(?<![A-Za-z\d])(\d[\d,]*(?:\.\d+)?)(?![A-Za-z])")
_UNIT_RE = re.compile(r"(百万元|千元|万元|亿元|美元|港元|人民币|元|%|％)")


def _scope_text(info, n):
    """把内部过滤条件说成人话。"""
    filters = info.get("filters") or {}
    if info.get("applied"):
        parts = []
        if filters.get("companies"):
            parts.append("｜".join(filters["companies"]))
        if filters.get("years"):
            parts.append("｜".join(f"{y}年" for y in filters["years"]))
        if filters.get("report_types"):
            parts.append("｜".join(filters["report_types"]))
        return "本次查询范围：" + "｜".join(parts) + f" · 找到{n}处相关资料"
    return f"本次没有限定公司或年份 · 找到{n}处相关资料"


def _friendly_answer(text):
    """只改说法，不改数字。"""
    s = str(text or "")
    s = s.replace("原表列示为", "财报中披露为").replace("列示为", "披露为")
    s = s.replace("chunk_id", "资料编号").replace("chunk", "资料块")
    return re.sub(r"\[(\d+)\]", r"（见来源\1）", s)


def _answer_numbers(answer):
    raw = re.sub(r"\[\d+\]", "", answer or "")
    nums = []
    for n in _NUMBER_RE.findall(raw):
        core = n.replace(",", "")
        if core.isdigit() and len(core) == 4 and 1900 <= int(core) <= 2099:
            continue
        if len(core) <= 2:
            continue
        nums.append(n)
    return nums


def _unit_note(answer, status):
    """数字在、单位没写出来时，用自然的话提醒，不自行补单位。"""
    if status != "ok" or not answer:
        return ""
    raw = re.sub(r"\[\d+\]", "", answer)
    if not re.search(r"\d", raw) or _UNIT_RE.search(raw):
        return ""
    nums = _answer_numbers(answer)
    if not nums:
        return ""
    return (
        "财报中披露的数值为 " + "、".join(nums[:3]) +
        "，但当前找到的资料没有显示计量单位，因此暂时无法准确换算。你可以查看下方原文。"
    )


def _report_name(c):
    rt = str(c.get("report_type") or "")
    if "中期" in rt or "半年" in rt:
        return f"{c.get('year')}年中期报告"
    if "年度" in rt:
        return f"{c.get('year')}年年度报告"
    return f"{c.get('year')}年{rt}"


def _cited_sources(result):
    citations = result.get("citations") or []
    markers = [int(m) for m in re.findall(r"\[(\d+)\]", result.get("answer") or "")]
    picked = []
    for m in markers:
        if 1 <= m <= len(citations) and citations[m - 1] not in picked:
            picked.append(citations[m - 1])
    return picked or citations[:3]


def _context_note(sources):
    if not sources:
        return ""
    s = sources[0]
    parts = [f"{s.get('company')} {_report_name(s)}"]
    if s.get("report_period"):
        parts.append(f"报告期间：{s['report_period']}")
    if s.get("section"):
        parts.append(f"出自：{s['section']}")
    return "口径说明：" + "；".join(parts) + "。"


def render_results(result):
    info = result["retrieval"].get("filter_info", {})
    fused = result["retrieval"].get("fused_top10", [])
    status = result.get("llm_status")
    raw_answer = result.get("answer") or ""
    sources = _cited_sources(result)

    st.info(_scope_text(info, len(fused)))

    st.subheader("回答")
    if "当前知识库无法确认" in raw_answer or status in (
        "insufficient_evidence", "no_usable_evidence", "no_reliable_evidence", "rejected_numbers"
    ):
        st.write("目前找到的财报资料还不足以确认这个数字，我不想给你一个可能不准确的答案。")
        st.caption("你可以展开下方原文，看看已经找到了哪些资料。")
    elif status == "api_error":
        st.write("这次查询没有成功生成答案，暂时没有可靠结论，请稍后再试。")
    elif status in ("no_api_key", "llm_disabled"):
        st.write("当前无法生成模型回答，下面列出的是已经找到的财报资料，供你参考。")
    else:
        st.markdown(_friendly_answer(raw_answer))
        st.caption("以上回答根据找到的财报原文生成，数字已逐项核对。")

    note = _unit_note(raw_answer, status)
    context = _context_note(sources)
    if note or context:
        st.subheader("口径与期间")
        if context:
            st.write(context)
        if note:
            st.write(note)

    st.subheader("数据来源")
    if not result.get("citations"):
        st.write("没有找到可以引用的财报资料。")
    else:
        for i, c in enumerate(sources, start=1):
            st.markdown(f"**{i}. {c.get('company')} · {_report_name(c)}**")
            st.caption(
                f"报告期间：{c.get('report_period') or '未注明'} · "
                f"原文页码：{c.get('pages')} · 出自：{c.get('section')}"
            )
            if c.get("source_url"):
                st.markdown(f"[打开原始 PDF]({c['source_url']})")

    with st.expander("查看原文依据"):
        for i, c in enumerate(sources, start=1):
            st.markdown(f"**来源{i}｜{c.get('company')} · {_report_name(c)} · 第{c.get('pages')}页**")
            st.text((c.get("content") or "（无正文）")[:2000])
            st.divider()

    with st.expander("查看检索详情"):
        f = info.get("filters") or {}
        scope_bits = []
        if f.get("companies"):
            scope_bits.append("、".join(f["companies"]))
        if f.get("years"):
            scope_bits.append("、".join(f"{y}年" for y in f["years"]))
        if f.get("report_types"):
            scope_bits.append("、".join(f["report_types"]))
        st.caption(
            "筛选条件：" + ("、".join(scope_bits) if scope_bits else "未限定") +
            f"；语义检索 {info.get('vector_hits', 0)} 条、关键词检索 {info.get('bm25_hits', 0)} 条，"
            f"综合排序后展示 {len(fused)} 条。"
        )
        if status == "ok":
            st.caption(f"回答由 {result.get('returned_model') or '模型'} 生成；响应编号：{result.get('api_response_id') or '—'}")

        def table_for(key):
            rows = []
            for d in result["retrieval"].get(key, []):
                rank = d.get("vector_rank") if key == "vector_top10" else (
                    d.get("bm25_rank") if key == "bm25_top10" else d.get("rrf_rank")
                )
                score = d.get("vector_score") if key == "vector_top10" else (
                    d.get("bm25_score") if key == "bm25_top10" else d.get("rrf_score")
                )
                rows.append({
                    "排名": rank,
                    "公司": d.get("company_name"),
                    "年份": d.get("report_year"),
                    "报告类型": d.get("report_type"),
                    "章节": d.get("section"),
                    "页码": format_pages(d),
                    "数字可靠性": d.get("numeric_reliability") or "—",
                    "相关度": score,
                    "内容摘要": (d.get("content") or "").replace("\n", " ")[:100],
                })
            return rows

        v_tab, b_tab, r_tab = st.tabs(["语义检索（向量）", "关键词检索（BM25）", "综合排序（RRF）"])
        v_tab.dataframe(table_for("vector_top10"), width="stretch")
        b_tab.dataframe(table_for("bm25_top10"), width="stretch")
        r_tab.dataframe(table_for("fused_top10"), width="stretch")


if ask or st.session_state.pop("pending_auto", False):
    q = (question or "").strip()
    if not q:
        st.warning("请先写下你想问的问题。")
    else:
        with st.spinner("正在查找财报原文并生成回答…"):
            result = answer_question(retriever, q)
        render_results(result)
else:
    st.write("输入问题并点击“提问”，我会先给出回答，再列出依据和原文。")
