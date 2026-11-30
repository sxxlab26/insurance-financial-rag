# -*- coding: utf-8 -*-
"""
执行已完成人工复核的 9 张跨页表结构修复（只读原始文件，输出独立修复版本）。

原则：
- 不覆盖 sample_tables_improved.jsonl 等任何原始文件。
- 不改动任何金额/百分比/括号/正负号/单位/年份/公司/股票代码/PDF 页码。
- 层级标题用结构注释字段保留，不插入数据行（避免将标题误作科目数据）。
- 无法从人工结论或原始记录确定的信息，保留原样并记录为待处理问题。
- 友邦保险资产负债表（第 36 行）不处理，原样复制。
"""
import json
import csv
import os
import copy
import re
import collections

BASE = r"D:\桌面\insurance-financial-rag"
SRC = os.path.join(BASE, "data", "processed", "sample_tables_improved.jsonl")
OUT = os.path.join(BASE, "data", "processed", "sample_tables_improved_repaired.jsonl")
CMP = os.path.join(BASE, "reports", "cross_page_repair_comparison.csv")
STATS = os.path.join(BASE, "data", "processed", "repair_internal_stats.json")

TARGET = {
    2: "MR-001", 3: "MR-002", 4: "MR-003", 9: "MR-007", 10: "MR-008",
    29: "MR-015", 32: "MR-018", 37: "MR-020", 38: "MR-021",
}

PDF_BY_COMPANY = {
    "中国平安": "中国平安_2025_annual.pdf",
    "中国太保": "中国太保_2025_annual.pdf",
    "中国再保险": "中国再保险_2025_annual.pdf",
    "友邦保险": "友邦保险_2025_annual.pdf",
}

NUM_RE = re.compile(r"\d[\d,]*")


def num_tokens(rows):
    """从所有单元格抽取数字 token（去千分位），用于数值完整性比对。"""
    c = collections.Counter()
    for row in rows:
        for cell in row:
            for m in NUM_RE.findall(str(cell)):
                c[m.replace(",", "")] += 1
    return c


def set_label(rows, idx, old, new):
    assert rows[idx][0] == old, "label mismatch at row %d: expected %r got %r" % (idx, old, rows[idx][0])
    rows[idx][0] = new


def set_note(rows, idx, note, expect_label=None):
    if expect_label is not None:
        assert rows[idx][0] == expect_label, "note row %d label mismatch: %r" % (idx, rows[idx][0])
    assert str(rows[idx][1]).strip() == "", "note cell row %d not empty: %r" % (idx, rows[idx][1])
    rows[idx][1] = note


def annotate(anns, idx, kind, text, note=""):
    anns.append({"row_index": idx, "kind": kind, "text": text, "note": note})


def base_record(t, line, rid):
    r = copy.deepcopy(t)
    r["source_review_id"] = rid
    r["source_jsonl_line"] = line
    r["source_pdf_file_name"] = PDF_BY_COMPANY[t["company_name"]]
    r["source_pdf_page_numbers"] = copy.deepcopy(t["page_numbers"])
    r["original_table_title"] = t["table_title"]
    r["structure_annotations"] = []
    r["row_notes"] = {}
    r["repair_actions"] = []
    r["pending_issues"] = []
    return r


