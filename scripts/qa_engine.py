#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_engine.py — 证据约束的问答层（供 Streamlit 页面与批量测试共用）。

设计原则：
1. 只用检索返回的证据；公司/年份/报告类型的严格过滤在 HybridRetriever 中完成。
2. API Key 只从环境变量或本地 .env 读取，绝不写入代码、日志、页面或报告。
3. numeric_reliability=unreliable 的正文块、待人工检查/剔除的表格不得作为财务数字证据。
4. 模型回答中的数字必须能在“可靠证据原文”中逐字核验，否则不展示该回答。
5. 证据不足或没有可用 Key 时不生成模型答案，不虚构回答。
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"

# 优先复用本机已有的新云 Key；旧 Kimi 环境变量仍兼容。
API_KEY_ENV_KEYS = ("XINYUN_API_KEY", "KIMI_API_KEY", "MOONSHOT_API_KEY")
XINYUN_BASE_URL = "https://xinyuntoken.com/v1"
XINYUN_MODEL = "kimi-k3"
LEGACY_KIMI_ENDPOINT = "https://api.moonshot.cn/v1/chat/completions"
LEGACY_KIMI_MODEL = "moonshot-v1-8k"
API_TIMEOUT = 60
MAX_EVIDENCE_CHARS = 1200
MAX_PROMPT_CHUNKS = 8

_NUMBER_RE = re.compile(r"(?<![A-Za-z\d])(\d[\d,]*(?:\.\d+)?%?)(?![A-Za-z])")
_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def load_dotenv():
    """读取项目 .env；不覆盖进程已有的环境变量，不打印任何值。"""
    if not ENV_FILE.exists():
        return
    try:
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    except Exception:
        return
    for line in lines:
        m = _ENV_LINE_RE.match(line)
        if not m:
            continue
        name, value = m.group(1), m.group(2).strip().strip('"\'')
        if value and name not in os.environ:
            os.environ[name] = value


load_dotenv()


def get_api_config():
    """返回当前可用的 API 配置（含 Key，但只用于内部请求）；未配置返回 None。"""
    load_dotenv()
    for name in API_KEY_ENV_KEYS:
        value = (os.environ.get(name) or "").strip()
        if not value:
            continue
        if name == "XINYUN_API_KEY":
            base = (os.environ.get("XINYUN_BASE_URL") or XINYUN_BASE_URL).rstrip("/")
            return {
                "key": value,
                "key_env": name,
                "provider": "Xinyun",
                "endpoint": base + "/chat/completions",
                "model": os.environ.get("XINYUN_MODEL") or XINYUN_MODEL,
            }
        return {
            "key": value,
            "key_env": name,
            "provider": "Kimi",
            "endpoint": os.environ.get("KIMI_API_URL") or LEGACY_KIMI_ENDPOINT,
            "model": os.environ.get("KIMI_MODEL") or LEGACY_KIMI_MODEL,
        }
    return None


def get_api_key():
    """兼容旧调用：只返回 Key 字符串或 None。"""
    cfg = get_api_config()
    return cfg["key"] if cfg else None


def get_api_label():
    """供页面显示的非敏感标签，不含 Key。"""
    cfg = get_api_config()
    return f"{cfg['provider']} / {cfg['model']}" if cfg else "未配置"


def redact(text, api_key=None):
    """任何可能外显的错误文本都要先脱敏。"""
    out = str(text or "")
    for key in (api_key, get_api_key()):
        if key:
            out = out.replace(key, "[REDACTED]")
    return out[:400]


def _format_page_list(nums):
    nums = [n for n in (nums or []) if isinstance(n, int) and n > 0]
    if not nums:
        return None
    if len(nums) == 1:
        return str(nums[0])
    return f"{nums[0]}–{nums[-1]}"


def format_pages(rec):
    """页码只取自原始元数据；缺失就明说，绝不伪造。表格用 page_numbers。"""
    if rec.get("source_type") == "table":
        pages = _format_page_list(rec.get("page_numbers"))
    else:
        pages = _format_page_list([rec.get("page_number")]) or _format_page_list(rec.get("page_numbers"))
    return pages or "页码缺失（不伪造）"


