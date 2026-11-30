# 第三阶段表格修复后剩余问题清单（只读审计）

- 审计时间：2026-11-26
- 项目路径：`D:\桌面\insurance-financial-rag`
- 审计性质：**严格只读**。未修改任何 JSONL、CSV、PDF 或已有报告；未运行修复脚本、未重新提取、未改变 `quality_status` / `review_status`；未开始切块、Embedding、FAISS、BM25 或 RAG 开发。
- 主要输入：
  - `data/processed/sample_tables_improved_repaired_v3.jsonl`（101 条）
  - `reports/stage3_table_repair_archive.md`
  - `reports/MR001_structure_review.md`
  - `reports/MR001_structure_repair_log.md`
  - `reports/cross_page_manual_review_results.md`、`cross_page_fix_todo.csv`
  - `reports/cross_page_repair_log.md`、`cross_page_repair_v2_log.md`、`cross_page_repair_v2_comparison.csv`、`cross_page_repair_quality_audit.md`
  - `reports/table_manual_review.csv`、`table_record_trace.csv`、`table_pdf_index.csv`、`table_manual_review_stats.csv`
- 结构化清单：`reports/stage3_remaining_issues.csv`（33 条，字段包括来源记录、涉及字段、问题性质、建议处理方式、是否阻碍切块）

---

## 一、总体统计

| 维度 | 数量 | 说明 |
|---|---:|---|
| 问题条目总数 | 33 | 见 `stage3_remaining_issues.csv` |
| 待人工确认事项 | 23 | 含 15 张待核验表、AIA 资产负债表、旧注记/文档口径清理等 |
| schema 规范问题 | 2 | MR-001 注释字段语义与 kind 词表未统一 |
| 结构错误（未解决） | 2 | MR-002 OCI 注释位置、MR-020 多级表头 |
| 结构错误（已修复） | 1 | MR-001 方案 B 修复确认 |
| 数据错误（已修复/已清零） | 5 | MR-003、MR-018 表头；MR-020 四行名称；MR-021 第二表表头与页码；其余跨页表无遗留数据错误 |
| 明确阻碍切块 | 17 | 15 张待人工核验表 + AIA 资产负债表 + MR-020 多级表头 |
| 条件性阻碍 | 4 | 依赖切块器是否按 `kind` / 结构注释 / 区间字段解释 |
| 不阻碍切块 | 12 | 文档清理或信息残缺，不影响数值与归属 |

说明：`stage3_table_repair_archive.md` 与 `cross_page_repair_quality_audit.md` 都是 v2 之前或修复当时的快照；本清单以 **v3 数据文件**为当前事实来源。MR-001 在归档报告中记为未完成，在 v3 中已按方案 B 修复。

---

## 二、MR-001：本轮修复确认与 schema 遗留

### 2.1 修复确认（ISS-001，已解决）

v3 第 2 行（`source_review_id=MR-001`，56 行，`numeric_integrity=PASS`，155/155）：

| 字段 | v3 当前值 | 结论 |
|---|---|---|
| `header` | `['', '附注八', '2025年12月31日', '2024年12月31日']` | 与 PDF 物理 187 页列头一致，「资产」不再冒充列头 |
| `structure_annotations` | 6 条 | 覆盖 187 页资产（行 0）、金融投资：（行 10，覆盖 10–13）、188 页负债及股东权益+负债（行 24）、189 页负债及股东权益+股东权益（行 45） |
| `repair_actions` | 原 2 条 + 本轮 5 条 | 历史记录保留，新增方案 B 说明 |
| `pending_issues` | 1 条已改写 | 已记录金融投资：经 PDF 核验为无金额层级标题 |
| `rows` | 56 行原样 | 未新增空金额行，未改科目/附注/金额 |

证据：`reports/MR001_structure_repair_log.md` 17 项检查全 PASS；本轮只读抽查再次确认六条注释无重复、schema 四键一致、行 14「长期股权投资」未被错误归入金融投资。

### 2.2 待统一的 schema 问题（ISS-006、ISS-007，待统一）

