#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MR-001 structure repair (方案 B), v2 -> v3.

Only four fields of the single MR-001 record are changed:
header, structure_annotations, repair_actions, pending_issues.
All rows/amounts/status/traceability fields and all other 100 records are untouched.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IN_JSONL = ROOT / "data" / "processed" / "sample_tables_improved_repaired_v2.jsonl"
OUT_JSONL = ROOT / "data" / "processed" / "sample_tables_improved_repaired_v3.jsonl"
OUT_LOG = ROOT / "reports" / "MR001_structure_repair_log.md"
REVIEW_REPORT = ROOT / "reports" / "MR001_structure_review.md"
PDF = ROOT / "data" / "raw" / "中国平安_2025_annual.pdf"

RID = "MR-001"
EXPECTED_HEADER = ["资产", "附注八", "2025年12月31日", "2024年12月31日"]
NEW_HEADER = ["", "附注八", "2025年12月31日", "2024年12月31日"]
EXPECTED_ROWS = 56
EXPECTED_TOKENS = 155

ANNOTATION_KEYS = {"row_index", "kind", "text", "note"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path: Path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def count_numeric_tokens(rows) -> int:
    """Match the convention used in earlier repair rounds: all row cells."""
    return sum(len(re.findall(r"-?[\d,]+(?:\.\d+)?", str(cell))) for row in rows for cell in row)


def token_multiset(rows) -> Counter:
    return Counter(
        tok
        for row in rows
        for cell in row
        for tok in re.findall(r"-?[\d,]+(?:\.\d+)?", str(cell))
    )


def flatdiff(a, b, prefix=""):
    out = []
    if type(a) is not type(b):
        return [(prefix, a, b)]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append((prefix + "/" + k, "<missing>", b[k]))
            elif k not in b:
                out.append((prefix + "/" + k, a[k], "<missing>"))
            else:
                out += flatdiff(a[k], b[k], prefix + "/" + k)
    elif isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            out += flatdiff(x, y, f"{prefix}[{i}]")
        if len(a) < len(b):
            for i in range(len(a), len(b)):
                out.append((f"{prefix}[{i}]", "<missing>", b[i]))
        elif len(a) > len(b):
            for i in range(len(b), len(a)):
                out.append((f"{prefix}[{i}]", a[i], "<missing>"))
    elif a != b:
        out.append((prefix, a, b))
    return out


def main() -> None:
    assert IN_JSONL.exists(), f"缺少输入文件: {IN_JSONL}"
    assert REVIEW_REPORT.exists(), f"缺少复核报告: {REVIEW_REPORT}"
    assert PDF.exists(), f"缺少 PDF 底稿: {PDF}"
    assert not OUT_JSONL.exists(), f"输出文件已存在，拒绝覆盖: {OUT_JSONL}"

    in_hash = sha256(IN_JSONL)
    assert in_hash == "ec0f6d7f1a27199bc08eea32210431aca3e4c2a88e2c2014c660527b49003d1d", (
        "输入 v2 哈希与本轮记录的基线不一致，停止修复"
    )

    recs = load_jsonl(IN_JSONL)
    assert len(recs) == 101, f"v2 记录数异常: {len(recs)}"

    hits = [(i, t) for i, t in enumerate(recs) if t.get("source_review_id") == RID]
    assert len(hits) == 1, f"MR-001 定位异常: {[i + 1 for i, _ in hits]}"
    idx, target = hits[0]
    before = copy.deepcopy(target)
    assert idx == 1, f"MR-001 不在预期文件第 2 行: {idx + 1}"

    # ---- 输入态断言：防止对已修复文件重复执行 ----
    assert before["header"] == EXPECTED_HEADER, f"输入 header 异常: {before['header']}"
    assert len(before["rows"]) == EXPECTED_ROWS, "输入 rows 行数异常"
    assert count_numeric_tokens(before["rows"]) == EXPECTED_TOKENS, "输入数值 token 数异常"
    assert len(before["structure_annotations"]) == 1, "输入结构注释数量异常"
    assert before["structure_annotations"][0]["row_index"] == 24
    assert before["structure_annotations"][0]["text"] == "负债及股东权益"
    assert len(before["repair_actions"]) == 2, "输入 repair_actions 数量异常"
    assert len(before["pending_issues"]) == 1, "输入 pending_issues 数量异常"
    assert "无法补回" in before["pending_issues"][0], "输入的错误注记文本异常"

    # 现有 schema：所有注释必须恰好为 row_index / kind / text / note 四个键
    for rec in recs:
        for ann in rec.get("structure_annotations") or []:
            assert set(ann.keys()) == ANNOTATION_KEYS, f"发现未预期的注释 schema: {ann}"

    # ---- 1. header[0] 恢复为空 ----
    target["header"] = list(NEW_HEADER)

    # ---- 2. structure_annotations：六条注释，修正旧记录 + 补五条 ----
    target["structure_annotations"] = [
        {
            "row_index": 0,
            "kind": "section_header",
            "text": "资产",
            "note": "PDF 物理页 187；列头行下方的表内分段标题，非列头；覆盖行 0–23（资产部分）；未插入数据行",
        },
        {
            "row_index": 10,
            "kind": "hierarchy_header",
            "text": "金融投资：",
            "note": "PDF 物理页 187；独立层级标题，无附注、无金额、无小计；下属数据行索引 10–13（附註 9–12）；行 14 长期股权投资不属其下；未插入数据行",
        },
        {
            "row_index": 24,
            "kind": "continuation_header",
            "text": "负债及股东权益",
            "note": "PDF 物理页 188；续页主分段标题，锚点为首条数据行（行 24）；原 JSONL 无独立标题行，以结构注释保留，未插入数据行（原 FIX-003；本轮依 PDF 补明物理页码与锚点含义）",
        },
        {
            "row_index": 24,
            "kind": "section_header",
            "text": "负债",
            "note": "PDF 物理页 188；列头下方次级分段标题，位于“负债及股东权益”之后、首条数据行（行 24）之前；未插入数据行",
        },
        {
            "row_index": 45,
            "kind": "continuation_header",
            "text": "负债及股东权益",
            "note": "PDF 物理页 189；续页主分段标题，锚点为首条数据行（行 45）；原 JSONL 无独立标题行，以结构注释保留，未插入数据行",
        },
        {
            "row_index": 45,
            "kind": "section_header",
            "text": "股东权益",
            "note": "PDF 物理页 189；列头下方次级分段标题，位于“负债及股东权益”之后、首条数据行（行 45）之前；未插入数据行",
        },
    ]
    for ann in target["structure_annotations"]:
        assert set(ann.keys()) == ANNOTATION_KEYS, "新增注释改变了既有 schema"

    # ---- 3. repair_actions：保留历史，追加本轮记录 ----
    target["repair_actions"] = before["repair_actions"] + [
        "方案B：header[0] 由“资产”恢复为空字符串，与 PDF 物理页 187 真正列头一致（MR001-STRUCT-01）",
        "“资产”从列头纠正为表内分段标题，写入 structure_annotations（PDF 物理页 187，锚定行 0）（MR001-STRUCT-02）",
        "补入“金融投资：”层级标题注释：PDF 物理页 187，无附注、无金额、无小计，覆盖行 10–13，行 14 长期股权投资不属其下；未新增数据行（MR001-STRUCT-03）",
        "补齐续页分段标题：PDF 物理页 188 补“负债”并把原“负债及股东权益”注释补明页码；PDF 物理页 189 补“负债及股东权益”“股东权益”（锚定行 45）（MR001-STRUCT-04）",
        "未新增数据行；未修改任何金额、科目名称、附注号及期间归属；所有修改均依据 PDF 物理页 187–189（MR001-STRUCT-05）",
    ]

    # ---- 4. pending_issues：替换被 PDF 证据推翻的注记 ----
    target["pending_issues"] = [
        "经 PDF 物理页187核验，金融投资：确为独立层级标题，无附注及金额；已通过 structure_annotations 记录，下属数据行索引10–13，未新增数据行。"
    ]

    # ================= 验证 =================
    checks = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, "PASS" if ok else "FAIL", detail))
        assert ok, f"检查失败: {name} {detail}"

    v3 = copy.deepcopy(recs)
    parsed_ok = True
    try:
        OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
        with OUT_JSONL.open("w", encoding="utf-8", newline="\n") as f:
            for rec in v3:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        reloaded = load_jsonl(OUT_JSONL)
    except Exception:
        parsed_ok = False
        raise
    check("1. v3 JSONL 全部记录可正常解析", parsed_ok and len(reloaded) == len(v3))
    check("2. 总记录数仍为 101 条", len(reloaded) == 101, f"实际 {len(reloaded)}")

    out_target = [t for t in reloaded if t.get("source_review_id") == RID]
    check("MR-001 唯一命中", len(out_target) == 1)
    out_t = out_target[0]
    check("3. MR-001 仍为 56 行", len(out_t["rows"]) == EXPECTED_ROWS, f"实际 {len(out_t['rows'])}")
    check(
        "4. MR-001 header 与 PDF 列头一致",
        out_t["header"] == NEW_HEADER,
        json.dumps(out_t["header"], ensure_ascii=False),
    )

    anns = out_t["structure_annotations"]
    expected_anns = [
        (0, "section_header", "资产", "187"),
        (10, "hierarchy_header", "金融投资：", "187"),
        (24, "continuation_header", "负债及股东权益", "188"),
        (24, "section_header", "负债", "188"),
        (45, "continuation_header", "负债及股东权益", "189"),
        (45, "section_header", "股东权益", "189"),
    ]
    got = [(a["row_index"], a["kind"], a["text"]) for a in anns]
    want = [(r, k, t) for r, k, t, _ in expected_anns]
    pages_ok = all(
        f"PDF 物理页 {page}" in anns[i]["note"]
        for i, (_, _, _, page) in enumerate(expected_anns)
    )
    check("5a. 六条结构注释齐全且无重复", len(anns) == 6 and got == want and len(set(got)) == 6)
    check("5b. 每条注释均按现有 schema 记录 PDF 物理页码", pages_ok)
    check("5c. 188 页“负债及股东权益”仅保留一条（已修正未重复）",
          sum(1 for a in anns if a["row_index"] == 24 and a["kind"] == "continuation_header") == 1)

    fin = [a for a in anns if a["text"] == "金融投资："]
    fin_ok = (
        len(fin) == 1
        and fin[0]["kind"] == "hierarchy_header"
        and "下属数据行索引 10–13" in fin[0]["note"]
        and "行 14 长期股权投资不属其下" in fin[0]["note"]
    )
    check("6. “金融投资：”仅覆盖行 10–13", fin_ok)
    check("7. 行 14“长期股权投资”不属“金融投资”", fin_ok and out_t["rows"][14][0] == "长期股权投资")

    check("8. 所有金额/科目/附注与 v2 逐格一致", out_t["rows"] == before["rows"])
    check("9a. 数值 token 多重集一致", token_multiset(out_t["rows"]) == token_multiset(before["rows"]))
    check(
        "9b. 数值 token 计数仍为 155/155",
        count_numeric_tokens(out_t["rows"]) == EXPECTED_TOKENS
        and out_t["numeric_token_count_before"] == 155
        and out_t["numeric_token_count_after"] == 155,
        f"重算 {count_numeric_tokens(out_t['rows'])}",
    )

    status_fields = [
        "quality_status", "quality_issues", "numeric_integrity",
        "numeric_token_count_before", "numeric_token_count_after",
        "company_name", "stock_code", "report_year", "report_type",
        "table_title", "canonical_title", "page_numbers", "currency", "unit",
        "extraction_method", "table_index", "source_review_id",
        "source_jsonl_line", "source_pdf_file_name", "source_pdf_page_numbers",
        "original_table_title", "row_notes", "rows",
    ]
    status_ok = all(out_t[k] == before[k] for k in status_fields)
    check("10. 状态/数值/追溯字段及 rows、row_notes 未改变", status_ok)

    others_ok = all(
        a == b for i, (a, b) in enumerate(zip(reloaded, recs)) if i != idx
    )
    check("11. 其他 100 条记录与 v2 逐字段完全一致", others_ok)

    allowed = {
        "/header[0]",
        "/structure_annotations",
        "/structure_annotations[0]/kind",
        "/structure_annotations[0]/note",
        "/structure_annotations[0]/row_index",
        "/structure_annotations[0]/text",
        "/structure_annotations[1]",
        "/structure_annotations[2]",
        "/structure_annotations[3]",
        "/structure_annotations[4]",
        "/structure_annotations[5]",
        "/repair_actions",
        "/repair_actions[2]",
        "/repair_actions[3]",
        "/repair_actions[4]",
        "/repair_actions[5]",
        "/repair_actions[6]",
        "/pending_issues",
        "/pending_issues[0]",
    }
    diffs = flatdiff(before, out_t)
    bad_paths = [p for p, _, _ in diffs if p not in allowed]
    check("目标记录仅四个指定字段发生变化", not bad_paths, f"意外路径: {bad_paths}")
    check("12. v2 文件 SHA256 与修复前记录一致", sha256(IN_JSONL) == in_hash, in_hash)

    out_hash = sha256(OUT_JSONL)
    changed_fields = [p for p, _, _ in diffs]

    log_lines = [
        "# MR-001 中国平安资产负债表结构修复执行日志",
        "",
        f"- 执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- 修复方案：方案 B（表头恢复 + 结构注释表达分段/层级标题，不新增数据行）",
        "- 依据报告：`reports/MR001_structure_review.md`",
        "- PDF 底稿：`data/raw/中国平安_2025_annual.pdf`，物理页 187–189（印刷页 183–185）",
        "- 输入：`data/processed/sample_tables_improved_repaired_v2.jsonl`",
        "- 输出：`data/processed/sample_tables_improved_repaired_v3.jsonl`",
        "",
        "## 一、文件与哈希",
        "",
        "| 项目 | 路径 | SHA256 |",
        "|---|---|---|",
        f"| 输入 v2 | `{IN_JSONL.relative_to(ROOT).as_posix()}` | `{in_hash}` |",
        f"| 输出 v3 | `{OUT_JSONL.relative_to(ROOT).as_posix()}` | `{out_hash}` |",
        f"| PDF 底稿 | `{PDF.relative_to(ROOT).as_posix()}` | `{sha256(PDF)}` |",
        f"| 依据报告 | `{REVIEW_REPORT.relative_to(ROOT).as_posix()}` | `{sha256(REVIEW_REPORT)}` |",
        "",
        "## 二、修复前后字段对照",
        "",
        "| 字段 | 修复前 | 修复后 |",
        "|---|---|---|",
        "| `header` | `['资产', '附注八', '2025年12月31日', '2024年12月31日']` | `['', '附注八', '2025年12月31日', '2024年12月31日']` |",
        "| `structure_annotations` | 1 条（行 24 续页标题，未注明页码） | 6 条（修正 1 条、新增 5 条，逐条注明 PDF 物理页码与锚点含义） |",
        "| `repair_actions` | 2 条历史记录 | 2 条历史记录原样保留 + 5 条本轮记录 |",
        "| `pending_issues` | 1 条：「金融投资…无法补回，疑似针对其他记录」 | 1 条：「经 PDF 物理页187核验，金融投资：确为独立层级标题，无附注及金额；已通过 structure_annotations 记录，下属数据行索引10–13，未新增数据行。」 |",
        "| `row_notes` | `{}` | `{}`（未修改） |",
        "| `rows`（56 行） | 原样 | 原样（逐格一致） |",
        "",
        "### 新增及调整的 `structure_annotations`",
        "",
        "| 状态 | PDF 物理页 | row_index | kind | text | note |",
        "|---|---:|---:|---|---|---|",
    ]
    for i, (r, k, t, page) in enumerate(expected_anns):
        state = "修正原记录" if (r, k, t) == (24, "continuation_header", "负债及股东权益") else "新增"
        log_lines.append(
            f"| {state} | {page} | {r} | `{k}` | {t} | {anns[i]['note']} |"
        )
    log_lines += [
        "",
        "锚点约定：`row_index` 指向标题之后的第一条数据行；覆盖区间与标题性质记录在 `note` 中。",
        "",
        "## 三、PDF 依据",
        "",
        "- 物理页 187：真正列头行第一列为空；「资产」位于列头下方、数据行上方，粗体独立成行，为分段标题。",
        "- 物理页 187：「金融投资：」y≈344 独立成行，该 y 带只有此一词，无附注、无金额、无小计；下方行 10–13 缩进，行 14「长期股权投资」回到标题同级。",
        "- 物理页 188：列头下方依次为「负债及股东权益」「负债」，首条数据行「短期借款」为行 24。",
        "- 物理页 189：列头下方依次为「负债及股东权益」「股东权益」，首条数据行「股本」为行 45。",
        "",
        "## 四、数值完整性检查",
        "",
        f"- `rows` 56 行全字段与 v2 完全一致：{out_t['rows'] == before['rows']}。",
        f"- 金额列逐格比对：{'PASS' if out_t['rows'] == before['rows'] else 'FAIL'}（未移动任何金额，未改变括号、正负号或期间归属）。",
        f"- 数值 token 多重集一致：{token_multiset(out_t['rows']) == token_multiset(before['rows'])}。",
        f"- 数值 token 计数重算：{count_numeric_tokens(out_t['rows'])}；记录字段 `{out_t['numeric_token_count_before']}/{out_t['numeric_token_count_after']}`。",
        "- `numeric_integrity=PASS` 保持不变。",
        "",
        "## 五、验证结果（17 项，覆盖任务要求的 12 项）",
        "",
        "| # | 检查项 | 结果 | 说明 |",
        "|---:|---|---|---|",
    ]
    for i, (name, result, detail) in enumerate(checks, 1):
        log_lines.append(f"| {i} | {name} | {result} | {detail or '—'} |")
    log_lines += [
        "",
        "## 六、目标记录实际发生变化的字段路径",
        "",
        "```",
        *changed_fields,
        "```",
        "",
        "## 七、本次没有修改的字段清单",
        "",
        "- `rows` 全部 56 行（科目名称、附注号、金额、括号、正负号）",
        "- `numeric_integrity`、`numeric_token_count_before`、`numeric_token_count_after`",
        "- `quality_status`、`quality_issues`（未标记人工复核通过）",
        "- `row_notes`",
        "- 全部来源追溯字段：`source_review_id`、`source_jsonl_line`、`source_pdf_file_name`、`source_pdf_page_numbers`、`original_table_title`",
        "- 报告身份字段：`company_name`、`stock_code`、`report_year`、`report_type`、`table_title`、`canonical_title`、`page_numbers`、`currency`、`unit`、`extraction_method`、`table_index`",
        "- 其他 100 条非 MR-001 记录全部字段",
        "- 原始 JSONL、第一轮修复版、第二轮修复版 JSONL、4 份原始 PDF、人工复核 CSV 与全部既有报告",
        "",
        "## 八、未能确定的 schema 问题（如实登记）",
        "",
        "1. 项目未见独立的 schema 文档；按现存 14 条注释的实际约定，仅使用 `row_index` / `kind` / `text` / `note` 四键，未新增 `page_number` 字段，PDF 物理页码写入 `note`。",
        "2. `kind='hierarchy_header'` 为本轮按任务指定值首次使用；既有注释中有 `hierarchy_subtotal`（用于带金额的太保 MR-007），本表无小计金额，故不沿用该值。是否需要统一命名规范待人工确认。",
        "3. `row_index` 机器语义（锚定标题后首条数据行）在已有注释中未成文；本轮按任务要求与该约定执行，并在 `note` 中显式说明。",
        "4. 「金融投资：」覆盖行 10–13 的区间以文本写在 `note` 中，没有结构化的 `covered_rows` 字段；是否扩展 schema 需人工决定。",
        "5. 行 10–13 的层级归属未在 `row_notes` 中重复表达；本次按“优先通过 structure_annotations 表达”执行。",
        "",
        "## 九、执行边界",
        "",
        "本轮仅执行 MR-001 结构修复。未开始其他表格修复、全量切块、Embedding、FAISS、BM25、RAG 检索或 Streamlit 开发。等待人工确认后再进入后续阶段。",
        "",
    ]
    OUT_LOG.write_text("\n".join(log_lines), encoding="utf-8")

    print(f"MR-001 v3 repair completed: {OUT_JSONL}")
    print(f"checks: {len(checks)} PASS / 0 FAIL")
    print(f"input sha256 : {in_hash}")
    print(f"output sha256: {out_hash}")
    print(f"changed field paths ({len(changed_fields)}): {changed_fields}")
    print(f"log: {OUT_LOG}")


if __name__ == "__main__":
    main()