def build_citation(rec, no):
    return {
        "no": no,
        "chunk_id": rec.get("chunk_id"),
        "company": rec.get("company_name") or "未知公司",
        "year": rec.get("report_year"),
        "report_period": rec.get("report_period") or "",
        "report_type": rec.get("report_type") or "未知类型",
        "section": rec.get("section") or "未知章节",
        "pages": format_pages(rec),
        "source_type": rec.get("source_type"),
        "source_url": rec.get("source_url") or "",
        "pdf_file_name": rec.get("pdf_file_name") or "",
        "quality_status": rec.get("quality_status") or "",
        "numeric_reliability": rec.get("numeric_reliability") or "",
        "vector_rank": rec.get("vector_rank"),
        "bm25_rank": rec.get("bm25_rank"),
        "rrf_rank": rec.get("rrf_rank"),
        "content": rec.get("content") or "",
    }


def classify_evidence(fused):
    """返回 (可用证据, 排除项, 可用于数字的证据, 不可靠正文块)。"""
    usable, excluded, reliable, unreliable = [], [], [], []
    for rec in fused:
        reason = None
        if rec.get("source_type") == "table":
            if rec.get("quality_status") not in ("通过", "pass", "PASS"):
                reason = "表格未标记为通过，不能作为证据"
            elif rec.get("retrieval_eligible") is not True:
                reason = "表格未标记为可检索，不能作为证据"
            elif not _format_page_list(rec.get("page_numbers")):
                reason = "表格页码缺失，不能生成可核验引用"
        elif rec.get("quality_status") in ("待人工检查", "剔除"):
            reason = "正文质量状态不允许作为证据"
        if reason:
            excluded.append({"chunk_id": rec.get("chunk_id"), "reason": reason})
            continue
        usable.append(rec)
        if rec.get("numeric_reliability") == "unreliable":
            unreliable.append(rec)
        else:
            reliable.append(rec)
    return usable, excluded, reliable, unreliable


def _normalize_number(text):
    return (str(text).replace(",", "").replace("，", "")
            .replace("％", "%").replace(" ", "").replace("\u3000", ""))


def unverified_numbers(answer, reliable_texts):
    """检查回答中的数字是否逐字出现在可靠证据原文里。"""
    cleaned = re.sub(r"\[\d+\]", "", answer or "")
    haystacks = [_normalize_number(t) for t in reliable_texts]
    bad = []
    for token in _NUMBER_RE.findall(cleaned):
        norm = _normalize_number(token)
        if not norm:
            continue
        if norm.isdigit() and len(norm) <= 2 and not token.endswith("%"):
            continue  # 列表序号等非财务数字
        if norm.isdigit() and len(norm) == 4 and 1900 <= int(norm) <= 2099:
            continue  # 年份不是财务数字
        if not any(norm in h for h in haystacks):
            bad.append(token)
    return bad


def _build_prompt(question, usable):
    lines = [
        "你是保险财报问答助手。只能使用下面给出的【证据】回答问题。",
        "规则：",
        "1. 财务数字必须逐字出现在证据原文中，不得计算、换算、推断或补全。",
        "2. 证据不足或没有可靠数字支撑时，只回答：当前知识库无法确认。",
        "3. 标注为[不可用于财务数字]的证据不得用于确认任何数字。",
        "4. 每个结论句末用 [编号] 标明依据；不要给出证据以外的公司、年份或页码。",
        "5. 回答简洁，不要复述规则。",
        "",
        "【问题】",
        str(question),
        "",
        "【证据】",
    ]
    for i, rec in enumerate(usable[:MAX_PROMPT_CHUNKS], start=1):
        tag = " [不可用于财务数字]" if rec.get("numeric_reliability") == "unreliable" else ""
        lines.append(
            f"[{i}]{tag} 公司={rec.get('company_name')}；报告年份={rec.get('report_year')}；"
            f"报告类型={rec.get('report_type')}；章节={rec.get('section')}；页码={format_pages(rec)}"
        )
        content = (rec.get("content") or "").replace("\n", " ")
        lines.append("原文：" + content[:MAX_EVIDENCE_CHARS])
        lines.append("")
    return "\n".join(lines)


def _call_model(question, usable, config):
    """实际调用 OpenAI-compatible Chat Completions；返回内容与真实调用元数据。"""
    payload = {
        "model": config["model"],
        "temperature": 0,
        "max_tokens": 1600,
        "messages": [
            {"role": "system", "content": "严格依据证据回答，不编造数字，不越界推断。"},
            {"role": "user", "content": _build_prompt(question, usable)},
        ],
    }
    last_exc = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                config["endpoint"],
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + config["key"],
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=API_TIMEOUT) as resp:
                body = json.loads(resp.read().decode("utf-8"))

            choices = body.get("choices") or []
            if not choices:
                raise ValueError("响应缺少 choices，无法确认真实模型回答")
            content = (choices[0].get("message") or {}).get("content", "").strip()
            usage = body.get("usage") or {}
            response_id = body.get("id")
            completion_tokens = int(usage.get("completion_tokens") or 0)
            if not content:
                raise ValueError("响应内容为空")
            if not response_id or completion_tokens <= 0:
                raise ValueError("响应缺少 id/completion_tokens，无法确认真实模型调用")
            return {
                "content": content,
                "model": body.get("model") or config["model"],
                "id": response_id,
                "usage": usage,
            }
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403, 404):
                raise
            last_exc = exc
        except Exception as exc:
            last_exc = exc
        if attempt < 2:
            time.sleep(2 * (attempt + 1))
    raise last_exc


