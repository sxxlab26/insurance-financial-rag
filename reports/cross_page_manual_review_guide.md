# 跨页财务报表人工核验指南

## 说明

- 数据来源：`data/processed/sample_tables_improved.jsonl`，按指定 review_id 筛选跨页表；review_id 与 PDF 文件名来自现有核验记录 `reports/table_manual_review.csv` 与 `reports/table_pdf_index.csv`（均为现有字段，非编造）。
- 字段映射：`page_numbers` → `pdf_page_numbers`，`header` → `headers`；其余字段原样保留。`rows` 与 `headers` 为原始内容的深拷贝，未修改任何表格数据。
- `quality_status` 原样保留，未新增或修改任何核验状态；本文件不产生人工核验结论。
- 下方“核验重点”来自现有核验记录的 `review_notes` 与改进记录的 `quality_issues`，均为**自动规则标记，仅供人工核验参考，不代表人工确认**。
- 页码均为 **PDF 页码**，未推断报告印刷页码（二者可能不同）。
- 关于 `improved_record` 编号：现有核验清单中的 IMP 编号因历史生成脚本的索引偏移，比 JSONL 实际行号大 1，因此按编号直接取行会错位；本次导出**不依赖该编号**，而是按「公司名称 + PDF 页码 + 表格标题」精确匹配，9 条均唯一命中，编号偏移不影响匹配结果。

## 匹配情况

| review_id | improved_record 标注 | 编号一致性校验 | PDF 页数 | quality_status |
|---|---|---|---|---|
| MR-001 | IMP-003 | 编号偏移（以精确匹配为准） | 3 | 通过 |
| MR-002 | IMP-004 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-003 | IMP-005 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-007 | IMP-010 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-008 | IMP-011 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-015 | IMP-030 | 编号偏移（以精确匹配为准） | 3 | 通过 |
| MR-018 | IMP-033 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-020 | IMP-038 | 编号偏移（以精确匹配为准） | 2 | 通过 |
| MR-021 | IMP-039 | 编号偏移（以精确匹配为准） | 2 | 通过 |

全部 9 个 review_id 均精确匹配到唯一改进记录，无无法匹配项。

## 逐表核验材料

### MR-001

- 公司名称：中国平安
- 报告年度：2025
- 表格标题：资产负债表/财务状况表
- PDF 文件名：中国平安_2025_annual.pdf
- PDF 页码：187、188、189（共 3 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 百万元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性；无独立标题的续页，按上一页列结构继承

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-001` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-002

- 公司名称：中国平安
- 报告年度：2025
- 表格标题：利润表/收入表
- PDF 文件名：中国平安_2025_annual.pdf
- PDF 页码：190、191（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 百万元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性；存在无科目名称的数值行；无独立标题的续页，按上一页列结构继承

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-002` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-003

- 公司名称：中国平安
- 报告年度：2025
- 表格标题：现金流量表
- PDF 文件名：中国平安_2025_annual.pdf
- PDF 页码：194、195（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 百万元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性；无独立标题的续页，按上一页列结构继承

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-003` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-007

- 公司名称：中国太保
- 报告年度：2025
- 表格标题：资产负债表/财务状况表
- PDF 文件名：中国太保_2025_annual.pdf
- PDF 页码：158、159（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 百万元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-007` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-008

- 公司名称：中国太保
- 报告年度：2025
- 表格标题：利润表/收入表
- PDF 文件名：中国太保_2025_annual.pdf
- PDF 页码：160、161（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 百万元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-008` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-015

- 公司名称：中国再保险
- 报告年度：2025
- 表格标题：资产负债表/财务状况表
- PDF 文件名：中国再保险_2025_annual.pdf
- PDF 页码：154、155、156（共 3 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 千元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-015` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-018

- 公司名称：中国再保险
- 报告年度：2025
- 表格标题：现金流量表
- PDF 文件名：中国再保险_2025_annual.pdf
- PDF 页码：159、160（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：人民币 / 千元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-018` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-020

- 公司名称：友邦保险
- 报告年度：2025
- 表格标题：权益变动表
- PDF 文件名：友邦保险_2025_annual.pdf
- PDF 页码：158、159（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：美元 / 百万美元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：附註编号和金额混排；负数或括号金额；跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-020` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。

### MR-021

- 公司名称：友邦保险
- 报告年度：2025
- 表格标题：现金流量表
- PDF 文件名：友邦保险_2025_annual.pdf
- PDF 页码：160、161（共 2 页，PDF 页码非印刷页码）
- 币种 / 单位：美元 / 百万美元
- quality_status（原样，未经人工确认）：通过
- 核验重点（自动标记，非人工结论）：负数或括号金额；跨页合并后表头与数据连续性

完整行列数据见 `reports/cross_page_manual_review.jsonl` 中 review_id = `MR-021` 的记录（`headers` / `rows` 字段，内容与改进版 JSONL 一致）。