1. **`kind` 词表未统一**：`hierarchy_header` 是 MR-001 本轮首次使用；既有值还包括 `hierarchy_subtotal`（MR-007 带小计金额）、`section_header`、`continuation_header`、`section_number`，MR-002 另有 `section_headers_from_manual_review`。项目未见独立 schema 文档说明各值语义与适用场景。
2. **`row_index` 锚点语义未成文**：本轮按「标题之后第一条数据行」执行，并在 `note` 中显式说明；但已有注释并未统一声明该约定。
3. **覆盖区间与页码表达方式**：「金融投资：」覆盖行 10–13 仅写在 `note` 文本中，没有结构化 `covered_rows`；项目无 `page_number` 字段，PDF 物理页码写在 `note`。是否需要扩展 schema 需人工决定。
4. **历史报告口径未同步**：`stage3_table_repair_archive.md` 第三节第 1 项、`cross_page_manual_review_results.md` 第 34–35 行、`cross_page_fix_todo.csv` FIX-001/FIX-002 仍保留「资产作为表头」「金融投资未补回」的旧表述（ISS-015、ISS-016）。这些是文档口径问题，不构成数据错误。

**建议**：先人工定义 `kind` 枚举与 `row_index` 锚点规范；若切块器按 `kind` 分支或依赖结构化覆盖区间，则统一 schema 后再切块。历史报告保持只读，由新报告标注 superseded。

---

## 三、MR-002：OCI 结构注释位置（ISS-008、ISS-009）

- 来源：v3 第 3 行；`reports/cross_page_repair_quality_audit.md` MR-002；`cross_page_fix_todo.csv` FIX-013/FIX-014。
- 涉及字段：`structure_annotations[0].text`、`structure_annotations[0].row_index`、`row_notes['57']`、`rows[57]`。
- 问题性质：**结构错误（未解决）** + 待人工确认事项。
- 具体问题：
  1. 4 个 OCI 层级标题被合并为 1 条注释，统一锚定 `row_index=42`；PDF 物理 191 页显示其中「不能重分类进损益的其他综合收益」实际位于数据行 48 与 49 之间，其余三条位于行 42 之前。统一标注会造成层级归属偏差。
  2. 末尾空名称金额行 `["","","154,349","107,948"]` 已按人工要求保留并加注，但业务含义仍未确认；不得自行补科目名或删除。
- 数值层：146/146 token 一致，金额、附注与期间归属均通过 PDF 核对，未发现数据错误。
- 建议：人工按 PDF 逐条拆分并定位 OCI 标题；空名称行业务含义另行确认。若切块规则明确「结构注释不参与段落归属」，可带 WARNING 进入；结构感知切块前必须处理。

---

## 四、MR-008：每股收益附注号 49（ISS-010）

- 来源：v3 第 10 行；`cross_page_repair_quality_audit.md` MR-008；`cross_page_fix_todo.csv` FIX-024。
- 涉及字段：`structure_annotations[1].text`、`structure_annotations[1].note`。
- 问题性质：**待人工确认事项（信息残缺）**。
- 事实：PDF 物理 161 页原文为「八、每股收益 49」，当前注释文本为「八、每股收益」，未包含附注号 49；`row 49/50` 的基本/稀释每股收益数据与附注归属正确，行顺序与 PDF 一致。
- 是否阻碍切块：**否**。不影响金额行、列对应或期间口径，建议人工决定是否补入 49 以保持注释与 PDF 文字一致。

---

## 五、MR-020：多级表头与文档清理（ISS-011～ISS-013）

### 5.1 多级表头建模（ISS-011，结构错误，未解决）

- 来源：v3 第 37 行；`cross_page_repair_quality_audit.md` MR-020 A.3；PDF 物理 158–159 页视觉核对。
- 涉及字段：`header[8]`。
- 事实：PDF 中「其他全面收入」是覆盖「公平值準備金 / 外幣換算準備金 / 保險財務準備金 / 物業重估準備金」四列的组标题；当前 `header[8]='其他全面收入保險財務準備金'`，把组标题并入单列名。
- 更正状态：前两列表头顺序、4 行截短科目名、46 行 × 11 列金额均已在 v1/v2 修复并经 PDF 核对，数值层可信。
- 建议：人工决定多级表头建模方式；必要时把 `header[8]` 改回「保險財務準備金」，另用结构注释表达四列组标题。
- 是否阻碍切块：**是**。列头语义错误会影响切块时的列描述与检索命中。

