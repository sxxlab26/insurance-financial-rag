# 跨页表人工复核记录映射核查报告（只读）

核查时间：2026-11-26
核查范围：`D:\桌面\insurance-financial-rag`
核查性质：**只读核查**。本次仅新增本报告，未修改任何原始数据、表格内容、质量状态、复核状态或编号。

## 0. 核查方法与路径说明

- 全部结论均**重新读取 `data/processed/sample_tables_improved.jsonl` 并计算得出**，未直接引用既有报告中的统计数字。
- 跨页表判定标准：`page_numbers` 数组长度 ≥ 2。
- review_id 与各表的对应关系通过「公司名称 + 表格标题 + PDF 页码」三字段交叉验证，不依据 ID 或编号推断。
- 路径差异说明：任务中列出的 `data/processed/cross_page_manual_review.jsonl` 在项目中**不存在**；实际文件为 `reports/cross_page_manual_review.jsonl`（9 条，与本次核查相关）。本报告以实际路径为准。

## 1. 十张跨页表完整清单（重新统计结果）

从 `sample_tables_improved.jsonl`（共 100 条）重新统计，**页码数 ≥2 的跨页表共 10 张**，与既有说法一致。

| JSONL 行号 | 公司 | 年度 | 报告类型 | PDF 页码 | 表格标题 | quality_status | review_id | review_status |
|---:|---|---|---|---|---|---|---|---|
| 2 | 中国平安 | 2025 | 年度报告 | 187,188,189 | 资产负债表/财务状况表 | 通过 | MR-001 | 待人工核验 |
| 3 | 中国平安 | 2025 | 年度报告 | 190,191 | 利润表/收入表 | 通过 | MR-002 | 待人工核验 |
| 4 | 中国平安 | 2025 | 年度报告 | 194,195 | 现金流量表 | 通过 | MR-003 | 待人工核验 |
| 9 | 中国太保 | 2025 | 年度报告 | 158,159 | 资产负债表/财务状况表 | 通过 | MR-007 | 待人工核验 |
| 10 | 中国太保 | 2025 | 年度报告 | 160,161 | 利润表/收入表 | 通过 | MR-008 | 待人工核验 |
| 29 | 中国再保险 | 2025 | 年度报告 | 154,155,156 | 资产负债表/财务状况表 | 通过 | MR-015 | 待人工核验 |
| 32 | 中国再保险 | 2025 | 年度报告 | 159,160 | 现金流量表 | 通过 | MR-018 | 待人工核验 |
| **36** | **友邦保险** | **2025** | **年度报告** | **156,157** | **资产负债表/财务状况表** | **待人工检查** | **（无）** | **（无）** |
| 37 | 友邦保险 | 2025 | 年度报告 | 158,159 | 权益变动表 | 通过 | MR-020 | 待人工核验 |
| 38 | 友邦保险 | 2025 | 年度报告 | 160,161 | 现金流量表 | 通过 | MR-021 | 待人工核验 |

证据要点：

- `sample_tables_improved.jsonl` 的字段为 `company_name, stock_code, report_year, report_type, table_title, canonical_title, page_numbers, currency, unit, header, rows, extraction_method, quality_status, quality_issues, table_index`；**不含** `review_id`、`review_status`、`pdf_file_name` 字段。因此上表 review_id / review_status 来自 `reports/table_manual_review.csv` 的关联，不是 JSONL 原生字段。
- 10 张中 9 张为 `quality_status=通过`，均已存在于人工核验清单；第 10 张（行 36）为 `quality_status=待人工检查`，无 review_id。
- 行数 10 与既有报告一致，无差异。

## 2. 九张人工复核表格的映射核查结果

逐条对 MR-001、MR-002、MR-003、MR-007、MR-008、MR-015、MR-018、MR-020、MR-021 做三字段交叉验证：

