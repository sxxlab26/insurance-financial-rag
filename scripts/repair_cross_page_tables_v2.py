# -*- coding: utf-8 -*-
"""第二轮定点修复：仅处理质量复核报告确认的 5 项明确错误。

输入：data/processed/sample_tables_improved_repaired.jsonl（第一轮修复版，101 条）
输出：data/processed/sample_tables_improved_repaired_v2.jsonl
      reports/cross_page_repair_v2_log.md
      reports/cross_page_repair_v2_comparison.csv

严格边界：不重新运行第一轮修复脚本；不修改原始 JSONL / PDF / CSV / 人工复核结论；
不改动任何 quality_status / review_status；不重新拆分数据行。
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/processed/sample_tables_improved_repaired.jsonl"
OUT_JSONL = ROOT / "data/processed/sample_tables_improved_repaired_v2.jsonl"
OUT_LOG = ROOT / "reports/cross_page_repair_v2_log.md"
OUT_CSV = ROOT / "reports/cross_page_repair_v2_comparison.csv"

EXPECTED_MR003_OLD = ["附注八", "", "2025年度", "2024年度"]
EXPECTED_MR003_NEW = ["", "附注八", "2025年度", "2024年度"]
EXPECTED_MR018_OLD = ["附註", "", "2025年", "2024年"]
EXPECTED_MR018_NEW = ["", "附註", "2025年", "2024年"]

MR020_RENAMES = {
    26: ("其他全面收入的金融資產的公平值收益",
         "於出售時重新分類至損益的按公平值計入其他全面收入的金融資產的公平值收益"),
    28: ("公平值收益/（虧損）",
         "現金流量對沖－計入其他全面收入的公平值收益/（虧損）"),
    29: ("公平值收益",
         "現金流量對沖－重新分類至損益的公平值收益"),
    32: ("收入/（開支）",
         "分佔聯營公司及合資公司的其他全面收入/（開支）"),
}

MR021_T1_HEADER_OLD = ["", "附註", "截至2025年12月31日止年度", "截至2024年12月31日止年度"]
MR021_T2_HEADER_OLD = ["", "附註", "截至2025年12月31日止年度", "截至2024年12月31日止年度"]
MR021_T2_HEADER_NEW = ["", "附註", "於2025年12月31日", "於2024年12月31日"]

OLD_SLICE_T1 = "拆表：保留合并现金流量表部分（行1-35，即原 rows[0:34]）（FIX-044）"
NEW_SLICE_T1 = "拆表：保留合并现金流量表部分（原 rows[0:35]，共 35 行）（FIX-044）"
OLD_SLICE_T2 = "拆表：新建“現金及現金等價物分析”记录（原 rows[35:37]）（FIX-044）"
NEW_SLICE_T2 = "拆表：新建“現金及現金等價物分析”记录（原 rows[35:38]，共 3 行）（FIX-044）"

OLD_NOTE_T1 = "合并现金流量表部分，止于“財政年末的現金及現金等價物”"
NEW_NOTE_T1 = "合并现金流量表部分，止于“財政年末的現金及現金等價物”；对应原始 rows[0:35]，共 35 行"
OLD_NOTE_T2 = "现金及现金等价物分析表部分，自“合併財務狀況表的現金及現金等價物”起；含银行透支及合并现金流量表现金及现金等价物"
NEW_NOTE_T2 = "现金及现金等价物分析表部分，自“合併財務狀況表的現金及現金等價物”起；含银行透支及合并现金流量表现金及现金等价物；对应原始 rows[35:38]，共 3 行"

changes = []  # dict: review_id, source_line, split_part, field, before, after, pdf_page, basis, result
POS_MAP = {}  # (review_id, split_part or None) -> 实际文件行号（1 基）


def record_change(rid, line, split, field, before, after, pdf_page, basis, result="PASS", file_line=None):
    changes.append({
        "review_id": rid,
        "source_jsonl_line": line,
        "file_line": file_line if file_line is not None else POS_MAP.get((rid, split), line),
        "split_part": split or "",
        "field": field,
        "before": json.dumps(before, ensure_ascii=False) if not isinstance(before, str) else before,
        "after": json.dumps(after, ensure_ascii=False) if not isinstance(after, str) else after,
        "pdf_page": pdf_page,
        "basis": basis,
        "result": result,
    })


def numeric_tokens(rows):
    toks = []
    for row in rows:
        for cell in row[2:]:
            if not cell:
                continue
            toks.extend(re.findall(r"-?[\d,]+(?:\.\d+)?", str(cell)))
    return toks


def main():
    with SRC.open(encoding="utf-8") as f:
        records = [json.loads(line) for line in f]
    assert len(records) == 101, f"期望 101 条，实际 {len(records)}"
    original = [json.loads(json.dumps(r, ensure_ascii=False)) for r in records]

    # 定位目标记录：按 source_review_id + split_part，禁止用行号硬编码定位
    def find(rid, split=None):
        hits = [i for i, r in enumerate(records)
                if r.get("source_review_id") == rid
                and (split is None or r.get("split_part") == split)]
        assert len(hits) == 1, f"定位失败 {rid}/{split}: {hits}"
        return hits[0]

    i_mr003 = find("MR-003")
    i_mr018 = find("MR-018")
    i_mr020 = find("MR-020")
    i_t1 = find("MR-021", "1/2")
    i_t2 = find("MR-021", "2/2")
    # 友邦资产负债表（无 review_id，PDF 156–157）用三字段精确锁定，确保不动
    i_aia_bs = [i for i, r in enumerate(records)
                if r.get("company_name") == "友邦保险"
                and r.get("table_title") == "资产负债表/财务状况表"
                and r.get("page_numbers") == [156, 157]]
    assert len(i_aia_bs) == 1, f"友邦资产负债表定位异常: {i_aia_bs}"
    i_aia_bs = i_aia_bs[0]

    # 实际文件行号（1 基），与 source_jsonl_line（源记录追溯号）区分：MR-021 两表同为 38，实际为 38/39
    for rid, split, idx in [("MR-003", None, i_mr003), ("MR-018", None, i_mr018),
                            ("MR-020", None, i_mr020), ("MR-021", "1/2", i_t1),
                            ("MR-021", "2/2", i_t2)]:
        POS_MAP[(rid, split)] = idx + 1

    # ---------- 1. MR-003 表头列错位 ----------
    r = records[i_mr003]
    assert r["header"] == EXPECTED_MR003_OLD, f"MR-003 表头与预期不符: {r['header']}"
    r["header"] = list(EXPECTED_MR003_NEW)
    record_change("MR-003", r["source_jsonl_line"], None, "header",
                  EXPECTED_MR003_OLD, EXPECTED_MR003_NEW, "194–195",
                  "PDF 列头为「项目名称（空）/ 附注八 / 2025年度 / 2024年度」，数据行仍为 [科目, 附注, 金额, 金额]")

    # ---------- 2. MR-018 表头列错位 ----------
    r = records[i_mr018]
    assert r["header"] == EXPECTED_MR018_OLD, f"MR-018 表头与预期不符: {r['header']}"
    r["header"] = list(EXPECTED_MR018_NEW)
    record_change("MR-018", r["source_jsonl_line"], None, "header",
                  EXPECTED_MR018_OLD, EXPECTED_MR018_NEW, "159–160",
                  "PDF 列头为「项目名称（空）/ 附註 / 2025年 / 2024年」")

    # ---------- 3. MR-020 四行科目名称 ----------
    r = records[i_mr020]
    assert len(r["rows"]) == 46
    for row_idx, (old_name, new_name) in MR020_RENAMES.items():
        assert r["rows"][row_idx][0] == old_name, \
            f"MR-020 row {row_idx} 名称与预期不符: {r['rows'][row_idx][0]}"
        r["rows"][row_idx][0] = new_name
        record_change("MR-020", r["source_jsonl_line"], None, f"rows[{row_idx}][0]",
                      old_name, new_name, "159（印刷页 157）",
                      "PDF 原文存在确切全称；仅改科目名，附注列与 11 个金额列未动")

    # ---------- 4. MR-021 第二张表表头 / 页码 ----------
    r2 = records[i_t2]
    assert r2["header"] == MR021_T2_HEADER_OLD, f"MR-021 第二表表头异常: {r2['header']}"
    assert r2["page_numbers"] == [160, 161], f"MR-021 第二表页码异常: {r2['page_numbers']}"
    r2["header"] = list(MR021_T2_HEADER_NEW)
    r2["page_numbers"] = [161]
    record_change("MR-021", r2["source_jsonl_line"], "2/2", "header",
                  MR021_T2_HEADER_OLD, MR021_T2_HEADER_NEW, "161（印刷页 159）",
                  "PDF 该分析表列头为时点口径「附註 / 於2025年12月31日 / 於2024年12月31日」，单位为百万美元")
    record_change("MR-021", r2["source_jsonl_line"], "2/2", "page_numbers",
                  [160, 161], [161], "161（印刷页 159）",
                  "该分析表仅出现在 PDF 物理第 161 页；第 160 页无此表内容")

    # ---------- 5. 拆表行数描述修正（不重新拆分数据） ----------
    r1 = records[i_t1]
    assert r1["header"] == MR021_T1_HEADER_OLD, "第一张表表头应保持原样"
    assert r1["page_numbers"] == [160, 161], "第一张表页码应保持原样"
    assert len(r1["rows"]) == 35 and len(r2["rows"]) == 3

    # 任务称 rows[0:34] 在 split_note，实际位于 repair_actions；两处说明字段都修正，数据不动
    assert OLD_SLICE_T1 in r1["repair_actions"], "T1 旧切片描述未找到"
    assert OLD_SLICE_T2 in r2["repair_actions"], "T2 旧切片描述未找到"
    r1["repair_actions"] = [NEW_SLICE_T1 if x == OLD_SLICE_T1 else x for x in r1["repair_actions"]]
    r2["repair_actions"] = [NEW_SLICE_T2 if x == OLD_SLICE_T2 else x for x in r2["repair_actions"]]
    record_change("MR-021", r1["source_jsonl_line"], "1/2", "repair_actions[2]",
                  OLD_SLICE_T1, NEW_SLICE_T1, "160–161",
                  "任务所述 rows[0:34] 实际位于 repair_actions；改为 rows[0:35]/共 35 行，数据行未重拆")
    record_change("MR-021", r2["source_jsonl_line"], "2/2", "repair_actions[2]",
                  OLD_SLICE_T2, NEW_SLICE_T2, "161",
                  "原 rows[35:37] 仅 2 行，改为 rows[35:38]/共 3 行，数据行未重拆")

    assert r1["split_note"] == OLD_NOTE_T1 and r2["split_note"] == OLD_NOTE_T2
    r1["split_note"] = NEW_NOTE_T1
    r2["split_note"] = NEW_NOTE_T2
    record_change("MR-021", r1["source_jsonl_line"], "1/2", "split_note",
                  OLD_NOTE_T1, NEW_NOTE_T1, "160–161",
                  "按任务要求补充准确行数说明：原始 rows[0:35]，共 35 行")
    record_change("MR-021", r2["source_jsonl_line"], "2/2", "split_note",
                  OLD_NOTE_T2, NEW_NOTE_T2, "161",
                  "按任务要求补充准确行数说明：原始 rows[35:38]，共 3 行")

    # ================= 质量检查 =================
    checks = []

    def ck(name, ok, detail):
        checks.append((name, "PASS" if ok else "FAIL", detail))
        assert ok, f"检查失败：{name} — {detail}"

    # 1/2/3 表头与名称
    ck("MR-003 表头与 PDF 一致", records[i_mr003]["header"] == EXPECTED_MR003_NEW,
       str(records[i_mr003]["header"]))
    ck("MR-018 表头与 PDF 一致", records[i_mr018]["header"] == EXPECTED_MR018_NEW,
       str(records[i_mr018]["header"]))
    names_ok = all(records[i_mr020]["rows"][i][0] == n for i, (_, n) in MR020_RENAMES.items())
    ck("MR-020 四行名称与 PDF 一致", names_ok,
       "; ".join(f"row{i}={records[i_mr020]['rows'][i][0]}" for i in MR020_RENAMES))

    # 4 MR-020 金额逐格不变（数值 token、科目→金额映射）
    amt_ok = all(original[i_mr020]["rows"][i][2:] == records[i_mr020]["rows"][i][2:]
                 for i in range(46))
    ck("MR-020 46 行 × 11 金额列逐格不变", amt_ok, "所有 rows[i][2:] 与第一轮修复版完全相同")
    ck("MR-020 数值 token 多重集不变",
       Counter(numeric_tokens(original[i_mr020]["rows"])) == Counter(numeric_tokens(records[i_mr020]["rows"])),
       "数值 token 多重集一致")
    ck("MR-020 数值所属科目正确（仅 4 行名称变化）",
       [i for i in range(46) if original[i_mr020]["rows"][i] != records[i_mr020]["rows"][i]] == list(MR020_RENAMES),
       "发生变化的行号恰为 26/28/29/32，且只变化 rows[i][0]")

    # 5 MR-021 第一张表保持原样
    ck("MR-021 第一张表表头与页码保持原样",
       records[i_t1]["header"] == original[i_t1]["header"]
       and records[i_t1]["page_numbers"] == original[i_t1]["page_numbers"] == [160, 161],
       f"header={records[i_t1]['header']}, pages={records[i_t1]['page_numbers']}")

    # 6/7/8 第二张表
    ck("MR-021 第二张表表头改为时点口径",
       records[i_t2]["header"] == MR021_T2_HEADER_NEW, str(records[i_t2]["header"]))
    ck("MR-021 第二张表页码为 [161]", records[i_t2]["page_numbers"] == [161],
       str(records[i_t2]["page_numbers"]))
    ck("MR-021 两表仍为 35 行与 3 行",
       len(records[i_t1]["rows"]) == 35 and len(records[i_t2]["rows"]) == 3,
       f"{len(records[i_t1]['rows'])} + {len(records[i_t2]['rows'])}")

    # 9 金额无丢失/重复/错位：拼接后与第一轮单表逐格比对
    merged = records[i_t1]["rows"] + records[i_t2]["rows"]
    ck("MR-021 拆表前后金额无丢失/重复/错位",
       merged == original[i_t1]["rows"] + original[i_t2]["rows"],
       "38 行整行（科目+附注+金额）按顺序拼接后与第一轮两表完全一致")
    ck("MR-021 数值 token 多重集不变",
       Counter(numeric_tokens(original[i_t1]["rows"] + original[i_t2]["rows"]))
       == Counter(numeric_tokens(merged)), "数值 token 多重集一致")
    ck("MR-021 数值所属期间/时点正确",
       records[i_t1]["header"][2:] == ["截至2025年12月31日止年度", "截至2024年12月31日止年度"]
       and records[i_t2]["header"][2:] == ["於2025年12月31日", "於2024年12月31日"],
       "第一表为年度期间口径，第二表为时点余额口径，与 PDF 一致")

    # 10 其他记录完全一致
    changed_idx = {i_mr003, i_mr018, i_mr020, i_t1, i_t2}
    other_diff = [i + 1 for i in range(len(records)) if i not in changed_idx and records[i] != original[i]]
    ck("除指定记录外其他 96 条完全一致", not other_diff, f"意外变化行号: {other_diff}")

    # 11 友邦资产负债表保持原样
    ck("友邦资产负债表（第 36 行）保持原样",
       records[i_aia_bs] == original[i_aia_bs]
       and records[i_aia_bs].get("quality_status") == "待人工检查",
       f"行号 {i_aia_bs + 1}，quality_status=待人工检查")

    # 12 质量状态 / 人工状态未变
    status_diff = [i + 1 for i in range(len(records))
                   if records[i].get("quality_status") != original[i].get("quality_status")]
    ck("所有 quality_status 未变", not status_diff, f"变化行号: {status_diff}")

    # ---------- 写出 v2 JSONL ----------
    with OUT_JSONL.open("w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with OUT_JSONL.open(encoding="utf-8") as f:
        reread = [json.loads(line) for line in f]
    ck("v2 JSONL 全部记录可正常读取", len(reread) == 101 and reread == records,
       f"{len(reread)} 条合法 JSON")

    # ---------- 写出对照 CSV ----------
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["review_id", "file_line", "source_jsonl_line", "split_part",
                                          "field", "before", "after", "pdf_page", "basis", "result"])
        w.writeheader()
        w.writerows(changes)

    # ---------- 写出修复日志 ----------
    lines = []
    A = lines.append
    A("# 九张跨页表第二轮定点修复日志")
    A("")
    A("- 修复时间：2026-11-26")
    A("- 输入：`data/processed/sample_tables_improved_repaired.jsonl`（第一轮修复版，101 条）")
    A("- 输出：`data/processed/sample_tables_improved_repaired_v2.jsonl`（101 条）、`reports/cross_page_repair_v2_comparison.csv`")
    A("- 脚本：`scripts/repair_cross_page_tables_v2.py`（可复现）")
    A("- 依据：`reports/cross_page_repair_quality_audit.md` 认定的 5 项明确错误；PDF 底稿为 `data/raw/` 中 4 份原始年报")
    A("- 边界：仅修复 5 项明确错误；未重新运行第一轮修复脚本；未重新拆分数据行；未修改任何质量状态或人工复核状态")
    A("")
    A("## 一、修复前 PDF 核验结论")
    A("")
    A("| 错误项 | PDF 核验 | 结论 |")
    A("|---|---|---|")
    A("| MR-003 表头 | 物理 194–195 页列头仅见「附注八 / 2025年度 / 2024年度」，项目名称列留空；数据行仍为 [科目, 附注, 金额, 金额] | 与提示词一致 |")
    A("| MR-018 表头 | 物理 159–160 页列头为「（空）/ 附註 / 2025年 / 2024年」 | 与提示词一致 |")
    A("| MR-020 名称 | 物理 159 页（印刷 157）逐行确认 4 处全称均确切存在 | 与提示词一致 |")
    A("| MR-021 第二表表头 | 物理 161 页分析表列头为「附註 / 於2025年12月31日 / 於2024年12月31日」，时点口径 | 与提示词一致 |")
    A("| MR-021 第二表页码 | 该分析表仅出现在物理 161 页；160 页为现金流量表续表，无此表 | 与提示词一致 |")
    A("")
    A("未发现 PDF 与提示词信息不一致，故 5 项均按提示执行。")
    A("")
    A("## 二、逐项修改明细")
    A("")
    A("| review_id | 记录位置 | 字段 | 修改前 | 修改后 | PDF 页码及依据 | 检查结果 |")
    A("|---|---|---|---|---|---|---|")
    for c in changes:
        pos = f"第 {c['file_line']} 行"
        if c["split_part"]:
            pos += f"（{c['split_part']}，source_jsonl_line={c['source_jsonl_line']}）"
        A(f"| {c['review_id']} | {pos} | `{c['field']}` | {c['before']} | {c['after']} | {c['pdf_page']}：{c['basis']} | {c['result']} |")
    A("")
    A("### 关于拆分行数描述的字段位置说明")
    A("")
    A("任务描述称 `rows[0:34]` 位于 `split_note`，但核对第一轮修复版后确认：该错误描述实际位于两条 MR-021 记录的 `repair_actions[2]`（`rows[0:34]` 与 `rows[35:37]`），`split_note` 原本只有文字说明、无行切片。")
    A("为达成「准确记录第一表 rows[0:35]/35 行、第二表 rows[35:38]/3 行」的目标，本轮同时修正了两处说明字段，并按要求在 `split_note` 中补充准确行数。**未因此重新拆分任何数据行**，两表行数仍为 35 + 3。")
    A("")
    A("MR-021 第二张表的 `pending_issues` 仍保留第一轮历史注记（称页码未确定），本轮按「只定点修复指定字段」的边界未改动；该注记现已过时，建议后续阶段单独清理，不影响本轮数值与页码正确性。")
    A("")
    A("## 三、质量检查结果")
    A("")
    A("| 检查项 | 结果 | 明细 |")
    A("|---|---|---|")
    for name, res, detail in checks:
        A(f"| {name} | {res} | {detail} |")
    A("")
    A("### 三类数值检查分别结论")
    A("")
    A("1. **数值 token 一致**：MR-020、MR-021 修复前后数值 token 多重集完全相同（PASS）。")
    A("2. **数值所属科目正确**：MR-020 仅第 26/28/29/32 行的 `rows[i][0]` 变化，46 行金额列逐格未动；MR-021 两表 38 行整行按顺序拼接与第一轮完全一致（PASS）。")
    A("3. **数值所属期间/时点正确**：第一表表头保持年度期间口径（截至2025/2024年12月31日止年度），第二表改为时点口径（於2025/2024年12月31日），与 PDF 两处表头分别对应（PASS）。三者独立检查，未互相替代。")
    A("")
    A("## 四、未处理事项（本轮边界外）")
    A("")
    A("- MR-001「资产」表头定位与「金融投资：」层级；MR-002 OCI 层级注释位置；MR-020 多级表头建模；MR-008 附注号 49；均保持原样。")
    A("- 友邦资产负债表（第 36 行，PDF 156–157，`quality_status=待人工检查`）原样保留，未创建 MR-025。")
    A("- MR-021 第二表 `pending_issues` 历史注记未改（见上）。")
    A("- 原始 JSONL、第一轮修复版 JSONL、4 份 PDF、人工复核 CSV 与结论、质量/人工状态均未改动。")
    A("")
    A("## 五、最终结论")
    A("")
    A("1. **5 项明确错误是否全部修复？** 是，MR-003/MR-018 表头、MR-020 四行名称、MR-021 第二表表头与页码均已修复。")
    A("2. **MR-020 四行名称是否全部与 PDF 一致？** 是，逐行与 PDF 物理 159 页原文核对一致。")
    A("3. **MR-020 金额列是否保持原样？** 是，46 行 × 11 金额列逐格未变，数值 token 多重集一致。")
    A("4. **MR-021 两张表的表头、页码是否分别正确？** 是，第一表保持期间表头 + [160,161]；第二表为时点表头 + [161]。")
    A("5. **是否存在其他记录被意外修改？** 否，其余 96 条与第一轮修复版逐字段完全一致。")
    A("6. **第一轮修复版是否保持不变？** 是，本轮仅读取该文件，未写入。")
    A("")
    A(f"本轮共修改 {len(changes)} 个字段，涉及 4 个 review_id（MR-003/MR-018/MR-020/MR-021），{len(checks)} 项质量检查全部 PASS。")
    A("")

    OUT_LOG.write_text("\n".join(lines), encoding="utf-8")

    print(f"输出完成：{OUT_JSONL} ({len(reread)} 条)")
    print(f"输出完成：{OUT_LOG}")
    print(f"输出完成：{OUT_CSV} ({len(changes)} 条修改)")
    print(f"质量检查：{len(checks)} 项，全部 PASS")


if __name__ == "__main__":
    main()