### 5.2 过时注记与待办口径（ISS-012、ISS-013，文档清理）

- `pending_issues` 三条仍称行 28/行 26 未恢复全称、未做逐列人工确认；但 v2 已按 PDF 恢复四行，质量审计已完成逐格核对。
- `cross_page_fix_todo.csv` FIX-041 建议的行 28 名称与 PDF/v2 实际名称不同（人工写「按公平值計入其他全面收入的金融資產的公平值收益/（虧損）」，PDF 为「現金流量對沖－計入其他全面收入的公平值收益/（虧損）」）；`pending_issues` 所谓「未给出确切完整名称」不成立。
- 建议：清理 `pending_issues`，并人工确认历史待办以 PDF 为准；不改任何数据行或金额。是否阻碍切块：**否**。

---

## 六、MR-021：拆表结果与过期 pending（ISS-005、ISS-014）

- 已修复并确认（ISS-005）：第一表（v3 第 38 行，35 行）保留期间表头与页码 `[160,161]`；第二表（v3 第 39 行，3 行）表头已改为时点口径 `['','附註','於2025年12月31日','於2024年12月31日']`，页码改为 `[161]`；35+3=38 行守恒，金额无错配。
- 仍需清理（ISS-014）：第二表 `pending_issues` 仍写「两表页码来源均沿用原记录 160/161；未能从原始记录确定各表精确页码」，与已修正的 `[161]` 冲突。v2 日志第 44 行已提示该注记过时。
- 建议：仅清理过时注记；不改表头、页码或数据。是否阻碍切块：**否**；但切块规则必须把第二表作为时点余额表处理。

---

## 七、其余跨页表（ISS-018）

未发现遗留数据错误：

| review_id | v3 行 | 状态 | 说明 |
|---|---:|---|---|
| MR-003 | 4 | 无未解决数据错误 | 表头已在 v2 修正；三段活动标题位置经 PDF 确认；「六、」编号处理正确 |
| MR-007 | 9 | 六项全 PASS | 「金融投资：」带小计金额并保留；续页标题位置正确 |
| MR-015 | 29 | 六项全 PASS | 人民币千元单位正确；股本 42 拆分正确；三项总额与 PDF 一致 |
| MR-018 | 32 | 无未解决数据错误 | 表头已在 v2 修正；三段标题位置经 PDF 确认；附注 44(a)/39/39/44(b) 拆分正确 |
| MR-021（两片） | 38/39 | 无未解决数据错误 | 拆表边界、行数守恒、金额归属均已确认；仅过时注记待清理 |

结论：这些表可进入后续切块；MR-021 第二表须按时点余额口径切块。

---

## 八、其他 15 张待人工复核表格（ISS-019～ISS-033）

来源：`reports/table_manual_review.csv`（24 条中除 9 张跨页表外的 15 条）+ `v3` 对应记录。全部为 `quality_status=通过`、`review_status=待人工核验`，且 v3 中无 `source_review_id`，未在本轮人工复核范围，不得标为通过。

