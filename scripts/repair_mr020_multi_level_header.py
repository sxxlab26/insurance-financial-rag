#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MR-020 多级表头定点修复（方案 A）

输入:  data/processed/sample_tables_improved_repaired_v3.jsonl
输出:  data/processed/sample_tables_improved_repaired_v4.jsonl
       reports/MR020_multi_level_header_repair_log.md
       reports/MR020_multi_level_header_repair_comparison.csv

严格边界:
  - 只改 source_review_id=MR-020 一条记录
  - header[8]: "其他全面收入保險財務準備金" -> "保險財務準備金"
  - 新增独立字段 column_header_annotations（列级组标题）
  - 清理 2 条已被 PDF 核验推翻的过时 pending_issues（保留尚未解决的第 3 条）
  - rows / quality_status / quality_issues / numeric_* / 追溯字段 全部不动
  - 其余 100 条逐字段不动
  - 不覆盖 v3
"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "data/processed/sample_tables_improved_repaired_v3.jsonl"
V4 = ROOT / "data/processed/sample_tables_improved_repaired_v4.jsonl"
LOG = ROOT / "reports/MR020_multi_level_header_repair_log.md"
CMP = ROOT / "reports/MR020_multi_level_header_repair_comparison.csv"
REVIEW = ROOT / "reports/MR020_multi_level_header_review.md"

RID = "MR-020"
OLD_H8 = "其他全面收入保險財務準備金"
NEW_H8 = "保險財務準備金"
SUBCOLS = ["公平值準備金", "外幣換算準備金", "保險財務準備金", "物業重估準備金", "其他"]
GROUP_COL_INDICES = [6, 7, 8, 9, 10]
NEW_CAH = [{
    "kind": "column_group_header",
    "text": "其他全面收入",
    "column_indices": GROUP_COL_INDICES,
    "note": "PDF 物理页 158、159；组标题位于列头上方，下划线覆盖列 6–10，不包含保留盈利和非控股权益。",
}]

# 已被本次 PDF 核验明确推翻的过时描述（行 26/28 全称已在 v3 中存在并与 PDF 一致）
STALE_PENDING_SUBSTR = [
    "人工记载为“另一个现金流量对冲行”但未给出确切完整名称；未猜测，保留原样（FIX-041）",
    "未被人工逐条建议覆盖；保留原样",
]

NUM_RE = re.compile(r"\d[\d,]*")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def num_tokens(rows):
    c = Counter()
    for row in rows:
        for cell in row:
            for m in NUM_RE.findall(str(cell)):
                c[m.replace(",", "")] += 1
    return c