def main():
    original = [json.loads(l) for l in open(SRC, encoding="utf-8")]
    assert len(original) == 100, len(original)

    repaired = []
    details = {}
    comparisons = []

    for line, t in enumerate(original, 1):
        rid = TARGET.get(line)
        if rid is None:
            repaired.append(copy.deepcopy(t))
            continue

        before_tokens = num_tokens(t["rows"])
        before_rows = copy.deepcopy(t["rows"])
        r = base_record(t, line, rid)
        rows = r["rows"]
        anns = r["structure_annotations"]
        actions = r["repair_actions"]
        pending = r["pending_issues"]
        split_extra = None

        if rid == "MR-001":
            assert r["header"][0] == ""
            r["header"][0] = "资产"
            actions.append("表头第一列由空改为“资产”（人工建议 FIX-001）")
            annotate(anns, 24, "continuation_header", "负债及股东权益",
                     "人工复核指出续页表头为“负债及股东权益”；原 JSONL 无独立标题行，故以结构注释保留，未插入数据行。具体续页页码未能从原始记录确定")
            actions.append("续页标题“负债及股东权益”以结构注释保留（FIX-003）")
            pending.append("人工记录提及“金融投资”层级标题，但本表原始 rows 中不存在该行，无法补回，未编造（对应 FIX-002，疑似针对其他记录）")

        elif rid == "MR-002":
            note_map = {
                20: ("承保财务损益31(5)", "承保财务损益", "31(5)"),
                23: ("业务及管理费51(1)", "业务及管理费", "51(1)"),
                26: ("其他业务成本51(2)", "其他业务成本", "51(2)"),
                31: ("加：营业外收入54", "加：营业外收入", "54"),
                32: ("减：营业外支出55", "减：营业外支出", "55"),
                34: ("减：所得税费用56", "减：所得税费用", "56"),
                40: ("基本每股收益57(1)", "基本每股收益", "57(1)"),
                41: ("稀释每股收益57(2)", "稀释每股收益", "57(2)"),
            }
            for i, (old, new, note) in note_map.items():
                set_label(rows, i, old, new)
                set_note(rows, i, note)
            actions.append("8 处附注号从科目名拆入附注列：31(5)、51(1)、51(2)、54、55、56、57(1)、57(2)（FIX-004~011）")
            set_label(rows, 42, "债务工具公允价值变动",
                      "以公允价值计量且其变动计入其他综合收益的债务工具公允价值变动")
            set_label(rows, 43, "债务工具信用减值准备",
                      "以公允价值计量且其变动计入其他综合收益的债务工具信用减值准备")
            actions.append("2 个 OCI 债务工具科目恢复完整名称（FIX-012）")
            annotate(anns, 42, "section_headers_from_manual_review",
                     "七、其他综合收益的税后净额；归属于母公司股东的其他综合收益的税后净额；将重分类进损益的其他综合收益；不能重分类进损益的其他综合收益",
                     "人工复核指出上述层级标题未完整保留；原始 rows 无对应独立标题行，无法逐行确定插入位置，故集中记录为结构注释，未插入数据行（FIX-013）")
            actions.append("OCI 层级标题以结构注释保留，未插入数据行（FIX-013）")
            r["row_notes"]["57"] = "原件空白行/需确认业务含义；数值 154,349 与 107,948 保留原样，未补写科目名、未删除（FIX-014）"
            actions.append("末尾空科目名称行保留并加注说明（FIX-014）")

        elif rid == "MR-003":
            note_map = {
                11: ("收到的其他与经营活动有关的现金59(3)", "收到的其他与经营活动有关的现金", "59(3)"),
                25: ("支付的其他与经营活动有关的现金59(4)", "支付的其他与经营活动有关的现金", "59(4)"),
                27: ("经营活动产生的现金流量净额59(1)", "经营活动产生的现金流量净额", "59(1)"),
                58: ("五、现金及现金等价物净增加/（减少）额59(2)", "五、现金及现金等价物净增加/（减少）额", "59(2)"),
                60: ("六、年末现金及现金等价物余额59(5)", "年末现金及现金等价物余额", "59(5)"),
            }
            for i, (old, new, note) in note_map.items():
                set_label(rows, i, old, new)
                set_note(rows, i, note)
            actions.append("5 处附注号从科目名拆入附注列：59(3)、59(4)、59(1)、59(2)、59(5)（FIX-015~019）")
            annotate(anns, 60, "section_number", "六、",
                     "人工要求将“六、”作为层级编号；“年末现金及现金等价物余额”为科目名，附注 59(5)（FIX-019）")
            for i, title in [(0, "一、经营活动产生的现金流量"),
                             (28, "二、投资活动产生的现金流量"),
                             (39, "三、筹资活动产生的现金流量")]:
                annotate(anns, i, "section_header", title,
                         "人工复核给出的分段标题；插入位置依据活动类别内容边界推定，原始 rows 无独立标题行，未插入数据行（FIX-020）")
            actions.append("经营/投资/筹资活动分段标题以结构注释保留（FIX-020）")

        elif rid == "MR-007":
            assert r["header"][0] == "资产"
            annotate(anns, 22, "continuation_header", "负债和股东权益",
                     "人工复核指出续表表头为“负债和股东权益”；原 JSONL 无独立标题行，以结构注释保留，未沿用第一页“资产”作为续页唯一表头（FIX-021）")
            actions.append("续页标题“负债和股东权益”以结构注释保留（FIX-021）")
            annotate(anns, 4, "hierarchy_subtotal", "金融投资：",
                     "“金融投资：”为层级小计标题且原件含小计金额，保留原数据行并以注释区分，不作为普通科目（人工复核：金融投资小计金额与官方报表对应）")
            actions.append("“金融投资：”标注为层级小计，未改动金额")

        elif rid == "MR-008":
            assert [str(c) for c in rows[40][2:]] == ["(57,621)", "105,022"], rows[40]
            assert [str(c) for c in rows[41][2:]] == ["(98)", "220"], rows[41]
            set_label(rows, 40, "以公允价值计量且其变动计入其他综合收益的债务工具",
                      "以公允价值计量且其变动计入其他综合收益的债务工具公允价值变动")
            set_label(rows, 41, "以公允价值计量且其变动计入其他综合收益的债务工具",
                      "以公允价值计量且其变动计入其他综合收益的债务工具信用损失准备")
            actions.append("两条同名科目按金额对应补全：行40=公允价值变动(57,621/105,022)，行41=信用损失准备(98/220)（FIX-022）")
            assert [str(c) for c in rows[46][2:]] == ["22,489", "53,241"], rows[46]
            set_label(rows, 46, "七、综合收益总额", "综合收益总额")
            annotate(anns, 46, "section_header", "七、综合收益总额",
                     "人工要求拆为标题与数据行；标题以结构注释保留，数据行科目改为“综合收益总额”，金额 22,489/53,241 未变（FIX-023）")
            actions.append("“七、综合收益总额”拆分为结构标题+数据行，金额未变（FIX-023）")
            annotate(anns, 49, "section_header", "八、每股收益",
                     "人工要求补回每股收益分段标题；原始 rows 无独立标题行，以结构注释保留，未插入数据行（FIX-024）")
            annotate(anns, 35, "section_header", "六、其他综合损益的税后净额（附注48）",
                     "人工建议保留层级信息；具体位置按内容边界推定，以结构注释保留，未插入数据行（FIX-025）")
            actions.append("“八、每股收益”及“六、其他综合损益的税后净额（附注48）”以结构注释保留（FIX-024~025）")

        elif rid == "MR-015":
            assert [str(c) for c in rows[20][2:]] == ["527,763,431", "508,347,105"]
            assert [str(c) for c in rows[32][2:]] == ["408,448,737", "395,682,308"]
            assert [str(c) for c in rows[38][2:]] == ["119,314,694", "112,664,797"]
            set_label(rows, 33, "股本42", "股本")
            set_note(rows, 33, "42")
            actions.append("“股本42”拆为科目“股本”+附注“42”（FIX-026）")
            r["verification_basis"] = "以港交所2025年年报合并财务状况表为核对底稿；资产合计527,763,431、负债合计408,448,737、权益合计119,314,694 已断言一致；不得混用其他披露版本口径（FIX-027~028）"
            actions.append("记录核对底稿与三项合计金额断言（FIX-027~028）")

        elif rid == "MR-018":
            note_map = {
                0: ("經營活動產生的現金44(a)", "經營活動產生的現金", "44(a)"),
                11: ("發行債券收到的款項39", "發行債券收到的款項", "39"),
                12: ("償還債券及票據支付的款項39", "償還債券及票據支付的款項", "39"),
                23: ("年末現金及現金等價物44(b)", "年末現金及現金等價物", "44(b)"),
            }
            for i, (old, new, note) in note_map.items():
                set_label(rows, i, old, new)
                set_note(rows, i, note)
            actions.append("4 处附注号拆入附注列：44(a)、39、39、44(b)（FIX-029~032）")
            for i, title in [(0, "經營活動"), (3, "投資活動"), (10, "融資活動")]:
                annotate(anns, i, "section_header", title,
                         "人工要求保留活动类别分段标题；原始 rows 无独立标题行，位置按内容边界推定，以结构注释保留，未插入数据行（FIX-033）")
            actions.append("经营/投资/融资活动分段标题以结构注释保留（FIX-033）")

        elif rid == "MR-020":
            assert r["header"][0] == "附註" and r["header"][1] == ""
            r["header"][0], r["header"][1] = "", "附註"
            actions.append("表头前两列顺序修正为“项目名称/附註”，仅交换表头文字，数值列未移动（FIX-034）")
            for i in (13, 36):
                assert rows[i][0] == "股息13" and str(rows[i][1]).strip() == ""
                set_label(rows, i, "股息13", "股息")
                set_note(rows, i, "13")
            actions.append("两处“股息13”拆为科目“股息”+附注“13”（FIX-035）")
            renames = {
                2: ("公平值收益", "按公平值計入其他全面收入的金融資產的公平值收益", "首处，FIX-036"),
                3: ("其他全面收入的金融資產的公平值虧損", "於出售時重新分類至損益的按公平值計入其他全面收入的金融資產的公平值虧損", "FIX-037"),
                5: ("公平值虧損", "現金流量對沖－計入其他全面收入的公平值虧損", "FIX-038"),
                6: ("公平值收益", "現金流量對沖－重新分類至損益的公平值收益", "现金流量对冲对应行，紧随行5，FIX-039"),
                9: ("（開支）/收入", "分佔聯營公司及合資公司的其他全面（開支）/收入", "FIX-040"),
                25: ("公平值收益/（虧損）", "按公平值計入其他全面收入的金融資產的公平值收益/（虧損）", "2024年度有金额行，FIX-041"),
            }
            for i, (old, new, why) in renames.items():
                set_label(rows, i, old, new)
            actions.append("6 处繁体科目名按人工结论恢复完整（FIX-036~041）")
            pending.append("行28“公平值收益/（虧損）”（2024年度、金额全为“–”）人工记载为“另一个现金流量对冲行”但未给出确切完整名称；未猜测，保留原样（FIX-041）")
            pending.append("行26“其他全面收入的金融資產的公平值收益”未被人工逐条建议覆盖；保留原样")
            pending.append("人工建议修复后再做一次列数/金额对齐检查（FIX-042）；本次仅完成结构修复与数值 token 完整性比对，未做逐列人工确认")

        elif rid == "MR-021":
            assert rows[6][0] == "對若干營運項目的影響"
            rows[6][0] = "投資收入及非現金營運項目，包括匯率變動對若干營運項目的影響"
            actions.append("“對若干營運項目的影響”恢复完整科目名（FIX-043）")
            assert rows[34][0] == "財政年末的現金及現金等價物"
            assert rows[35][0] == "合併財務狀況表的現金及現金等價物22"
            rows[35][0] = "合併財務狀況表的現金及現金等價物"
            set_note(rows, 35, "22")
            actions.append("“合併財務狀況表的現金及現金等價物22”拆为科目+附注“22”（FIX-045）")

            t1 = copy.deepcopy(r)
            t1["table_title"] = "合併現金流量表"
            t1["rows"] = copy.deepcopy(rows[:35])
            t1["split_part"] = "1/2"
            t1["split_note"] = "合并现金流量表部分，止于“財政年末的現金及現金等價物”"
            t1["repair_actions"].append("拆表：保留合并现金流量表部分（行1-35，即原 rows[0:34]）（FIX-044）")

            t2 = copy.deepcopy(r)
            t2["table_title"] = "現金及現金等價物分析"
            t2["rows"] = copy.deepcopy(rows[35:])
            t2["split_part"] = "2/2"
            t2["split_note"] = "现金及现金等价物分析表部分，自“合併財務狀況表的現金及現金等價物”起；含银行透支及合并现金流量表现金及现金等价物"
            t2["repair_actions"].append("拆表：新建“現金及現金等價物分析”记录（原 rows[35:37]）（FIX-044）")
            t2["pending_issues"].append("两表页码来源均沿用原记录 160/161；未能从原始记录确定各表精确页码，未推定印刷页码")
            split_extra = t2
            r = t1

        after_tokens = num_tokens(r["rows"])
        if split_extra is not None:
            after_tokens = after_tokens + num_tokens(split_extra["rows"])
        same = before_tokens == after_tokens
        r["numeric_integrity"] = "PASS" if same else "FAIL"
        r["numeric_token_count_before"] = sum(before_tokens.values())
        r["numeric_token_count_after"] = sum(after_tokens.values())
        if not same:
            missing = before_tokens - after_tokens
            extra = after_tokens - before_tokens
            r["pending_issues"].append("数值 token 比对不一致：缺失 %s；新增 %s。已停止本表修复并保留原始 rows。" %
                                       (dict(missing), dict(extra)))
            r["rows"] = before_rows
            r["numeric_integrity"] = "FAIL-REVERTED"
            if split_extra is not None:
                split_extra = None

        repaired.append(r)
        if split_extra is not None:
            repaired.append(split_extra)

        comparisons.append({
            "review_id": rid,
            "source_jsonl_line": line,
            "company_name": t["company_name"],
            "original_table_title": t["table_title"],
            "repaired_table_title": " | ".join([r["table_title"]] + ([split_extra["table_title"]] if split_extra else [])),
            "rows_before": len(before_rows),
            "rows_after": len(r["rows"]) + (len(split_extra["rows"]) if split_extra else 0),
            "numeric_tokens_before": sum(before_tokens.values()),
            "numeric_tokens_after": sum(after_tokens.values()),
            "numeric_integrity": r["numeric_integrity"],
            "structure_annotations": len(r["structure_annotations"]) + (len(split_extra["structure_annotations"]) if split_extra else 0),
            "split": "是" if split_extra else "否",
            "pending_issues": len(r["pending_issues"]) + (len(split_extra["pending_issues"]) if split_extra else 0),
        })
        details[rid] = {
            "before_tokens": dict(before_tokens),
            "after_tokens": dict(after_tokens),
            "repaired": r,
            "split_extra": split_extra,
            "actions": r["repair_actions"],
            "pending": r["pending_issues"] + (split_extra["pending_issues"] if split_extra else []),
            "annotations": r["structure_annotations"] + (split_extra["structure_annotations"] if split_extra else []),
            "row_notes": r["row_notes"],
        }

    with open(OUT, "w", encoding="utf-8") as f:
        for r in repaired:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(CMP, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comparisons[0].keys()))
        w.writeheader()
        w.writerows(comparisons)

    stats = {
        "source_records": len(original),
        "repaired_records": len(repaired),
        "target_review_ids": list(TARGET.values()),
        "comparisons": comparisons,
        "details": details,
    }
    # details 含大对象，另存精简版供报告使用
    slim = copy.deepcopy(stats)
    for rid, d in slim["details"].items():
        d.pop("repaired", None)
        d.pop("split_extra", None)
        d.pop("before_tokens", None)
        d.pop("after_tokens", None)
    json.dump(slim, open(STATS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("source_records", len(original), "repaired_records", len(repaired))
    for c in comparisons:
        print(c["review_id"], "rows", c["rows_before"], "->", c["rows_after"],
              "tokens", c["numeric_tokens_before"], "->", c["numeric_tokens_after"],
              c["numeric_integrity"], "split", c["split"])
    print("OUT", os.path.relpath(OUT, BASE))
    print("CMP", os.path.relpath(CMP, BASE))


if __name__ == "__main__":
    main()
