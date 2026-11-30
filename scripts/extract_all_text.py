# -*- coding: utf-8 -*-
"""全量正文提取：遍历 report_manifest.csv 中已下载成功的 PDF，逐页提取文本。

- 只读取 PDF 与清单，不下载、不修改清单、不修改任何既有数据文件。
- 保留空白页与异常页记录，并用 page_status 标记，供后续切块阶段做质量过滤。
- 默认输出 data/processed/all_text.jsonl。
- --test 仅处理原有 4 份样本 PDF，输出到 reports/extraction_compat_text.jsonl。
"""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "data" / "report_manifest.csv"
DEFAULT_OUT = BASE / "data" / "processed" / "all_text.jsonl"
TEST_OUT = BASE / "reports" / "extraction_compat_text.jsonl"

TEST_COMPANIES = {"中国平安", "中国太保", "中国再保险", "友邦保险"}
TEST_PERIOD = "2025年度"

NUM_RE = re.compile(r"\d")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
VALID_RE = re.compile(
    r"[\u3400-\u9fffA-Za-z0-9\s，。、：；？！（）()《》【】\[\]%％.,;:!?\-—/\\+'\"“”‘’·=+×*#&@$~]"
)
REPLACEMENT = "\ufffd"

SHORT_TEXT_THRESHOLD = 40
GIBBERISH_VALID_RATIO = 0.55
DIGIT_MISSING_CJK_THRESHOLD = 50


def derive_year(period: str):
    m = re.search(r"(20\d{2})", period or "")
    return int(m.group(1)) if m else None


def classify_page(text: str):
    """返回 (page_status, flags)。只做标记，不丢弃页面。"""
    body = (text or "").strip()
    flags = []
    if not body:
        return "空白页", ["empty_text_layer"]
    valid_ratio = sum(1 for c in body if VALID_RE.match(c)) / len(body)
    if REPLACEMENT in body or valid_ratio < GIBBERISH_VALID_RATIO:
        flags.append("low_valid_char_ratio")
        return "疑似乱码", flags
    if len(body) < SHORT_TEXT_THRESHOLD:
        flags.append("very_short_text")
        return "异常短文本", flags
    if len(CJK_RE.findall(body)) >= DIGIT_MISSING_CJK_THRESHOLD and not NUM_RE.search(body):
        flags.append("digit_missing_in_text_layer")
        return "数字缺失", flags
    return "正常", flags


def load_manifest(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return rows


def iter_reports(rows, test_mode: bool):
    for r in rows:
        if r["download_status"] != "成功":
            continue
        if not r["local_path"].strip():
            continue
        if test_mode and not (r["company_name"] in TEST_COMPANIES and r["report_period"] == TEST_PERIOD):
            continue
        yield r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--output", default=str(DEFAULT_OUT))
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    out_path = Path(args.output)
    if args.test and args.output == str(DEFAULT_OUT):
        out_path = TEST_OUT
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rows = load_manifest(Path(args.manifest))
    reports = list(iter_reports(rows, args.test))
    print(f"reports={len(reports)} output={out_path}")

    page_total = 0
    status_counter = Counter()
    failed = []
    pdf_digits_missing = []

    with out_path.open("w", encoding="utf-8") as fout:
        for r in reports:
            pdf_path = BASE / r["local_path"]
            if not pdf_path.exists():
                failed.append({"company": r["company_name"], "period": r["report_period"], "reason": "PDF missing"})
                continue
            year = derive_year(r["report_period"])
            pdf_status = Counter()
            total_pages = 0
            try:
                with pymupdf.open(str(pdf_path)) as doc:
                    total_pages = doc.page_count
                    for i in range(total_pages):
                        text = doc.load_page(i).get_text("text")
                        status, flags = classify_page(text)
                        status_counter[status] += 1
                        pdf_status[status] += 1
                        page_total += 1
                        rec = {
                            "company_name": r["company_name"],
                            "stock_code": r["stock_code"],
                            "report_year": year,
                            "report_type": r["report_type"],
                            "report_period": r["report_period"],
                            "page_number": i + 1,
                            "source_url": r["source_url"],
                            "pdf_file_name": pdf_path.name,
                            "text": text,
                            "page_status": status,
                            "text_char_count": len((text or "").strip()),
                            "page_flags": flags,
                        }
                        fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except Exception as e:
                failed.append({
                    "company": r["company_name"],
                    "period": r["report_period"],
                    "reason": f"{type(e).__name__}: {e}",
                })
                continue
            if pdf_status["数字缺失"] > total_pages * 0.2:
                pdf_digits_missing.append({
                    "company": r["company_name"],
                    "period": r["report_period"],
                    "pages_missing_digits": pdf_status["数字缺失"],
                    "page_count": total_pages,
                })
            print(f"  {r['company_name']} {r['report_period']}: pages={total_pages} status={dict(pdf_status)}")

    print("DONE", json.dumps({
        "reports": len(reports),
        "pages": page_total,
        "status": dict(status_counter),
        "failed": failed,
        "pdf_digits_missing": pdf_digits_missing,
        "output": str(out_path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