| review_id | 公司 / 表格 | PDF 页 | v3 行 | 行数 | 自动重点提示 | 是否需继续核验 |
|---|---|---:|---:|---:|---|---|
| MR-004 | 中国平安 公司资产负债表 | 196 | 5 | 32 | 附注编号和金额混排；括号负数 | 是 |
| MR-005 | 中国平安 公司利润表 | 197 | 6 | 25 | 附注编号和金额混排；括号负数 | 是 |
| MR-006 | 中国平安 公司现金流量表 | 199 | 7 | 32 | 附注编号和金额混排；括号负数 | 是 |
| MR-009 | 中国太保 现金流量表 | 163 | 11 | 40 | 负数或括号金额 | 是 |
| MR-010 | 中国太保 公司资产负债表 | 164 | 12 | 32 | 未触发自动重点标记，仍需核对数值 | 是 |
| MR-011 | 中国太保 公司利润表 | 165 | 13 | 30 | 附注编号和金额混排；括号负数 | 是 |
| MR-012 | 中国太保 公司现金流量表 | 167 | 14 | 28 | 附注编号和金额混排；括号负数 | 是 |
| MR-013 | 中国再保险 利润表 | 152 | 27 | 24 | 负数或括号金额 | 是 |
| MR-014 | 中国再保险 综合收益表 | 153 | 28 | 14 | 负数或括号金额 | 是 |
| MR-016 | 中国再保险 权益变动表 | 157 | 30 | 13 | 数值列空表头；列数不一致；括号负数 | 是 |
| MR-017 | 中国再保险 权益变动表 | 158 | 31 | 12 | 数值列空表头；列数不一致；括号负数 | 是 |
| MR-019 | 友邦保险 利润表 | 154 | 34 | 27 | 负数或括号金额；注意编号冲突见下 | 是 |
| MR-022 | 友邦保险 利润表 | 197 | 40 | 16 | 附注编号与金额混排；空表头；列数不一致 | 是 |
| MR-023 | 友邦保险 利润表 | 200 | 41 | 16 | 附注编号与金额混排；空表头；括号负数 | 是 |
| MR-024 | 友邦保险 利润表 | 202 | 42 | 23 | 附注编号与金额混排；括号负数 | 是 |

MR-019 编号冲突：项目中的 MR-019 是友邦利润表（PDF 154 页），用户所称「MR-019 友邦资产负债表」与项目记录不符；本次未分配 MR-025，也未改变任何编号。

---

## 九、AIA 资产负债表 pp.156–157（ISS-017）

- 来源：v3 第 36 行，`company_name=友邦保险`、`table_title=资产负债表/财务状况表`、`page_numbers=[156,157]`。
- 当前状态：`quality_status=待人工检查`，无 `source_review_id`，不在 9 张已复核跨页表范围内。
- 处理边界：**保持未复核**；不得标为通过，不得擅自分配 MR-025。MR-019 编号冲突仍待人工确认（见 `cross_page_review_mapping_audit.md`）。
- 是否阻碍切块：**是**。在人工复核完成前不得纳入切块与索引范围。

---

## 十、状态边界与下一阶段前置条件

1. 本审计未把任何未核验事项标记为通过；15 张表与 AIA 资产负债表状态均保持原样。
2. 未修改任何 `quality_status` / `review_status`；v3 中仍无 `review_status` 字段。
3. 数值层：9 张跨页表已无明确错误；MR-001 v3 修复后金额与 v2 逐格一致（155/155）。
4. **可进入切块**：MR-007、MR-015；MR-003、MR-018、MR-021（第二表按时点）、MR-001（按方案 B 注释语义）可在规则声明后进入。
5. **需先处理**：MR-020 多级表头（阻碍）；MR-002 OCI 逐条定位（条件性）；schema 词表与锚点约定（条件性）；MR-008 附注 49、MR-020/MR-021 过时注记、历史文档口径（不阻碍但应清理）。
6. **不得进入**：15 张待人工核验表、AIA 资产负债表 pp.156–157。
7. 本报告不构成切块、Embedding、FAISS、BM25 或 RAG 开发授权；等待人工确认。

---

## 附：只读证明与关键哈希

| 文件 | SHA256（前 16 位） |
|---|---|
| `data/processed/sample_tables_improved_repaired_v3.jsonl` | 8ef8bf63c6472329c |
| `reports/stage3_table_repair_archive.md` | 1cdd82ad748b8975 |
| `reports/MR001_structure_review.md` | 548c8ee245874bc7 |
| `reports/MR001_structure_repair_log.md` | d638065a21d71b32 |
| `reports/cross_page_repair_quality_audit.md` | 49b4bf3728d4bef1 |
| `reports/cross_page_manual_review_results.md` | b4a6e4964e82add9 |
| `reports/cross_page_fix_todo.csv` | 4e45abadff226a7d |
| `reports/table_manual_review.csv` | 570a91d47d356268 |

审计前后对项目全部 51 个已有文件计算 SHA256 并比对，零修改、零删除、零覆盖；仅新增本报告、`stage3_remaining_issues.csv` 与 `stage3_final_status_report.md`。