def answer_question(retriever, question, top_n=10, use_llm=True):
    """一次完整问答：检索 -> 过滤证据 -> 生成/校验答案 -> 返回可展示结构。"""
    retrieval = retriever.retrieve(question, top_n=top_n)
    fused = retrieval.get("fused_top10", [])
    citations = [build_citation(rec, i + 1) for i, rec in enumerate(fused)]
    usable, excluded, reliable, unreliable = classify_evidence(fused)
    reliable_texts = [(r.get("content") or "") for r in reliable]
    config = get_api_config()

    result = {
        "query": question,
        "retrieval": retrieval,
        "citations": citations,
        "usable_count": len(usable),
        "excluded": excluded,
        "unreliable_count": len(unreliable),
        "reliable_count": len(reliable),
        "llm_status": "not_called",
        "answer": "",
        "answer_source": "",
        "unverified_numbers": [],
        "api_key_present": bool(config),
        "api_key_env": config["key_env"] if config else "",
        "api_provider": config["provider"] if config else "",
        "api_endpoint": config["endpoint"] if config else "",
        "api_model": config["model"] if config else "",
        "api_response_id": "",
        "api_usage": {},
        "returned_model": "",
        "excerpt": "",
    }

    if reliable and usable:
        result["excerpt"] = "检索证据摘录（非模型答案）：" + " ".join(reliable[0]["content"].split())[:260]

    if retrieval.get("filter_info", {}).get("insufficient") or not fused:
        result["answer"] = "当前知识库无法确认：按问题中的公司/年份/报告类型严格过滤后没有可用证据。"
        result["llm_status"] = "insufficient_evidence"
        result["answer_source"] = "无证据，未调用模型"
        return result

    if not usable:
        result["answer"] = "当前知识库无法确认：检索结果中没有可作为证据的块。"
        result["llm_status"] = "no_usable_evidence"
        result["answer_source"] = "无可用证据，未调用模型"
        return result

    if not reliable:
        result["answer"] = "当前知识库无法确认：可用证据均为数字不可靠块，不能用于确认财务数字。"
        result["llm_status"] = "no_reliable_evidence"
        result["answer_source"] = "仅不可靠证据，未调用模型"
        return result

    if not config:
        result["answer"] = "未配置 API Key（XINYUN_API_KEY / KIMI_API_KEY / MOONSHOT_API_KEY），本次未生成模型答案；仅展示检索证据与来源，不作为结论。"
        result["llm_status"] = "no_api_key"
        result["answer_source"] = "未调用模型"
        return result
    if not use_llm:
        result["answer"] = "本次按调用方要求未启用模型；仅展示检索证据与来源。"
        result["llm_status"] = "llm_disabled"
        result["answer_source"] = "未调用模型"
        return result

    try:
        response = _call_model(question, usable, config)
    except Exception as exc:  # 错误文本必须脱敏
        result["answer"] = "当前知识库无法确认：模型调用失败，未生成答案。"
        result["llm_status"] = "api_error"
        result["answer_source"] = redact(f"模型调用失败：{type(exc).__name__}: {exc}", config["key"])
        return result

    answer = response["content"]
    result["api_response_id"] = response["id"]
    result["api_usage"] = response["usage"]
    result["returned_model"] = response["model"]

    if not answer:
        result["answer"] = "当前知识库无法确认：模型未返回答案。"
        result["llm_status"] = "empty_answer"
        return result

    bad = unverified_numbers(answer, reliable_texts)
    result["unverified_numbers"] = bad
    if bad:
        result["answer"] = "当前知识库无法确认：模型回答中的数字未能在可靠引用原文中核验。"
        result["llm_status"] = "rejected_numbers"
        result["answer_source"] = "数字校验未通过，未展示模型原文"
        return result

    result["answer"] = answer
    result["llm_status"] = "ok"
    result["answer_source"] = (
        f"{result['api_provider']} {result['returned_model']}（仅基于检索证据，数字已核验）"
    )
    return result
