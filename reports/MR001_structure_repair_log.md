# MR-001 中国平安资产负债表结构修复执行日志

- 执行时间：2026-11-26 21:46:51
- 修复方案：方案 B（表头恢复 + 结构注释表达分段/层级标题，不新增数据行）
- 依据报告：`reports/MR001_structure_review.md`
- PDF 底稿：`data/raw/中国平安_2025_annual.pdf`，物理页 187–189（印刷页 183–185）
- 输入：`data/processed/sample_tables_improved_repaired_v2.jsonl`
- 输出：`data/processed/sample_tables_improved_repaired_v3.jsonl`

## 一、文件与哈希

| 项目 | 路径 | SHA256 |
|---|---|---|
| 输入 v2 | `data/processed/sample_tables_improved_repaired_v2.jsonl` | `ec0f6d7f1a27199bc08eea32210431aca3e4c2a88e2c2014c660527b49003d1d` |
| 输出 v3 | `data/processed/sample_tables_improved_repaired_v3.jsonl` | `8ef8bf63c6472329c0825e0888343c85912bd56bf483ad297d8ee8a1883b77f2` |
| PDF 底稿 | `data/raw/中国平安_2025_annual.pdf` | `860c455bbad9be59d3d1bf64bf683733feb79157212532df44b91d49a0b03c2a` |
| 依据报告 | `reports/MR001_structure_review.md` | `548c8ee245874bc78503fab11cf262865ea7d588d4ea4c1a5e05ac06d4ab16f1` |

## 二、修复前后字段对照

| 字段 | 修复前 | 修复后 |
|---|---|---|
| `header` | `['资产', '附注八', '2025年12月31日', '2024年12月31日']` | `['', '附注八', '2025年12月31日', '2024年12月31日']` |
| `structure_annotations` | 1 条（行 24 续页标题，未注明页码） | 6 条（修正 1 条、新增 5 条，逐条注明 PDF 物理页码与锚点含义） |
| `repair_actions` | 2 条历史记录 | 2 条历史记录原样保留 + 5 条本轮记录 |
| `pending_issues` | 1 条：「金融投资…无法补回，疑似针对其他记录」 | 1 条：「经 PDF 物理页187核验，金融投资：确为独立层级标题，无附注及金额；已通过 structure_annotations 记录，下属数据行索引10–13，未新增数据行。」 |
| `row_notes` | `{}` | `{}`（未修改） |
| `rows`（56 行） | 原样 | 原样（逐格一致） |

### 新增及调整的 `structure_annotations`

| 状态 | PDF 物理页 | row_index | kind | text | note |
|---|---:|---:|---|---|---|
| 新增 | 187 | 0 | `section_header` | 资产 | PDF 物理页 187；列头行下方的表内分段标题，非列头；覆盖行 0–23（资产部分）；未插入数据行 |
| 新增 | 187 | 10 | `hierarchy_header` | 金融投资： | PDF 物理页 187；独立层级标题，无附注、无金额、无小计；下属数据行索引 10–13（附註 9–12）；行 14 长期股权投资不属其下；未插入数据行 |
| 修正原记录 | 188 | 24 | `continuation_header` | 负债及股东权益 | PDF 物理页 188；续页主分段标题，锚点为首条数据行（行 24）；原 JSONL 无独立标题行，以结构注释保留，未插入数据行（原 FIX-003；本轮依 PDF 补明物理页码与锚点含义） |
| 新增 | 188 | 24 | `section_header` | 负债 | PDF 物理页 188；列头下方次级分段标题，位于“负债及股东权益”之后、首条数据行（行 24）之前；未插入数据行 |
| 新增 | 189 | 45 | `continuation_header` | 负债及股东权益 | PDF 物理页 189；续页主分段标题，锚点为首条数据行（行 45）；原 JSONL 无独立标题行，以结构注释保留，未插入数据行 |
| 新增 | 189 | 45 | `section_header` | 股东权益 | PDF 物理页 189；列头下方次级分段标题，位于“负债及股东权益”之后、首条数据行（行 45）之前；未插入数据行 |

锚点约定：`row_index` 指向标题之后的第一条数据行；覆盖区间与标题性质记录在 `note` 中。

## 三、PDF 依据

- 物理页 187：真正列头行第一列为空；「资产」位于列头下方、数据行上方，粗体独立成行，为分段标题。
- 物理页 187：「金融投资：」y≈344 独立成行，该 y 带只有此一词，无附注、无金额、无小计；下方行 10–13 缩进，行 14「长期股权投资」回到标题同级。
- 物理页 188：列头下方依次为「负债及股东权益」「负债」，首条数据行「短期借款」为行 24。
- 物理页 189：列头下方依次为「负债及股东权益」「股东权益」，首条数据行「股本」为行 45。