def flat_diff(a, b, pre=""):
    out = []
    if type(a) != type(b):
        return [(pre, a, b)]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append((pre + "/" + k, "<missing>", b[k]))
            elif k not in b:
                out.append((pre + "/" + k, a[k], "<missing>"))
            else:
                out += flat_diff(a[k], b[k], pre + "/" + k)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append((pre + "[len]", len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            out += flat_diff(x, y, f"{pre}[{i}]")
        for i in range(len(a), len(b)):
            out.append((f"{pre}[{i}]", "<missing>", b[i]))
        for i in range(len(b), len(a)):
            out.append((f"{pre}[{i}]", a[i], "<missing>"))
    elif a != b:
        out.append((pre, a, b))
    return out


def main():
    v3_hash_before = sha(V3)
    with V3.open(encoding="utf-8") as f:
        v3 = [json.loads(l) for l in f if l.strip()]
    assert len(v3) == 101, f"v3 记录数异常: {len(v3)}"

    hits = [(i, t) for i, t in enumerate(v3) if t.get("source_review_id") == RID]
    assert len(hits) == 1, f"{RID} 定位异常: {[i for i, _ in hits]}"
    idx, src = hits[0]
    file_line = idx + 1

    # ---- 前置断言（防止误修） ----
    assert src["company_name"] == "友邦保险" and src["page_numbers"] == [158, 159]
    assert len(src["header"]) == 13
    assert src["header"][8] == OLD_H8, f"header[8] 非预期值: {src['header'][8]!r}"
    assert len(src["rows"]) == 46 and all(len(r) == 13 for r in src["rows"])
    assert "column_header_annotations" not in src
    assert src["quality_status"] == "通过" and src["quality_issues"] == []

    changes = []  # dict rows for CSV / log

    def rec(field, before, after, basis, result="PASS"):
        changes.append({
            "review_id": RID,
            "file_line": file_line,
            "field": field,
            "before": before if isinstance(before, str) else json.dumps(before, ensure_ascii=False),
            "after": after if isinstance(after, str) else json.dumps(after, ensure_ascii=False),
            "basis": basis,
            "result": result,
        })

    out = json.loads(json.dumps(src, ensure_ascii=False))  # deep copy

    # ---- 1. header[8] ----
    out["header"][8] = NEW_H8
    rec("header[8]", OLD_H8, NEW_H8,
        "PDF 物理页 158/159 第 8 列列名为「保險財務」+「準備金」；「其他全面收入」是上方独立组标题")

    # ---- 2. 新增列级注释字段（插在 structure_annotations 之后以保持字段逻辑顺序） ----
    rebuilt = {}
    for k, v in out.items():
        rebuilt[k] = v
        if k == "structure_annotations":
            rebuilt["column_header_annotations"] = NEW_CAH
    out = rebuilt
    rec("column_header_annotations", "<字段不存在>", NEW_CAH,
        "方案 A：扁平 header 保留，列级组标题独立承载；column_indices 0 起算，覆盖列 6–10")

    # ---- 3. 清理过时 pending_issues（仅 2 条有充分证据；第 3 条仍未解决，保留） ----
    kept, removed = [], []
    for p in out["pending_issues"]:
        if any(sig in p for sig in STALE_PENDING_SUBSTR):
            removed.append(p)
        else:
            kept.append(p)
    assert len(removed) == 2, f"过时注记匹配数异常: {len(removed)} -> {removed}"
    assert len(kept) == 1, f"保留注记数异常: {len(kept)} -> {kept}"
    out["pending_issues"] = kept
    for r in removed:
        rec("pending_issues[]", r, "<已清理>",
            "v3 中行 26/28 全称已存在且本轮已逐行核对与 PDF 物理页 159 完全一致，原「保留原样/未给出全称」描述已失效")

    # ---- 组装 v4（仅替换目标记录） ----
    v4 = [json.loads(json.dumps(t, ensure_ascii=False)) for t in v3]
    v4[idx] = out

    # ---- 验证 ----
    checks = []

    def ck(name, cond, detail=""):
        checks.append((name, bool(cond), detail))

    t = v4[idx]
    ck("1 header 长度 13", len(t["header"]) == 13, str(len(t["header"])))
    ck("2 header[8] 已修正", t["header"][8] == NEW_H8, t["header"][8])
    ck("3 column_indices 精确 [6,7,8,9,10]",
       t["column_header_annotations"][0]["column_indices"] == GROUP_COL_INDICES,
       str(t["column_header_annotations"][0]["column_indices"]))
    ck("4 五个子列名与 PDF 一致", [t["header"][i] for i in GROUP_COL_INDICES] == SUBCOLS,
       str([t["header"][i] for i in GROUP_COL_INDICES]))
    ck("5 rows 46 行 × 13 列未变",
       t["rows"] == src["rows"] and len(t["rows"]) == 46 and all(len(r) == 13 for r in t["rows"]))
    ck("6 165/165 数值 token 一致",
       num_tokens(t["rows"]) == num_tokens(src["rows"])
       and t["numeric_token_count_before"] == t["numeric_token_count_after"] == 165,
       f"{sum(num_tokens(t['rows']).values())} tokens")
    ck("7 其他 100 条与 v3 完全一致",
       all(v4[i] == v3[i] for i in range(len(v3)) if i != idx))
    ck("8 quality_status/quality_issues 未变",
       t["quality_status"] == src["quality_status"] and t["quality_issues"] == src["quality_issues"])
    ck("9 v3 SHA256 未变", sha(V3) == v3_hash_before, sha(V3)[:16] + "…")
    ck("10 v4 全部可解析", len(v4) == 101 and all(isinstance(x, dict) for x in v4))

    # 额外：只允许的字段发生变化
    diffs = flat_diff(src, t)
    # 仅允许 3 个逻辑字段变化；列表删除会让位置索引整体位移，故按字段前缀判定
    allowed_prefixes = ("/header[8]", "/column_header_annotations", "/pending_issues")
    unexpected = [d[0] for d in diffs if not d[0].startswith(allowed_prefixes)]
    ck("额外 仅允许字段发生变化", not unexpected, str(unexpected))
    ck("额外 未新增虚构数据行", not any(r[0] == "其他全面收入" for r in t["rows"]))
    ck("额外 structure_annotations 未改动", t["structure_annotations"] == src["structure_annotations"])
    ck("额外 追溯字段未改动",
       all(t[k] == src[k] for k in ["source_review_id", "source_jsonl_line", "source_pdf_file_name",
                                    "source_pdf_page_numbers", "original_table_title", "extraction_method",
                                    "table_index", "numeric_integrity"]))

    failed = [n for n, ok, _ in checks if not ok]
    if failed:
        for n, ok, d in checks:
            print(("PASS " if ok else "FAIL ") + n + (" | " + d if d else ""))
        sys.exit("验证失败，未写出输出文件: " + ", ".join(failed))

    # ---- 写出（v4 无 BOM，与 v3 一致；CSV 用 utf-8-sig 与既有对照表一致） ----
    with V4.open("w", encoding="utf-8", newline="\n") as f:
        for rec_t in v4:
            f.write(json.dumps(rec_t, ensure_ascii=False) + "\n")

    with CMP.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["review_id", "file_line", "field", "before", "after", "basis", "result"])
        w.writeheader()
        w.writerows(changes)

    # ---- 日志 ----
    L = []
    A = L.append
    A("# MR-020 多级表头修复日志（方案 A）")
    A("")
    A(f"- 生成时间：2026-11-27")
    A(f"- 依据报告：`reports/MR020_multi_level_header_review.md`")
    A("- 性质：定点修复，仅 MR-020 一条；其他 100 条、v3、PDF 均未改动。")
    A("")
    A("## 一、输入输出与哈希")
    A("")
    A("| 项目 | 文件 | SHA256 |")
    A("|---|---|---|")
    A(f"| 输入（v3，保持不变） | `data/processed/sample_tables_improved_repaired_v3.jsonl` | `{v3_hash_before}` |")
    A(f"| 输出（v4） | `data/processed/sample_tables_improved_repaired_v4.jsonl` | `{sha(V4)}` |")
    A(f"| 依据报告 | `reports/MR020_multi_level_header_review.md` | `{sha(REVIEW)}` |")
    A(f"| 对照表 | `reports/MR020_multi_level_header_repair_comparison.csv` | `{sha(CMP)}` |")
    A("")
    A("## 二、PDF 依据")
    A("")
    A("- PDF：`data/raw/友邦保险_2025_annual.pdf`，物理页 158、159（印刷页 156/157），《合併權益變動表》。")
    A("- 组标题「其他全面收入」位于列头行上方（y≈92），下划线 5 段覆盖 x=320.3→476.2（页 158）/ 326.0→481.9（页 159）。")
    A("- 覆盖子列：公平值準備金 / 外幣換算準備金 / 保險財務準備金 / 物業重估準備金 / 其他（列 6–10）；")
    A("  不含保留盈利（列 5）与非控股權益（列 11）。")
    A("- 第 8 列列头为「保險財務」+「準備金」两行文字；「其他全面收入」是独立组标题，不应并入列名。")
    A("")
    A("## 三、修改明细（逐字段前后对照）")
    A("")
    A("| review_id | 文件行 | 字段 | 修改前 | 修改后 | PDF 依据 | 结果 |")
    A("|---|---:|---|---|---|---|---|")
    for c in changes:
        bef = c["before"].replace("|", "\\|")
        aft = c["after"].replace("|", "\\|")
        if len(bef) > 120:
            bef = bef[:117] + "..."
        if len(aft) > 120:
            aft = aft[:117] + "..."
        A(f"| {c['review_id']} | {c['file_line']} | `{c['field']}` | {bef} | {aft} | {c['basis']} | {c['result']} |")
    A("")
    A("### pending_issues 清理说明（额外检查）")
    A("")
    A("- v3 原有 3 条 `pending_issues`。本次审查逐行核对确认：行 26、行 28 的完整名称在 v3 中已存在，")
    A("  且与 PDF 物理页 159 完全一致（46/46 行零差异），故原「未给出确切完整名称／保留原样」两条描述已被事实推翻，予以清理。")
    A("- 第 3 条 FIX-042「未做逐列人工确认」属于**尚未解决**事项（本轮为程序化核对，非人工复核通过），**予以保留**，")
    A("  且未改变 `quality_status`。")
    A("")
    A("## 四、明确未修改的字段")
    A("")
    A("- `rows` 全部 46 行（科目、附注、金额、破折号、括号负数）；")
    A("- `quality_status`、`quality_issues`、`numeric_integrity`、`numeric_token_count_before/after`；")
    A("- `header` 除 `[8]` 外的其余 12 列；`structure_annotations`、`row_notes`、`repair_actions`；")
    A("- 全部来源追溯字段；其余 100 条记录；原始 PDF 与 v3 文件。")
    A("")
    A("## 五、验证结果")
    A("")
    A("| # | 检查项 | 结果 | 说明 |")
    A("|---:|---|---|---|")
    for i, (n, ok, d) in enumerate(checks, 1):
        n_clean = re.sub(r"^\d+\s+", "", n)
        A(f"| {i} | {n_clean} | {'PASS' if ok else 'FAIL'} | {d or '-'} |")
    A("")
    A(f"结论：{len(checks)} 项检查全部通过；v4 共 {len(v4)} 条记录，MR-020 位于文件第 {file_line} 行。")
    A("")
    A("## 六、边界声明")
    A("")
    A("本轮仅修复 MR-020 多级表头，未进行全项目数据结构迁移，未修改其他 100 条记录，")
    A("未修改原始 PDF 与 v3，未启动切块、Embedding、FAISS、BM25 或 RAG，")
    A("未将任何表格标记为人工复核通过。等待人工验收。")
    A("")
    LOG.write_text("\n".join(L), encoding="utf-8")

    # ---- 控制台汇报 ----
    print(f"v3 lines: {len(v3)} | v4 lines: {len(v4)} | MR-020 file line: {file_line}")
    print(f"changes recorded: {len(changes)}")
    for n, ok, d in checks:
        print(("PASS " if ok else "FAIL ") + n + (" | " + d if d else ""))
    print("v3 sha256 (unchanged):", sha(V3))
    print("v4 sha256:", sha(V4))
    print("outputs:", V4.name, LOG.name, CMP.name)


if __name__ == "__main__":
    main()
