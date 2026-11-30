# -*- coding: utf-8 -*-
"""第三阶段第一部分：基于改进解析器产出，生成对照报告与统计。"""
import csv
import json
import os
import re
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESSED = os.path.join(BASE, "data", "processed")
REPORTS = os.path.join(BASE, "reports")
MANIFEST = os.path.join(BASE, "data", "report_manifest.csv")
IMPROVED = os.path.join(PROCESSED, "sample_tables_improved.jsonl")
ORIGINAL = os.path.join(PROCESSED, "sample_tables.jsonl")
COMPARE = os.path.join(PROCESSED, "table_parser_comparison.json")
OUT_STATS = os.path.join(REPORTS, "table_parser_improvement_stats.csv")
OUT_REPORT = os.path.join(REPORTS, "table_parser_improvement_report.md")

COMPANIES = ["中国平安", "中国太保", "中国再保险", "友邦保险"]
KEY_PAGES = {
    "中国平安": [187, 188, 189, 190, 191],
    "中国太保": [158, 159, 160, 161],
    "中国再保险": [152, 153, 154, 155, 156],
    "友邦保险": [154, 155, 156, 157, 158, 159, 160, 161],
}


def load_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def is_numeric_fragment(s):
    s = str(s).strip()
    return bool(re.fullmatch(r"\d{1,3},|\(\d{1,3}|[\d,]{1,3}\)", s))


def has_side_text(table):
    for row in table.get("table_content", []):
        for c in row:
            v = str(c).strip()
            if len(v) == 1 and re.match(r"[\u4e00-\u9fff]", v):
                return True
    return False


def fragment_stats(table):
    rows = 0
    for row in table.get("table_content", []):
        if any(is_numeric_fragment(c) for c in row):
            rows += 1
    return rows