| review_id | 公司 | 年报 | PDF 页码 | JSONL 行号 | 跨页 | 质量状态 | 人工状态 | 映射唯一性 |
|---|---|---|---|---:|---|---|---|---|
| MR-001 | 中国平安 | 2025 年报 | 187,188,189 | 2 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-002 | 中国平安 | 2025 年报 | 190,191 | 3 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-003 | 中国平安 | 2025 年报 | 194,195 | 4 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-007 | 中国太保 | 2025 年报 | 158,159 | 9 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-008 | 中国太保 | 2025 年报 | 160,161 | 10 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-015 | 中国再保险 | 2025 年报 | 154,155,156 | 29 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-018 | 中国再保险 | 2025 年报 | 159,160 | 32 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-020 | 友邦保险 | 2025 年报 | 158,159 | 37 | 是 | 通过 | 待人工核验 | 唯一 |
| MR-021 | 友邦保险 | 2025 年报 | 160,161 | 38 | 是 | 通过 | 待人工核验 | 唯一 |

- **全部 9 条均确认属于跨页表**，且通过公司+标题+页码精确命中唯一 JSONL 记录。
- **无一对多**：24 条 review 记录中，每条精确命中的 JSONL 记录数均为 1（非唯一命中数 = 0）。
- **无多对一**：每条 `quality_status=通过` 的 JSONL 记录最多被 1 个 review_id 命中（非唯一命中数 = 0）。
- 9 条与 `reports/cross_page_manual_review.jsonl`（导出 9 条：MR-001/002/003/007/008/015/018/020/021）完全一致。
- **编号偏移证据**：`table_manual_review.csv` 中的 `improved_record` 标注（如 MR-001 标注 IMP-003）比 JSONL 实际行号大 1（MR-001 实际在第 2 行）；历史生成脚本使用 `enumerate(improved,1)` 后又 `i+1` 所致。本次核查**不依据该编号**，按三字段精确匹配，9 条均唯一命中。该偏移不影响上述映射结论。

## 3. MR-019 编号冲突最终核查结论

重新读取 `reports/table_manual_review.csv` 与 `sample_tables_improved.jsonl` 后，明确回答五个问题：

1. **MR-019 实际对应什么表？**
   - `table_manual_review.csv` 中 MR-019：`improved_record=IMP-035`，公司=友邦保险，表格标题=**利润表/收入表**，页码=**154**（单页），`quality_status=通过`，`review_status=待人工核验`，PDF=`友邦保险_2025_annual.pdf`。
   - 三字段交叉验证：精确命中 JSONL **第 34 行**（友邦保险/利润表/收入表/[154]/通过），唯一命中。
   - **结论：MR-019 确实是友邦保险利润表（PDF 第 154 页，单页），不是资产负债表。用户结论中的"MR-019（友邦资产负债表）"与项目实际数据不符。**

2. **友邦资产负债表的真实 JSONL 行号是多少？**
   - **第 36 行**（1 基行号）。字段值：`company_name=友邦保险`、`stock_code=01299.HK`、`report_year=2025`、`report_type=年度报告`、`table_title=资产负债表/财务状况表`、`page_numbers=[156,157]`、`quality_status=待人工检查`、`quality_issues=["存在无科目名称的数值行"]`。
   - 注意区分第 35 行：友邦保险/综合收益表/全面收入表/[155]/待人工检查，与资产负债表不是同一条。

3. **它是否属于十张跨页表之一？**
   - **是**。页码数 2（156、157），满足 ≥2 判定标准，是第 1 节清单中的第 10 张。

4. **它是否有人工复核记录？**
   - **没有**。`table_manual_review.csv` 与 `table_pdf_index.csv` 中均未出现友邦 156/157（命中 0 条）；`sample_tables_improved.jsonl` 本身无 `review_id` 字段；`reports/cross_page_manual_review.jsonl` 仅含 9 条，不含此表。
   - 追溯记录 `table_record_trace.csv` 中，该表以 `IMP-037` 标注出现（对应第 36 行，因编号偏移比行号大 1），原始页码 ORIG-092/093 被标注为"合并入跨页表"，`improved_quality_status=待人工检查`，但**没有 review_id**。
   - `reports/cross_page_manual_review_results.md` 已声明：第 10 张跨页表的人工复核结论尚未提供，不能标记为人工复核通过。