## 四、数值完整性检查

- `rows` 56 行全字段与 v2 完全一致：True。
- 金额列逐格比对：PASS（未移动任何金额，未改变括号、正负号或期间归属）。
- 数值 token 多重集一致：True。
- 数值 token 计数重算：155；记录字段 `155/155`。
- `numeric_integrity=PASS` 保持不变。

## 五、验证结果（17 项，覆盖任务要求的 12 项）

| # | 检查项 | 结果 | 说明 |
|---:|---|---|---|
| 1 | 1. v3 JSONL 全部记录可正常解析 | PASS | — |
| 2 | 2. 总记录数仍为 101 条 | PASS | 实际 101 |
| 3 | MR-001 唯一命中 | PASS | — |
| 4 | 3. MR-001 仍为 56 行 | PASS | 实际 56 |
| 5 | 4. MR-001 header 与 PDF 列头一致 | PASS | ["", "附注八", "2025年12月31日", "2024年12月31日"] |
| 6 | 5a. 六条结构注释齐全且无重复 | PASS | — |
| 7 | 5b. 每条注释均按现有 schema 记录 PDF 物理页码 | PASS | — |
| 8 | 5c. 188 页“负债及股东权益”仅保留一条（已修正未重复） | PASS | — |
| 9 | 6. “金融投资：”仅覆盖行 10–13 | PASS | — |
| 10 | 7. 行 14“长期股权投资”不属“金融投资” | PASS | — |
| 11 | 8. 所有金额/科目/附注与 v2 逐格一致 | PASS | — |
| 12 | 9a. 数值 token 多重集一致 | PASS | — |
| 13 | 9b. 数值 token 计数仍为 155/155 | PASS | 重算 155 |
| 14 | 10. 状态/数值/追溯字段及 rows、row_notes 未改变 | PASS | — |
| 15 | 11. 其他 100 条记录与 v2 逐字段完全一致 | PASS | — |
| 16 | 目标记录仅四个指定字段发生变化 | PASS | 意外路径: [] |
| 17 | 12. v2 文件 SHA256 与修复前记录一致 | PASS | ec0f6d7f1a27199bc08eea32210431aca3e4c2a88e2c2014c660527b49003d1d |

## 六、目标记录实际发生变化的字段路径

```
/header[0]
/pending_issues[0]
/repair_actions[2]
/repair_actions[3]
/repair_actions[4]
/repair_actions[5]
/repair_actions[6]
/structure_annotations[0]/kind
/structure_annotations[0]/note
/structure_annotations[0]/row_index
/structure_annotations[0]/text
/structure_annotations[1]
/structure_annotations[2]
/structure_annotations[3]
/structure_annotations[4]
/structure_annotations[5]
```

## 七、本次没有修改的字段清单

- `rows` 全部 56 行（科目名称、附注号、金额、括号、正负号）
- `numeric_integrity`、`numeric_token_count_before`、`numeric_token_count_after`
- `quality_status`、`quality_issues`（未标记人工复核通过）
- `row_notes`
- 全部来源追溯字段：`source_review_id`、`source_jsonl_line`、`source_pdf_file_name`、`source_pdf_page_numbers`、`original_table_title`
- 报告身份字段：`company_name`、`stock_code`、`report_year`、`report_type`、`table_title`、`canonical_title`、`page_numbers`、`currency`、`unit`、`extraction_method`、`table_index`
- 其他 100 条非 MR-001 记录全部字段
- 原始 JSONL、第一轮修复版、第二轮修复版 JSONL、4 份原始 PDF、人工复核 CSV 与全部既有报告

## 八、未能确定的 schema 问题（如实登记）

1. 项目未见独立的 schema 文档；按现存 14 条注释的实际约定，仅使用 `row_index` / `kind` / `text` / `note` 四键，未新增 `page_number` 字段，PDF 物理页码写入 `note`。
2. `kind='hierarchy_header'` 为本轮按任务指定值首次使用；既有注释中有 `hierarchy_subtotal`（用于带金额的太保 MR-007），本表无小计金额，故不沿用该值。是否需要统一命名规范待人工确认。
3. `row_index` 机器语义（锚定标题后首条数据行）在已有注释中未成文；本轮按任务要求与该约定执行，并在 `note` 中显式说明。
4. 「金融投资：」覆盖行 10–13 的区间以文本写在 `note` 中，没有结构化的 `covered_rows` 字段；是否扩展 schema 需人工决定。
5. 行 10–13 的层级归属未在 `row_notes` 中重复表达；本次按“优先通过 structure_annotations 表达”执行。

## 九、执行边界

本轮仅执行 MR-001 结构修复。未开始其他表格修复、全量切块、Embedding、FAISS、BM25、RAG 检索或 Streamlit 开发。等待人工确认后再进入后续阶段。
