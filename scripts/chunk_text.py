# -*- coding: utf-8 -*-
"""正文切块：从 all_text.jsonl 生成可检索文本块。

参数参考课程示例：目标 800 字、重叠 120 字，尽量在句末切分。
- 只读输入数据，不修改原始正文、表格、v4 或历史文件。
- 空白页 / 疑似乱码页 / 异常短文本页不生成检索块，仅统计过滤数量。
- 数字缺失页保留可读文字，numeric_reliability 标记为 unreliable。
- 不做跨页合并：每个块只来自一个 PDF 页，page_number 与 page_numbers 一致，避免页码追溯丢失。
- --test 只处理原有 4 份样本，输出到 reports/chunking_compat_text.jsonl。
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "data" / "report_manifest.csv"
ALL_TEXT = BASE / "data" / "processed" / "all_text.jsonl"
DEFAULT_OUT = BASE / "data" / "processed" / "text_chunks.jsonl"
TEST_OUT = BASE / "reports" / "chunking_compat_text.jsonl"

TARGET_CHARS = 800
OVERLAP_CHARS = 120
MIN_CONTENT_CHARS = 1

TEST_COMPANIES = {"中国平安", "中国太保", "中国再保险", "友邦保险"}
TEST_PERIOD = "2025年度"

FILTERED_STATUS = {"空白页", "疑似乱码", "异常短文本"}

# 保守的章节识别：只接受明确编号标题或已知章节名单独成行，且行尾无页码。
HEADING_PATTERNS = [
    re.compile(r"^第[一二三四五六七八九十百零〇\d]+[章节篇]\s*\S{2,30}$"),
    re.compile(r"^[一二三四五六七八九十]+、\s*\S{2,26}$"),
    re.compile(r"^（[一二三四五六七八九十]+）\s*\S{2,24}$"),
    re.compile(r"^\(?\d{1,2}[.．、]\s*\S{2,26}$"),
]
KNOWN_SECTIONS = [
    "管理层讨论与分析", "管理層討論與分析", "财务报告", "財務報告",
    "财务报表", "財務報表", "财务报表附注", "財務報表附註",
    "公司治理", "公司治理报告", "董事會報告", "董事会报告",
    "概况", "概覽", "公司简介", "公司基本情况", "审计报告", "獨立核數師報告",
    "财务摘要", "財務摘要", "经营业绩回顾与分析", "經營業績回顧與分析",
]
TRAILING_PAGE_RE = re.compile(r"[\s.．·]{1,8}\d{1,4}$")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？；!?;])\s+|\n+")


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_manifest(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def report_key(r):
    return (r["company_name"], r["report_period"])


def derive_section(line):
    s = line.strip()
    if not s or len(s) > 32 or TRAILING_PAGE_RE.search(s):
        return ""
    if "%" in s or "％" in s or re.search(r"\d+[.,]\d+", s):
        return ""
    if s in KNOWN_SECTIONS:
        return s
    # 标题行中不允许大量数字或金额，避免把百分比/数值行误当章节
    if sum(ch.isdigit() for ch in s) > 2:
        return ""
    for pat in HEADING_PATTERNS:
        if pat.fullmatch(s):
            return s
    return ""


def build_section_map(pages):
    """按报告页序扫描标题，生成 page_number -> section 映射。"""
    current = "未知章节"
    mapping = {}
    for rec in sorted(pages, key=lambda r: r["page_number"]):
        text = rec.get("text", "")
        for line in text.splitlines():
            sec = derive_section(line)
            if sec:
                current = sec
        mapping[rec["page_number"]] = current
    return mapping


def split_segments(text):
    """按句末标点或换行切分；保留标点，避免句中硬切。"""
    segs = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s and s.strip()]
    return segs or ([text] if text else [])


def hard_wrap(sentence, size, overlap):
    """单句过长时的兜底字符级切分。"""
    out = []
    start = 0
    while start < len(sentence):
        end = min(start + size, len(sentence))
        out.append(sentence[start:end])
        if end == len(sentence):
            break
        start = max(start + 1, end - overlap)
    return out


def make_chunks(text, target=TARGET_CHARS, overlap=OVERLAP_CHARS):
    """返回 (chunks, actual_overlaps)，chunks 为字符串列表。"""
    segments = split_segments(text)
    expanded = []
    for seg in segments:
        if len(seg) <= target:
            expanded.append(seg)
        else:
            expanded.extend(hard_wrap(seg, target, overlap))
    if not expanded:
        return [], []

    chunks = []
    overlaps = []
    start = 0
    while start < len(expanded):
        parts = []
        total = 0
        i = start
        while i < len(expanded) and total < target:
            parts.append(expanded[i])
            total += len(expanded[i]) + 1
            i += 1
        chunk = "\n".join(parts).strip()
        if i >= len(expanded) and len(chunk) < 40 and chunks:
            # 末尾极短片段并入上一块，避免生成几乎无内容的检索块
            chunks[-1] = chunks[-1] + "\n" + chunk
            break
        chunks.append(chunk)
        if i >= len(expanded):
            break
        # 以完整句子为单位回溯，确保重叠不超过 120 字且从句子边界开始
        tail = 0
        nxt = i
        while nxt > start + 1:
            seg_len = len(expanded[nxt - 1]) + 1
            if tail + seg_len > overlap:
                break
            nxt -= 1
            tail += seg_len
        overlaps.append(tail)
        start = max(nxt, start + 1)
    return chunks, overlaps


def chunk_id(rec, idx):
    basis = "|".join([
        "text", rec.get("pdf_file_name", ""), str(rec.get("page_number", "")),
        str(idx), rec.get("source_url", ""), rec.get("text", "")[:80],
    ])
    return "TXT-" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--input", default=str(ALL_TEXT))
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    ap.add_argument("--target", type=int, default=TARGET_CHARS)
    ap.add_argument("--overlap", type=int, default=OVERLAP_CHARS)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    out_path = Path(args.output)
    if args.test and args.output == str(DEFAULT_OUT):
        out_path = TEST_OUT
    out_path.parent.mkdir(parents=True, exist_ok=True)

    manifest_rows = load_manifest(Path(args.manifest))
    allowed = set()
    for r in manifest_rows:
        if r["download_status"] != "成功":
            continue
        if args.test and not (r["company_name"] in TEST_COMPANIES and r["report_period"] == TEST_PERIOD):
            continue
        allowed.add(report_key(r))

    pages_by_report = defaultdict(list)
    for rec in load_jsonl(Path(args.input)):
        if report_key(rec) in allowed:
            pages_by_report[report_key(rec)].append(rec)

    meta_by_key = {report_key(r): r for r in manifest_rows}
    stats = Counter()
    overlap_samples = []
    length_samples = []

    with out_path.open("w", encoding="utf-8") as fout:
        for key in sorted(pages_by_report):
            pages = pages_by_report[key]
            section_map = build_section_map(pages)
            for page in sorted(pages, key=lambda r: r["page_number"]):
                status = page.get("page_status", "未知")
                stats[f"page_{status}"] += 1
                if status in FILTERED_STATUS:
                    stats["filtered_pages"] += 1
                    continue
                text = page.get("text", "")
                if len(text.strip()) < MIN_CONTENT_CHARS:
                    stats["filtered_empty_text"] += 1
                    continue
                chunks, overlaps = make_chunks(text, args.target, args.overlap)
                overlap_samples.extend(overlaps)
                length_samples.extend(len(c) for c in chunks)
                numeric_reliability = "unreliable" if status == "数字缺失" else "reliable"
                if numeric_reliability == "unreliable":
                    stats["pages_numeric_unreliable"] += 1
                    stats["chunks_numeric_unreliable"] += len(chunks)
                section = section_map.get(page["page_number"], "未知章节")
                if section == "未知章节":
                    stats["chunks_unknown_section"] += 1
                m = meta_by_key[key]
                for idx, chunk_text in enumerate(chunks, start=1):
                    rec = {
                        "chunk_id": chunk_id(page, idx),
                        "company_name": page["company_name"],
                        "stock_code": page["stock_code"],
                        "report_year": page["report_year"],
                        "report_period": page["report_period"],
                        "report_type": page["report_type"],
                        "section": section,
                        "page_number": page["page_number"],
                        "page_numbers": [page["page_number"]],
                        "source_url": page["source_url"],
                        "pdf_file_name": page["pdf_file_name"],
                        "text": chunk_text,
                        "page_status": status,
                        "numeric_reliability": numeric_reliability,
                        "chunk_index": idx,
                        "char_count": len(chunk_text),
                        "chunking_method": "sentence_boundary_800_120",
                        "stock_code_from_manifest": m["stock_code"],
                    }
                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    stats["chunks"] += 1
            stats["reports"] += 1

    print("DONE", json.dumps({
        "reports": stats["reports"],
        "pages_total": sum(v for k, v in stats.items() if k.startswith("page_")),
        "chunks": stats["chunks"],
        "filtered_pages": stats["filtered_pages"],
        "numeric_unreliable_pages": stats["pages_numeric_unreliable"],
        "numeric_unreliable_chunks": stats["chunks_numeric_unreliable"],
        "unknown_section_chunks": stats["chunks_unknown_section"],
        "chunk_length_min": min(length_samples) if length_samples else 0,
        "chunk_length_max": max(length_samples) if length_samples else 0,
        "overlap_max": max(overlap_samples) if overlap_samples else 0,
        "output": str(out_path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