5. **如果没有，是否应该新增人工复核记录？建议使用什么编号？**
   - 应新增，但**本只读阶段不创建**。建议编号为 **MR-025**：现有 `table_manual_review.csv` 的 review_id 为连续的 MR-001～MR-024（24 条），下一个可用序号为 025；MR-019 已被友邦利润表占用，不可复用或改写。
   - 前置条件：该表当前 `quality_status=待人工检查`，与人工核验清单仅收录"通过"记录的现有规则不符。新增前应先将原件人工核对完成，并经用户确认后再决定如何处理质量状态——**本核查不修改任何状态、不创建编号**。

## 4. 九张人工复核记录的归档状态（五类严格区分）

| 状态 | 是否达成 | 证据 |
|---|---|---|
| 已完成原件人工核对 | **是（9 条）** | `reports/cross_page_manual_review_results.md` 中逐条记录"数值已核对，与官方年报一致"，并列明官方核对来源 URL |
| 已归档人工复核结论 | **是（9 条）** | 同上文件已归档；另 `cross_page_fix_todo.csv` 收录 45 条修复建议，source 均为"用户人工复核结论" |
| 修复建议已提出但尚未执行 | **是（9 条）** | `cross_page_manual_review_results.md` 状态声明"修复建议尚未执行"；`sample_tables_improved.jsonl` 内容未变；无修复版数据文件 |
| 修复已经执行 | **否** | 项目中无修复后的表格数据文件；45 条待办状态未回写 |
| 尚未人工复核 | **1 张** | 第 10 张跨页表（友邦资产负债表，JSONL 第 36 行）无人工复核结论 |

- 特别说明：**人工复核通过 ≠ 可将 `quality_status` 直接改为"通过"**。本次核查未修改任何 `quality_status` 或 `review_status`；24 条 `review_status` 仍全为"待人工核验"，9 张表的 `quality_status` 仍为原值。
- `cross_page_manual_review.jsonl` 中的记录未新增 `review_status`，质量状态保持原样。

## 5. 当前工作清单

**已完成**
- 10 张跨页表识别与清单建立（本次重新统计确认）。
- 24 条人工核验清单建立，其中 9 张跨页表已完成原件人工核对并归档结论。
- 45 条修复建议整理完毕，尚未执行。

**待修复**
- 9 张表的结构性修复：附注号并入科目名 19 条、科目名截短 7 条、层级标题缺失 3 条、分段标题缺失 3 条、跨页续页表头 2 条，以及友邦 MR-021 拆表、MR-020 表头列顺序调整等（详见 `reports/cross_page_fix_todo.csv`）。
- 用户结论中提到的编号引用差异（MR-019）待用户确认。

**待核验**
- 第 10 张跨页表（友邦资产负债表，JSONL 第 36 行，PDF 156-157 页）：尚未人工复核；如新增记录建议使用 MR-025，需用户确认后执行。
- 24 条人工核验清单中其余 15 条非跨页表仍为 `待人工核验`。

## 6. 本次只读核查证据与完整性声明

- 核查依据文件：`data/processed/sample_tables_improved.jsonl`（100 条）、`reports/table_manual_review.csv`（24 条）、`reports/table_record_trace.csv`、`reports/table_pdf_index.csv`、`reports/cross_page_manual_review.jsonl`（9 条）、`reports/cross_page_manual_review_results.md`、脚本 `scripts/table_manual_review_prep.py` 与 `scripts/export_cross_page_review.py`（用于解释编号偏移来源，未执行）。
- 本次**仅新增** `reports/cross_page_review_mapping_audit.md` 一个文件。
- 未修改任何 PDF、JSONL、CSV、报告或脚本；未修改 `quality_status` / `review_status`；未新增或改写 `review_id`；未执行表格修复或解析器；未下载文件；未创建索引或向量数据。
- 核查前后对全部 35 个已有文件做了 SHA256 比对，结果一致（无文件被改动）。