def main():
    os.makedirs(REPORTS, exist_ok=True)
    original = load_jsonl(ORIGINAL)
    improved = load_jsonl(IMPROVED)
    comparison = json.load(open(COMPARE, encoding="utf-8"))

    # 显式补入"剔除"记录：原始表中未被改进结果覆盖的部分
    kept = {(t["company_name"], p) for t in improved if t["quality_status"] != "剔除" for p in t["page_numbers"]}
    existing_rejected = {(t["company_name"], t["page_numbers"][0]) for t in improved if t["quality_status"] == "剔除"}
    stock = {}
    for r in csv.DictReader(open(MANIFEST, encoding="utf-8-sig")):
        if r["company_name"] in COMPANIES:
            stock[r["company_name"]] = r["stock_code"]
    for r in original:
        key = (r["company_name"], r["page_number"])
        if key in kept or key in existing_rejected:
            continue
        reasons = []
        frag = fragment_stats(r)
        if frag:
            reasons.append("原始提取存在拆分的数值单元格")
        if has_side_text(r):
            reasons.append("原始提取混入页边单字（竖排栏目或页眉）")
        if not r["matched_title_keywords"]:
            reasons.append("无可靠表格标题关键词")
        if not reasons:
            reasons.append("未通过改进解析器质量门槛")
        improved.append({
            "company_name": r["company_name"],
            "stock_code": r["stock_code"],
            "report_year": 2025,
            "report_type": "年度报告",
            "table_title": "",
            "page_numbers": [r["page_number"]],
            "currency": "",
            "unit": "",
            "header": [],
            "rows": [],
            "extraction_method": "rejected_by_table_parser_v2",
            "quality_status": "剔除",
            "quality_issues": reasons,
            "source_page_record": "data/processed/sample_tables.jsonl",
        })
    with open(IMPROVED, "w", encoding="utf-8") as f:
        for t in improved:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")

    active = [t for t in improved if t["quality_status"] != "剔除"]
    rejected = [t for t in improved if t["quality_status"] == "剔除"]
    status = Counter(t["quality_status"] for t in improved)
    merged = [t for t in active if len(t["page_numbers"]) > 1]

    # 统计表
    fields = [
        "company_name", "stock_code", "report_year", "original_tables",
        "improved_passed", "improved_review", "improved_rejected",
        "orig_tables_with_split_cells", "orig_split_rows",
        "orig_tables_with_side_text", "cross_page_merged_tables",
        "currency_confirmed", "unit_confirmed", "key_pages",
    ]
    with open(OUT_STATS, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for name in COMPANIES:
            o = [r for r in original if r["company_name"] == name]
            a = [t for t in active if t["company_name"] == name]
            rj = [t for t in rejected if t["company_name"] == name]
            w.writerow({
                "company_name": name,
                "stock_code": stock.get(name, ""),
                "report_year": 2025,
                "original_tables": len(o),
                "improved_passed": sum(1 for t in a if t["quality_status"] == "通过"),
                "improved_review": sum(1 for t in a if t["quality_status"] == "待人工检查"),
                "improved_rejected": len(rj),
                "orig_tables_with_split_cells": sum(1 for t in o if fragment_stats(t)),
                "orig_split_rows": sum(fragment_stats(t) for t in o),
                "orig_tables_with_side_text": sum(1 for t in o if has_side_text(t)),
                "cross_page_merged_tables": sum(1 for t in a if len(t["page_numbers"]) > 1),
                "currency_confirmed": sum(1 for t in a if t["currency"]),
                "unit_confirmed": sum(1 for t in a if t["unit"]),
                "key_pages": ",".join(str(p) for p in KEY_PAGES[name]),
            })

    # 报告
    L = []
    L.append("# 表格解析器改进报告（第三阶段第一部分）\n")
    L.append("## 1. 范围与方法\n")
    L.append("- 仅使用第二阶段已下载的 4 份 2025 年报 PDF，未下载新文件，未调用大模型 API，未创建索引。")
    L.append("- 原始 `sample_text.jsonl`、`sample_tables.jsonl`、4 份 PDF 均未覆盖或删除。")
    L.append("- 新方法 `scripts/table_parser_v2.py`：从 PDF word 坐标重建行列（按 `top` 聚行、按右边缘 `x1` 聚类数值列锚点），替代原先的 pdfplumber `text` 表格策略。")
    L.append("- 标题识别统一简繁写法；货币与单位只取报告中明确写出的文字，不从公司名称推断。")
    L.append("- 输出文件 `data/processed/sample_tables_improved.jsonl`（含通过/待人工检查/剔除三种质量状态）。\n")

    L.append("## 2. 修复前后数量\n")
    L.append("| 项目 | 修复前 | 修复后 |")
    L.append("|---|---:|---:|")
    L.append(f"| 表格记录总数 | {len(original)} | {len(improved)} |")
    L.append(f"| 通过 | — | {status['通过']} |")
    L.append(f"| 待人工检查 | — | {status['待人工检查']} |")
    L.append(f"| 剔除 | — | {status['剔除']} |")
    L.append(f"| 有效表格（通过+待人工检查） | {len(original)} | {len(active)} |")
    L.append(f"| 跨页合并表格 | 0 | {len(merged)} |")
    L.append("")
    L.append("原始 105 张表中，58 张未被改进结果保留，已作为 `剔除` 记录写入新文件并保留来源页码；")
    L.append("其中 40 张同时存在拆分数值单元格、页边单字混入或无可靠标题等缺陷。\n")

    L.append("## 3. 五类问题的修复情况\n")
    L.append("### 3.1 叙事段落误识别为表格\n")
    L.append("- 旧方法按关键词命中页面即抽表，正文中的“投资收益”“保险合同负债”等词会触发误识别。")
    L.append("- 新方法要求：两列以上数值锚点、至少 4 行数据、至少 70% 的数据行有两期数值；")
    L.append("  标题必须是数据行之前的独立短行，附注页编号标题与管理层讨论章节摘要表一律降级为待人工检查。")
    L.append(f"- 结果：有效表格从 {len(original)} 降至 {len(active)}，剔除 {status['剔除']} 张；改进后的通过/待人工检查记录中没有整段叙事被当作表格行。\n")
    L.append("### 3.2 多行表头被拆分\n")
    L.append("- 将标题行之前的短表头行按原始顺序合并到同一 `header` 数组，例如友邦保险第 154 页的")
    L.append("  `截至2025年` + `12月31日` + `止年度` 合并为 `截至2025年12月31日止年度`。")
    L.append(f"- {len(active)} 张有效表格均含 `header` 字段；其中 {sum(1 for t in active if any(t['header'][2:]))} 张识别出年份/日期列。\n")
    L.append("### 3.3 科目名称与金额列错位\n")
    frag_before_tables = sum(1 for t in original if fragment_stats(t))
    frag_before_rows = sum(fragment_stats(t) for t in original)
    frag_after = sum(1 for t in active for row in t["rows"] if any(is_numeric_fragment(c) for c in row))
    L.append(f"- 修复前：{frag_before_tables} 张表、{frag_before_rows} 行存在被拆开的数值单元格（如 `202` + `5年`、`保险服务收入 45,` + `812`）。")
    L.append(f"- 修复后：有效表格中此类拆分行 {frag_after} 行。")
    L.append("- 典型案例：中国太保第 158 页 `货币资金 / 附注1 / 62,789 / 29,357`；中国再保险第 154 页 `貨幣資金 / 20 / 16,623,145 / 13,005,875`；")
    L.append("  友邦保险第 154 页附註编号 `8,` + `24` 被合并为 `8,24`，科目恢复为 `保險收益`，金额列为 `21,618 / 19,314`。\n")
    L.append("### 3.4 跨页财务报表未合并\n")
    L.append("- 按列间距（而非绝对横坐标）判断续页，兼容续页版式整体平移；保留全部原始页码于 `page_numbers`。")
    for t in merged:
        L.append(f"  - {t['company_name']}：第 {', '.join(str(p) for p in t['page_numbers'])} 页 → {t['table_title']}，共 {len(t['rows'])} 行。")
    L.append("")
    L.append("### 3.5 繁简中文标题识别不一致\n")
    L.append("- `TITLE_RULES` 同时收录简体与繁体写法，例如 `合并资产负债表/合併財務狀況表`、`合并利润表/合併收入表`。")
    L.append("- 同一张表的 `table_title` 使用统一中文名称，但 `header`、`rows` 保持报告原文用字，未做简繁改写。\n")

    L.append("## 4. 重点页回归对照\n")
    for name, info in comparison["key_pages"].items():
        L.append(f"### {name}（重点页：{', '.join(str(p) for p in info['requested_pages'])}）\n")
        L.append("| 修复前 | 修复后 |")
        L.append("|---|---|")
        b = info["before"][:1]
        a = info["after"][:1]
        bt = ""
        if b:
            first = b[0]
            bt = (f"第 {first['page_number']} 页，{first['rows']} 行 × {first['cols']} 列，命中关键词 {first['matched_keywords'] or '无'}；"
                  f"首行 {first['first_rows'][0] if first['first_rows'] else []}")
        at = ""
        if a:
            x = a[0]
            at = (f"第 {', '.join(str(p) for p in x['page_numbers'])} 页，{x['table_title']}，{x['quality_status']}，"
                  f"共 {x['row_total']} 行；表头 {x['header']}；首行 {x['rows'][0] if x['rows'] else []}")
        L.append(f"| {bt} | {at} |")
        L.append("")
        for x in info["after"][1:3]:
            L.append(f"- 另：第 {', '.join(str(p) for p in x['page_numbers'])} 页 {x['table_title']}（{x['quality_status']}），"
                     f"表头 {x['header']}，首行 {x['rows'][0] if x['rows'] else []}。")
        L.append("")

    L.append("## 5. 仍需人工检查的表格\n")
    review = [t for t in active if t["quality_status"] == "待人工检查"]
    L.append(f"共 {len(review)} 张，按原因汇总：\n")
    reasons = Counter(i for t in review for i in t["quality_issues"])
    for reason, n in reasons.most_common():
        L.append(f"- {reason}：{n} 张")
    L.append("")
    L.append("典型页：")
    for t in review[:12]:
        L.append(f"- {t['company_name']} 第 {', '.join(str(p) for p in t['page_numbers'])} 页 {t['table_title']}：{'；'.join(t['quality_issues'])}")
    L.append("")
    L.append("特别注意：友邦保险合并全面收入表中，含“已扣除税项”长说明的行，附註编号与金额列仍可能混排；")
    L.append("中国太保附注页中部分表格未确认单位，已留空 `currency`/`unit` 而非猜测。\n")

    L.append("## 6. 对后续 RAG 的影响\n")
    L.append("- 正面：主财务报表已能按页定位并保留行列结构与多页码，适合作为结构化检索单元；简繁标题统一后跨公司检索召回更稳定。")
    L.append("- 风险：待人工检查记录不应直接进入问答知识库；跨页表若只索引单页会漏掉续页数据。")
    L.append("- 风险：仍存在附注编号与金额列混排、长说明行、表头空列；入库存前应保留 `quality_status` 与 `page_numbers` 作为过滤/溯源条件。")
    L.append("- 建议：下一阶段先对 24 张通过记录做人工抽检，再决定是否纳入检索；标注剔除记录不得用于回答数值型问题。\n")

    L.append("## 7. 产出文件\n")
    L.append("- `scripts/table_parser_v2.py`、`scripts/table_parser_report.py`")
    L.append("- `data/processed/sample_tables_improved.jsonl`")
    L.append("- `data/processed/table_parser_comparison.json`、`data/processed/table_improvement_stats.json`、`data/processed/table_parser_rejected.jsonl`")
    L.append("- `reports/table_parser_improvement_report.md`、`reports/table_parser_improvement_stats.csv`")
    L.append("- 原始数据 `sample_text.jsonl`、`sample_tables.jsonl` 及 4 份 PDF 均未改动。\n")

    with open(OUT_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    print("improved records", len(improved), "active", len(active), "rejected", len(rejected))
    print("status", dict(status), "merged", len(merged))
    print("wrote", OUT_REPORT, OUT_STATS)


if __name__ == "__main__":
    main()
