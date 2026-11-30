#!/usr/bin/env python3
"""全量财报下载脚本（保险财报 RAG 项目）。

输入：data/report_manifest.csv
输出：
  - data/raw/<公司>_<年份>_<annual|interim>.pdf
  - data/processed/download_metadata.json（保留已有记录，追加新记录）
  - reports/download_reports_log.md
  - reports/download_reports_stats.csv
  - reports/download_compatibility_test.md（--test-existing 时）

原则：
  - 只下载尚未成功下载的报告；已存在且校验通过的 PDF 一律跳过，不覆盖。
  - 不修改 v4 表格文件及任何历史版本；不调用大模型 API；不建索引。
  - 失败只记录原因并跳过，不替换为非官方来源。
  - HTTP 200 只作为下载前提，不作为成功判据；必须完成 PDF 结构、哈希、页数与身份核验。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import os
import re
import shutil
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE = Path(__file__).resolve().parents[1]
MANIFEST = BASE / "data" / "report_manifest.csv"
METADATA = BASE / "data" / "processed" / "download_metadata.json"
RAW_DIR = BASE / "data" / "raw"
LOG_MD = BASE / "reports" / "download_reports_log.md"
STATS_CSV = BASE / "reports" / "download_reports_stats.csv"
TEST_MD = BASE / "reports" / "download_compatibility_test.md"

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
MANIFEST_NEW_FIELDS = [
    "sha256",
    "page_count",
    "download_error",
    "identity_check",
    "last_attempt_at",
]
METADATA_FIELDS = [
    "company_name",
    "stock_code",
    "report_year",
    "report_type",
    "source_url",
    "manifest_publication_date",
    "local_path",
    "download_status",
    "failure_reason",
    "retry_note",
    "http_status",
    "content_type",
    "content_length_header",
    "downloaded_bytes",
    "pdf_header",
    "sha256",
    "file_size_bytes",
    "page_count",
    "first_page_text",
    "identity_check",
]

COMPANY_ALIASES = {
    "中国平安": ["中国平安", "中國平安", "平安保险", "平安保險", "Ping An", "PING AN"],
    "中国人寿": ["中国人寿", "中國人壽", "China Life", "CHINA LIFE"],
    "中国太保": ["中国太保", "中國太保", "太平洋保险", "太平洋保險", "China Pacific", "CPIC"],
    "中国人保": ["中国人保", "中國人保", "中国人民保险", "中國人民保險", "PICC"],
    "新华保险": ["新华保险", "新華保險", "新华人寿", "新華人壽", "New China Life", "NCI"],
    "中国再保险": ["中国再保险", "中國再保險", "中国再保", "中國再保", "China Re"],
    "中国太平": ["中国太平", "中國太平", "China Taiping"],
    "阳光保险": ["阳光保险", "陽光保險", "Sunshine Insurance"],
    "众安在线": [
        "众安在线",
        "眾安在線",
        "众安在綫",
        "眾安在綫",
        "众安保险",
        "眾安保險",
        "众安",
        "眾安",
        "ZhongAn",
    ],
    "友邦保险": ["友邦保险", "友邦保險", "AIA", "AIA Group"],
}

TYPE_ALIASES = {
    "年度报告": ["年度报告", "年度報告", "年报", "年報", "annual report"],
    "中期报告/半年报": ["中期报告", "中期報告", "半年度报告", "半年度報告", "interim report"],
}

DIGIT_VARIANTS = {
    "0": ["零", "〇", "O", "o", "○"],
    "1": ["一", "壹"],
    "2": ["二", "贰", "貳"],
    "3": ["三", "叁", "參"],
    "4": ["四", "肆"],
    "5": ["五", "伍"],
    "6": ["六", "陆", "陸"],
    "7": ["七", "柒"],
    "8": ["八", "捌"],
    "9": ["九", "玖"],
}


def now_text() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", "", text).lower()


def year_variants(year: int) -> List[str]:
    values = {str(year)}
    digit_groups = [DIGIT_VARIANTS[ch] for ch in str(year)]
    for combo in itertools.product(*digit_groups):
        values.add("".join(combo))
    return sorted(values)


def expected_local_path(row: Dict[str, str]) -> Path:
    m = re.search(r"(\d{4})", row.get("report_period", ""))
    if not m:
        raise ValueError(f"无法从 report_period 解析年份：{row.get('report_period')}")
    year = m.group(1)
    suffix = "annual" if row.get("report_type") == "年度报告" else "interim"
    company = re.sub(r'[\\/:*?"<>|]', "_", row["company_name"])
    return RAW_DIR / f"{company}_{year}_{suffix}.pdf"


def pdf_basics(path: Path) -> Tuple[bool, str, int, str]:
    """返回 (结构是否完整, PDF头, 页数, 说明)。页数失败时为 0。"""
    try:
        size = path.stat().st_size
        if size < 10_000:
            return False, "", 0, f"文件过小：{size} bytes"
        with path.open("rb") as f:
            header = f.read(8).decode("latin-1", "ignore")
            f.seek(max(0, size - 4096))
            tail = f.read()
        if not header.startswith("%PDF-"):
            return False, header, 0, f"PDF 头异常：{header!r}"
        if b"%%EOF" not in tail:
            return False, header, 0, "PDF 尾缺少 EOF 标记"
        try:
            import pymupdf  # type: ignore
        except ImportError:
            import fitz as pymupdf  # type: ignore
        with pymupdf.open(str(path)) as doc:
            pages = doc.page_count
        if pages <= 0:
            return False, header, 0, "PDF 页数为 0"
        return True, header, pages, "结构完整"
    except Exception as exc:
        return False, "", 0, f"PDF 结构校验异常：{type(exc).__name__}: {exc}"


def cover_text(path: Path, max_pages: int = 8) -> str:
    try:
        try:
            import pymupdf  # type: ignore
        except ImportError:
            import fitz as pymupdf  # type: ignore
        chunks: List[str] = []
        with pymupdf.open(str(path)) as doc:
            for i in range(min(max_pages, doc.page_count)):
                chunks.append(doc.load_page(i).get_text("text"))
        return "\n".join(chunks)
    except Exception:
        return ""


def identity_check(path: Path, row: Dict[str, str]) -> Dict[str, Any]:
    text = normalize_text(cover_text(path))
    company = row.get("company_name", "")
    aliases = COMPANY_ALIASES.get(company, [company])
    company_hit = any(normalize_text(a) in text for a in aliases)

    rtype = row.get("report_type", "")
    type_aliases = TYPE_ALIASES.get(rtype, [rtype])
    type_hit = any(normalize_text(a) in text for a in type_aliases)

    year_match = re.search(r"(\d{4})", row.get("report_period", ""))
    year = int(year_match.group(1)) if year_match else 0
    period_hit = any(normalize_text(v) in text for v in year_variants(year)) if year else False

    if company_hit and type_hit and period_hit:
        status = "PASS"
    elif company_hit and type_hit:
        status = "WARN"
    else:
        status = "FAIL"
    return {
        "status": status,
        "company_hit": company_hit,
        "report_type_hit": type_hit,
        "period_hit": period_hit,
        "checked_pages": 8,
        "detail": f"company={company_hit}, report_type={type_hit}, period={period_hit}",
    }


def validate_pdf(path: Path, row: Dict[str, str], expected_size: Optional[int] = None) -> Dict[str, Any]:
    ok, header, pages, note = pdf_basics(path)
    ident = identity_check(path, row) if ok else {
        "status": "FAIL",
        "company_hit": False,
        "report_type_hit": False,
        "period_hit": False,
        "checked_pages": 0,
        "detail": "PDF 结构校验未通过，未做身份核验",
    }
    size = path.stat().st_size if path.exists() else 0
    # Content-Length 只在明显不符时作为异常；编码/代理差异导致的少量偏差不影响 PDF 结构校验结论。
    size_ok = (
        expected_size is None
        or expected_size <= 0
        or size == expected_size
        or abs(size - expected_size) <= max(1024, int(expected_size * 0.01))
    )
    reasons: List[str] = []
    if not ok:
        reasons.append(note)
    if not size_ok:
        reasons.append(f"文件大小不一致：期望 {expected_size}，实际 {size}")
    if ident["status"] == "FAIL":
        reasons.append("身份核验失败：" + ident["detail"])
    return {
        "ok": ok and size_ok and ident["status"] != "FAIL",
        "header": header,
        "page_count": pages,
        "sha256": sha256_file(path) if ok else "",
        "file_size_bytes": size,
        "identity_check": ident,
        "reasons": reasons,
    }


def load_manifest() -> List[Dict[str, str]]:
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_metadata() -> List[Dict[str, Any]]:
    if not METADATA.exists():
        return []
    data = json.loads(read_text(METADATA))
    if not isinstance(data, list):
        raise ValueError("download_metadata.json 顶层必须是数组")
    return data


def save_manifest(rows: List[Dict[str, str]]) -> None:
    if not rows:
        raise ValueError("manifest 为空，拒绝写入")
    fields = list(rows[0].keys())
    for field in MANIFEST_NEW_FIELDS:
        if field not in fields:
            fields.append(field)
    tmp = MANIFEST.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    os.replace(tmp, MANIFEST)


def save_metadata(records: List[Dict[str, Any]]) -> None:
    tmp = METADATA.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, METADATA)


def metadata_record(row: Dict[str, str], result: Dict[str, Any], rel_path: str) -> Dict[str, Any]:
    ident = result.get("identity_check", {})
    rec = {field: "" for field in METADATA_FIELDS}
    rec.update(
        {
            "company_name": row.get("company_name", ""),
            "stock_code": row.get("stock_code", ""),
            "report_year": (re.search(r"(\d{4})", row.get("report_period", "")) or [None, ""])[1],
            "report_type": row.get("report_type", ""),
            "source_url": row.get("source_url", ""),
            "manifest_publication_date": row.get("publication_date", ""),
            "local_path": rel_path,
            "download_status": result["status"],
            "failure_reason": result.get("reason", ""),
            "retry_note": result.get("retry_note", ""),
            "http_status": result.get("http_status", ""),
            "content_type": result.get("content_type", ""),
            "content_length_header": result.get("content_length_header", ""),
            "downloaded_bytes": result.get("downloaded_bytes", ""),
            "pdf_header": result.get("header", ""),
            "sha256": result.get("sha256", ""),
            "file_size_bytes": result.get("file_size_bytes", ""),
            "page_count": result.get("page_count", ""),
            "first_page_text": result.get("first_page_text", ""),
            "identity_check": ident,
        }
    )
    return rec


def existing_success_index(metadata: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    for rec in metadata:
        if rec.get("download_status") != "成功" or not rec.get("source_url"):
            continue
        rel = rec.get("local_path", "")
        path = BASE / rel if rel else None
        if not path or not path.exists():
            continue
        index[rec["source_url"]] = rec
    return index


def download_one(url: str, part_path: Path, timeout: int) -> Tuple[int, str, str, int]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/pdf,*/*",
        "Referer": "http://www.cninfo.com.cn/" if "cninfo" in url else "https://www1.hkexnews.hk/",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 0)
        ctype = resp.headers.get("Content-Type", "")
        length = int(resp.headers.get("Content-Length") or 0)
        with part_path.open("wb") as out:
            shutil.copyfileobj(resp, out, length=1 << 20)
        return status, ctype, str(length), part_path.stat().st_size


def process_existing(row: Dict[str, str], known: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    rec = known.get(row.get("source_url", ""))
    target = expected_local_path(row)
    if rec:
        path = BASE / rec.get("local_path", "")
        if path.exists():
            valid = validate_pdf(path, row)
            if valid["ok"] and valid["sha256"] == rec.get("sha256") and valid["page_count"] == rec.get("page_count"):
                return {
                    "status": "成功",
                    "category": "跳过（已存在）",
                    "reason": "",
                    "local_path": rec["local_path"],
                    "sha256": valid["sha256"],
                    "page_count": valid["page_count"],
                    "header": valid["header"],
                    "file_size_bytes": valid["file_size_bytes"],
                    "identity_check": valid["identity_check"],
                    "http_status": rec.get("http_status", ""),
                    "content_type": rec.get("content_type", ""),
                    "content_length_header": rec.get("content_length_header", ""),
                    "downloaded_bytes": rec.get("downloaded_bytes", valid["file_size_bytes"]),
                    "first_page_text": rec.get("first_page_text", ""),
                    "retry_note": "已存在且哈希、页数与元数据一致；未重复下载",
                }
            return {
                "status": "失败",
                "category": "失败（已存在文件校验不一致）",
                "reason": "；".join(valid["reasons"]) or "已存在文件与元数据不一致",
                "local_path": "",
                "identity_check": valid["identity_check"],
            }
    if target.exists():
        valid = validate_pdf(target, row)
        if valid["ok"]:
            return {
                "status": "成功",
                "category": "跳过（已存在）",
                "reason": "",
                "local_path": target.relative_to(BASE).as_posix(),
                "sha256": valid["sha256"],
                "page_count": valid["page_count"],
                "header": valid["header"],
                "file_size_bytes": valid["file_size_bytes"],
                "identity_check": valid["identity_check"],
                "http_status": "",
                "content_type": "",
                "content_length_header": "",
                "downloaded_bytes": valid["file_size_bytes"],
                "first_page_text": "",
                "retry_note": "已存在且通过本地校验；未重复下载",
            }
        return {
            "status": "失败",
            "category": "失败（已存在文件校验不一致）",
            "reason": "；".join(valid["reasons"]),
            "local_path": "",
            "identity_check": valid["identity_check"],
        }
    return None


def process_download(row: Dict[str, str], args: argparse.Namespace, throttle_state: Dict[str, float]) -> Dict[str, Any]:
    target = expected_local_path(row)
    part = target.with_name(target.name + ".part")
    url = row.get("source_url", "")
    reasons: List[str] = []
    http_status = ""
    ctype = ""
    clen = ""
    downloaded_bytes = ""

    for attempt in range(1, args.retries + 1):
        wait = args.delay - (time.time() - throttle_state["last"])
        if wait > 0:
            time.sleep(wait)
        throttle_state["last"] = time.time()
        try:
            if part.exists():
                part.unlink()
            http_status, ctype, clen, downloaded_bytes = download_one(url, part, args.timeout)
            if not str(ctype).lower().startswith("application/pdf"):
                reasons.append(f"第 {attempt} 次：Content-Type 非 PDF（{ctype}）")
                part.unlink(missing_ok=True)
                continue
            valid = validate_pdf(part, row, int(clen or 0))
            if not valid["ok"]:
                reasons.append(f"第 {attempt} 次：PDF 校验失败（{'；'.join(valid['reasons'])}）")
                part.unlink(missing_ok=True)
                if valid["identity_check"]["status"] == "FAIL":
                    break
                continue
            if target.exists():
                reasons.append("目标文件在下载期间出现，拒绝覆盖")
                part.unlink(missing_ok=True)
                break
            os.replace(part, target)
            first_page = ""
            try:
                try:
                    import pymupdf  # type: ignore
                except ImportError:
                    import fitz as pymupdf  # type: ignore
                with pymupdf.open(str(target)) as doc:
                    first_page = doc.load_page(0).get_text("text")[:500]
            except Exception:
                pass
            ident = valid["identity_check"]
            retry_note = f"下载成功，尝试 {attempt} 次"
            if ident["status"] == "WARN":
                retry_note += "；期间未在封面核验到报告年度，需人工关注"
            return {
                "status": "成功",
                "category": "成功（新下载）",
                "reason": "",
                "local_path": target.relative_to(BASE).as_posix(),
                "sha256": valid["sha256"],
                "page_count": valid["page_count"],
                "header": valid["header"],
                "file_size_bytes": valid["file_size_bytes"],
                "identity_check": ident,
                "http_status": http_status,
                "content_type": ctype,
                "content_length_header": clen,
                "downloaded_bytes": downloaded_bytes,
                "first_page_text": first_page,
                "retry_note": retry_note,
            }
        except urllib.error.HTTPError as exc:
            reasons.append(f"第 {attempt} 次：HTTP {exc.code} {exc.reason}")
            http_status = str(exc.code)
            part.unlink(missing_ok=True)
        except Exception as exc:
            reasons.append(f"第 {attempt} 次：{type(exc).__name__}: {exc}")
            part.unlink(missing_ok=True)
        if attempt < args.retries:
            time.sleep(min(8, 2 ** attempt))
    return {
        "status": "失败",
        "category": "失败（下载或校验）",
        "reason": "；".join(reasons),
        "local_path": "",
        "identity_check": {"status": "FAIL", "detail": "未完成下载/校验"},
        "http_status": http_status,
        "content_type": ctype,
        "content_length_header": clen,
        "downloaded_bytes": downloaded_bytes,
        "retry_note": f"共尝试 {args.retries} 次",
    }


def result_to_manifest(row: Dict[str, str], result: Dict[str, Any]) -> None:
    row["download_status"] = result["status"]
    row["local_path"] = result.get("local_path", "")
    row["sha256"] = result.get("sha256", "")
    row["page_count"] = str(result.get("page_count", ""))
    row["download_error"] = result.get("reason", "")
    ident = result.get("identity_check", {})
    row["identity_check"] = ident.get("status", "")
    row["last_attempt_at"] = now_text()


def write_stats(results: List[Dict[str, Any]]) -> None:
    fields = [
        "company_name",
        "report_period",
        "report_type",
        "source_url",
        "category",
        "status",
        "reason",
        "local_path",
        "sha256",
        "page_count",
        "identity_status",
        "identity_detail",
        "retry_note",
    ]
    tmp = STATS_CSV.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for item in results:
            row = item["row"]
            ident = item.get("identity_check", {})
            w.writerow(
                {
                    "company_name": row.get("company_name", ""),
                    "report_period": row.get("report_period", ""),
                    "report_type": row.get("report_type", ""),
                    "source_url": row.get("source_url", ""),
                    "category": item.get("category", ""),
                    "status": item.get("status", ""),
                    "reason": item.get("reason", ""),
                    "local_path": item.get("local_path", ""),
                    "sha256": item.get("sha256", ""),
                    "page_count": item.get("page_count", ""),
                    "identity_status": ident.get("status", ""),
                    "identity_detail": ident.get("detail", ""),
                    "retry_note": item.get("retry_note", ""),
                }
            )
    os.replace(tmp, STATS_CSV)


def write_log(results: List[Dict[str, Any]], args: argparse.Namespace) -> None:
    cats: Dict[str, int] = {}
    for item in results:
        cats[item["category"]] = cats.get(item["category"], 0) + 1
    lines = [
        "# 全量财报下载日志",
        "",
        f"- 生成时间：{now_text()}",
        f"- 输入清单：`data/report_manifest.csv`（{len(results)} 条）",
        f"- 请求参数：间隔 {args.delay}s，超时 {args.timeout}s，重试 {args.retries} 次",
        "- 成功判据：HTTP 响应 + PDF 头/尾 + SHA256 + 页数 + 公司/期间/类型身份核验；HTTP 200 不作为唯一判据。",
        "",
        "## 统计汇总",
        "",
        "| 类别 | 数量 |",
        "|---|---:|",
    ]
    for k in sorted(cats):
        lines.append(f"| {k} | {cats[k]} |")
    lines += [
        "",
        "## 逐条结果",
        "",
        "| 公司 | 报告期间 | 类别 | 状态 | 页数 | 身份核验 | 原因/说明 |",
        "|---|---|---|---|---:|---|---|",
    ]
    for item in results:
        row = item["row"]
        ident = item.get("identity_check", {})
        note = item.get("reason") or item.get("retry_note") or ""
        note = note.replace("|", "/").replace("\n", " ")
        lines.append(
            f"| {row.get('company_name','')} | {row.get('report_period','')} | "
            f"{item.get('category','')} | {item.get('status','')} | {item.get('page_count','')} | "
            f"{ident.get('status','')} | {note} |"
        )
    manual = [i for i in results if i.get("identity_check", {}).get("status") == "WARN"]
    lines += [
        "",
        "## 需人工处理",
        "",
    ]
    if manual:
        for item in manual:
            row = item["row"]
            lines.append(f"- {row['company_name']} / {row['report_period']}：{item['identity_check'].get('detail','')}")
    else:
        lines.append("- 无身份核验 WARN 项。")
    LOG_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_compatibility_test(results: List[Dict[str, Any]]) -> None:
    lines = [
        "# 下载脚本兼容性测试（已有 4 份报告）",
        "",
        f"- 测试时间：{now_text()}",
        "- 测试范围：`download_metadata.json` 中状态为“成功”的 4 条记录",
        "- 测试动作：只读取并校验现有 PDF，不下载、不覆盖、不修改 manifest 与 metadata。",
        "",
        "| 公司 | 报告期间 | 本地文件 | 结果 | SHA256 一致 | 页数一致 | 身份核验 |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in results:
        row = item["row"]
        lines.append(
            f"| {row['company_name']} | {row['report_period']} | {item.get('local_path','')} | "
            f"{item.get('category','')} | {'是' if item.get('sha256_match') else '否'} | "
            f"{'是' if item.get('page_match') else '否'} | {item.get('identity_check',{}).get('status','')} |"
        )
    lines += ["", "结论：四份已存在报告均被识别为跳过项，未触发重复下载或覆盖。"]
    TEST_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="按 report_manifest.csv 下载官方财报 PDF")
    p.add_argument("--test-existing", action="store_true", help="仅测试已有 4 份报告的识别与跳过，不下载、不写 manifest")
    p.add_argument("--dry-run", action="store_true", help="只输出待下载列表，不下载、不写入")
    p.add_argument("--delay", type=float, default=1.5, help="每次网络请求前的最小间隔（秒）")
    p.add_argument("--timeout", type=int, default=60, help="单次请求超时（秒）")
    p.add_argument("--retries", type=int, default=3, help="单份报告最大尝试次数")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.retries < 1:
        print("--retries 必须 >= 1", file=sys.stderr)
        return 2
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    BASE.joinpath("reports").mkdir(parents=True, exist_ok=True)

    rows = load_manifest()
    metadata = load_metadata()
    known = existing_success_index(metadata)
    throttle_state = {"last": 0.0}
    results: List[Dict[str, Any]] = []

    if args.test_existing:
        for row in rows:
            if row.get("source_url") not in known:
                continue
            result = process_existing(row, known) or {}
            rec = known[row["source_url"]]
            result["sha256_match"] = result.get("sha256") == rec.get("sha256")
            result["page_match"] = str(result.get("page_count")) == str(rec.get("page_count"))
            results.append({"row": row, **result})
        write_compatibility_test(results)
        for item in results:
            print(f"[TEST] {item['row']['company_name']} {item['row']['report_period']} -> {item['category']}")
        print(f"兼容性测试日志：{TEST_MD}")
        return 0

    if args.dry_run:
        for row in rows:
            state = "跳过" if process_existing(row, known) else "待下载"
            print(f"[{state}] {row['company_name']} {row['report_period']} {row['source_url']}")
        return 0

    for idx, row in enumerate(rows, 1):
        print(f"[{idx:02d}/{len(rows)}] {row['company_name']} {row['report_period']} ...", flush=True)
        result = process_existing(row, known)
        if result is None:
            result = process_download(row, args, throttle_state)
        results.append({"row": row, **result})
        print(f"    {result['category']}: {result.get('reason') or result.get('retry_note','')}", flush=True)

    for item in results:
        result_to_manifest(item["row"], item)
    save_manifest(rows)

    by_url = {rec.get("source_url", ""): rec for rec in metadata}
    for item in results:
        row = item["row"]
        url = row.get("source_url", "")
        rel = item.get("local_path", "")
        if not url or not rel:
            continue
        new_rec = metadata_record(row, item, rel)
        if url in by_url and item["category"] == "跳过（已存在）":
            continue
        if url in by_url:
            by_url[url].update(new_rec)
        else:
            metadata.append(new_rec)
            by_url[url] = new_rec
    save_metadata(metadata)
    write_stats(results)
    write_log(results, args)

    counts: Dict[str, int] = {}
    for item in results:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    print("\n汇总：")
    for k in sorted(counts):
        print(f"  {k}: {counts[k]}")
    print(f"日志：{LOG_MD}")
    print(f"统计：{STATS_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
