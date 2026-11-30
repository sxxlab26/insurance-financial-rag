# 60 份财报全量正文与表格提取总结

- 生成脚本：`scripts/extract_all_text.py`、`scripts/extract_all_tables.py`、`scripts/full_extraction_report.py`
- 输入：`data/report_manifest.csv`（60 份，下载状态均成功）与 `data/raw/`（60 份已核验 PDF）
- 正文输出：`data/processed/all_text.jsonl`
- 表格输出：`data/processed/all_tables_raw.jsonl`、`data/processed/all_tables_improved.jsonl`

## 一、总量核对

| 指标 | 数量 | 说明 |
|---|---:|---|
| 处理报告数 | 60 | 60/60，无失败文件 |
| PDF 总页数（清单） | 13,200 | 与 `page_count` 汇总一致 |
| 正文记录数 | 13,200 | 每页一条，含空白与异常页 |
| 原始表格记录数 | 6,894 | 保留无法可靠识别的记录并标注问题 |
| 改进表格记录数 | 6,751 | 含剔除记录 |
| 改进后保留 | 479 | 通过 192 / 待人工检查 287 |
| 改进后剔除 | 6,272 | 质量标签为“剔除”，未删除原始记录 |

## 二、页面状态统计（正文）

| 状态 | 页数 | 说明 |
|---|---:|---|
| 正常 | 12,300 | 可直接进入后续切块 |
| 空白页 | 85 | 保留记录，切块时过滤 |
| 疑似乱码 | 17 | 含无法解码字符，切块时过滤或人工核对 |
| 异常短文本 | 105 | 文本过短，切块时按长度规则过滤 |
| 数字缺失 | 693 | 文本层缺少数字字形，金额无法从正文恢复 |

## 三、表格质量统计

| 质量状态 | 数量 | 说明 |
|---|---:|---|
| 通过 | 192 | 机器规则判定，尚未人工复核 |
| 待人工检查 | 287 | 机器规则判定，需后续人工确认 |
| 剔除 | 6,272 | 未通过改进解析器质量门槛，原始记录仍保留 |

## 四、按公司汇总

| 公司 | 报告数 | PDF 页数 | 原始表 | 保留表 | 通过 | 待查 | 剔除 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 中国人保 | 6 | 1,288 | 375 | 34 | 17 | 17 | 332 |
| 中国人寿 | 6 | 1,076 | 604 | 76 | 6 | 70 | 495 |
| 中国再保险 | 6 | 1,497 | 773 | 21 | 21 | 0 | 740 |
| 中国太保 | 6 | 1,341 | 814 | 86 | 37 | 49 | 715 |
| 中国太平 | 6 | 1,515 | 996 | 0 | 0 | 0 | 996 |
| 中国平安 | 6 | 1,558 | 869 | 39 | 36 | 3 | 806 |
| 众安在线 | 6 | 809 | 468 | 41 | 21 | 20 | 427 |
| 友邦保险 | 6 | 1,684 | 806 | 51 | 31 | 20 | 734 |
| 新华保险 | 6 | 1,232 | 667 | 64 | 13 | 51 | 583 |
| 阳光保险 | 6 | 1,200 | 522 | 67 | 10 | 57 | 444 |

## 五、兼容性与已知问题

1. **解析器兼容性**：`scripts/extract_all_tables.py` 直接 import `table_parser_v2.py` 的 `build_page_candidate`、`same_columns`、`merge_cross_page` 与标题/单位规则，未改写原解析器。 4 份样本兼容性测试中，有效表 42 张，与既有 `sample_tables_improved.jsonl` 的 42 张逐表一致（公司、页码、标题、表头、行、质量标签、问题、币种、单位均无差异）。
2. **性能预筛**：用 PyMuPDF 词级数字统计筛候选页（≥6 个数字词或页首规范表题）， 仅把候选页交给 pdfplumber；预筛只影响性能，不参与质量判定。测试确认对 4 份样本零漏检。
3. **数字文本层缺失**：3 份 PDF 超过 20% 页面无法提取数字字形：
   - 中国人保 2023年度：303/311 页； 已标记为“数字缺失”，后续切块需过滤或人工核对，未补造任何数值。
   - 中国人保 2025年度：258/278 页； 已标记为“数字缺失”，后续切块需过滤或人工核对，未补造任何数值。
   - 中国人保 2026年中期：123/126 页； 已标记为“数字缺失”，后续切块需过滤或人工核对，未补造任何数值。
4. **原始表格数量增加**：全量脚本保留所有候选页上 pdfplumber 检出的表格并附 `raw_quality_flags`， 因此原始表数量高于早期样本；改进文件中的“剔除”记录保留原始页归属与原因，未删除异常记录。
5. **标题规则覆盖不足**：11 份报告虽检出原始表格但改进后保留数为 0。 典型原因是部分港交所年报使用“綜合財務狀況表”“綜合損益表”等繁体标题变体， 不在 `table_parser_v2.py` 现有 `TITLE_RULES` 的规范标题集合内，因此被判为“待人工检查/剔除”。 原始表格与页码均已保留；本轮未改写解析器、未修改质量标签，留待人工确认后再扩展标题规则。
   - 中国人保 2023年度：原始表 18，保留 0
   - 中国人保 2025年度：原始表 19，保留 0
   - 中国人保 2026年中期：原始表 16，保留 0
   - 中国再保险 2025年中期：原始表 66，保留 0
   - 中国再保险 2026年中期：原始表 63，保留 0
   - 中国太平 2023年度：原始表 237，保留 0
   - 中国太平 2024年度：原始表 235，保留 0
   - 中国太平 2024年中期：原始表 98，保留 0
   - 中国太平 2025年度：原始表 233，保留 0
   - 中国太平 2025年中期：原始表 98，保留 0
   - 中国太平 2026年中期：原始表 95，保留 0
6. **人工复核边界**：所有改进记录的 `review_status` 均为“未人工复核”； `structure_annotations` 与 `column_header_annotations` 初始化为空数组， 它们仅作为结构上下文字段存在，未混入 `rows` 数据行。 样本文件的 MR 修复结论未迁移到全量数据，也未重做 MR-020。

## 六、边界声明

- 未下载 PDF，未修改 `report_manifest.csv` 的下载信息。
- 未修改 `sample_tables_improved_repaired_v4.jsonl` 及任何历史样本/修复文件。
- 未修改任何表格质量状态为人工复核通过，未调用大模型 API。
- 未开始切块、向量化、FAISS/BM25 索引或 Streamlit 问答页面建设。

## 七、新增文件

- `scripts/extract_all_text.py`
- `scripts/extract_all_tables.py`
- `scripts/full_extraction_report.py`
- `data/processed/all_text.jsonl`
- `data/processed/all_tables_raw.jsonl`
- `data/processed/all_tables_improved.jsonl`
- `reports/full_text_extraction_stats.csv`
- `reports/full_table_extraction_stats.csv`
- `reports/full_extraction_summary.md`（本文件）
- `reports/full_text_extraction_run.log`、`reports/full_table_extraction_run.log`
- `reports/extraction_compat_text.jsonl`、`reports/extraction_compat_tables_raw.jsonl`、`reports/extraction_compat_tables_improved.jsonl`（4 份样本兼容性测试产物）
