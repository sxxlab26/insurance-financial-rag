# MR-020 多级表头修复日志（方案 A）

- 生成时间：2026-11-27
- 依据报告：`reports/MR020_multi_level_header_review.md`
- 性质：定点修复，仅 MR-020 一条；其他 100 条、v3、PDF 均未改动。

## 一、输入输出与哈希

| 项目 | 文件 | SHA256 |
|---|---|---|
| 输入（v3，保持不变） | `data/processed/sample_tables_improved_repaired_v3.jsonl` | `8ef8bf63c6472329c0825e0888343c85912bd56bf483ad297d8ee8a1883b77f2` |
| 输出（v4） | `data/processed/sample_tables_improved_repaired_v4.jsonl` | `915dd1722e17138e21bc669b1771b36bd14b9166df4cdf0ca4855da1290ae1d6` |
| 依据报告 | `reports/MR020_multi_level_header_review.md` | `39c2e4d0a2805fe86aa0316205830920bba1da44b87703640c9b35ed7ae42c83` |
| 对照表 | `reports/MR020_multi_level_header_repair_comparison.csv` | `39f32f4bf1cc6338882cb2187f58ad6964312097492c756cd1dc585a1e2c81c9` |

## 二、PDF 依据

- PDF：`data/raw/友邦保险_2025_annual.pdf`，物理页 158、159（印刷页 156/157），《合併權益變動表》。
- 组标题「其他全面收入」位于列头行上方（y≈92），下划线 5 段覆盖 x=320.3→476.2（页 158）/ 326.0→481.9（页 159）。
- 覆盖子列：公平值準備金 / 外幣換算準備金 / 保險財務準備金 / 物業重估準備金 / 其他（列 6–10）；
  不含保留盈利（列 5）与非控股權益（列 11）。
- 第 8 列列头为「保險財務」+「準備金」两行文字；「其他全面收入」是独立组标题，不应并入列名。

## 三、修改明细（逐字段前后对照）

| review_id | 文件行 | 字段 | 修改前 | 修改后 | PDF 依据 | 结果 |
|---|---:|---|---|---|---|---|
| MR-020 | 37 | `header[8]` | 其他全面收入保險財務準備金 | 保險財務準備金 | PDF 物理页 158/159 第 8 列列名为「保險財務」+「準備金」；「其他全面收入」是上方独立组标题 | PASS |
| MR-020 | 37 | `column_header_annotations` | <字段不存在> | [{"kind": "column_group_header", "text": "其他全面收入", "column_indices": [6, 7, 8, 9, 10], "note": "PDF 物理页 158、159；组标题位于... | 方案 A：扁平 header 保留，列级组标题独立承载；column_indices 0 起算，覆盖列 6–10 | PASS |
| MR-020 | 37 | `pending_issues[]` | 行28“公平值收益/（虧損）”（2024年度、金额全为“–”）人工记载为“另一个现金流量对冲行”但未给出确切完整名称；未猜测，保留原样（FIX-041） | <已清理> | v3 中行 26/28 全称已存在且本轮已逐行核对与 PDF 物理页 159 完全一致，原「保留原样/未给出全称」描述已失效 | PASS |
| MR-020 | 37 | `pending_issues[]` | 行26“其他全面收入的金融資產的公平值收益”未被人工逐条建议覆盖；保留原样 | <已清理> | v3 中行 26/28 全称已存在且本轮已逐行核对与 PDF 物理页 159 完全一致，原「保留原样/未给出全称」描述已失效 | PASS |

### pending_issues 清理说明（额外检查）

- v3 原有 3 条 `pending_issues`。本次审查逐行核对确认：行 26、行 28 的完整名称在 v3 中已存在，
  且与 PDF 物理页 159 完全一致（46/46 行零差异），故原「未给出确切完整名称／保留原样」两条描述已被事实推翻，予以清理。
- 第 3 条 FIX-042「未做逐列人工确认」属于**尚未解决**事项（本轮为程序化核对，非人工复核通过），**予以保留**，
  且未改变 `quality_status`。

## 四、明确未修改的字段

- `rows` 全部 46 行（科目、附注、金额、破折号、括号负数）；
- `quality_status`、`quality_issues`、`numeric_integrity`、`numeric_token_count_before/after`；
- `header` 除 `[8]` 外的其余 12 列；`structure_annotations`、`row_notes`、`repair_actions`；
- 全部来源追溯字段；其余 100 条记录；原始 PDF 与 v3 文件。

## 五、验证结果

| # | 检查项 | 结果 | 说明 |
|---:|---|---|---|
| 1 | header 长度 13 | PASS | 13 |
| 2 | header[8] 已修正 | PASS | 保險財務準備金 |
| 3 | column_indices 精确 [6,7,8,9,10] | PASS | [6, 7, 8, 9, 10] |
| 4 | 五个子列名与 PDF 一致 | PASS | ['公平值準備金', '外幣換算準備金', '保險財務準備金', '物業重估準備金', '其他'] |
| 5 | rows 46 行 × 13 列未变 | PASS | - |
| 6 | 165/165 数值 token 一致 | PASS | 165 tokens |
| 7 | 其他 100 条与 v3 完全一致 | PASS | - |
| 8 | quality_status/quality_issues 未变 | PASS | - |
| 9 | v3 SHA256 未变 | PASS | 8ef8bf63c6472329… |
| 10 | v4 全部可解析 | PASS | - |
| 11 | 额外 仅允许字段发生变化 | PASS | [] |
| 12 | 额外 未新增虚构数据行 | PASS | - |
| 13 | 额外 structure_annotations 未改动 | PASS | - |
| 14 | 额外 追溯字段未改动 | PASS | - |

结论：14 项检查全部通过；v4 共 101 条记录，MR-020 位于文件第 37 行。

## 六、边界声明

本轮仅修复 MR-020 多级表头，未进行全项目数据结构迁移，未修改其他 100 条记录，
未修改原始 PDF 与 v3，未启动切块、Embedding、FAISS、BM25 或 RAG，
未将任何表格标记为人工复核通过。等待人工验收。
