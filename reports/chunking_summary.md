# 正文与表格切块总结

- 输入：`data/processed/all_text.jsonl`、`data/processed/all_tables_improved.jsonl`、`data/report_manifest.csv`
- 输出：`data/processed/text_chunks.jsonl`、`data/processed/table_chunks.jsonl`
- 脚本：`scripts/chunk_text.py`、`scripts/chunk_tables.py`、`scripts/chunking_report.py`

## 一、总量核对

| 指标 | 数量 | 说明 |
|---|---:|---|
| 报告数 | 60 | 60/60 |
| 输入正文页 / 输出正文块 | 13,200 / 22,390 | 空白/乱码/短文本页已过滤 |
| 过滤页总数 | 207 | 空白 85、乱码 17、短文本 105 |
| 数字缺失页 / 产生块 | 693 / 915 | 均标记 numeric_reliability=unreliable |
| 输入表格记录 / 输出表格块 | 6,751 / 1,264 | 剔除记录不生成块 |
| 表格质量（输入） | 通过 192 / 待检查 287 / 剔除 6272 | 未修改任何标签 |
| 进入检索候选的表格块 | 622 | 仅来自 quality_status=通过 |
| 待人工检查表格块（不可检索） | 642 | retrieval_eligible=false |
| 未知章节块 | 正文 1,543 / 表格 372 | 未识别到可靠标题，未编造 |

## 二、按公司汇总

| 公司 | 报告数 | 正文页 | 正文块 | 过滤页 | 数字缺失块 | 表格输入 | 通过 | 待查 | 剔除 | 表格块 | 可检索块 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 中国人保 | 6 | 1,288 | 1,832 | 12 | 906 | 366 | 17 | 17 | 332 | 104 | 62 |
| 中国人寿 | 6 | 1,076 | 1,730 | 15 | 0 | 571 | 6 | 70 | 495 | 208 | 23 |
| 中国再保险 | 6 | 1,497 | 1,832 | 30 | 3 | 761 | 21 | 0 | 740 | 52 | 52 |
| 中国太保 | 6 | 1,341 | 2,256 | 80 | 0 | 801 | 37 | 49 | 715 | 231 | 132 |
| 中国太平 | 6 | 1,515 | 4,916 | 12 | 0 | 996 | 0 | 0 | 996 | 0 | 0 |
| 中国平安 | 6 | 1,558 | 2,668 | 13 | 6 | 845 | 36 | 3 | 806 | 155 | 147 |
| 众安在线 | 6 | 809 | 1,253 | 15 | 0 | 468 | 21 | 20 | 427 | 74 | 40 |
| 友邦保险 | 6 | 1,684 | 2,756 | 13 | 0 | 785 | 31 | 20 | 734 | 156 | 87 |
| 新华保险 | 6 | 1,232 | 1,714 | 11 | 0 | 647 | 13 | 51 | 583 | 152 | 54 |
| 阳光保险 | 6 | 1,200 | 1,433 | 6 | 0 | 511 | 10 | 57 | 444 | 132 | 25 |

## 三、异常与人工关注清单

1. **11 份报告改进后保留表格为 0（其中中国太平 6 份全部）**：这些报告共检出 1,178 条原始表，改进结果全部为“剔除”。 未把剔除记录改标为通过；原始页码与原因均保留。逐份如下：
   - 中国人保 2023年度：输入表 18，保留 0，剔除 18
   - 中国人保 2025年度：输入表 19，保留 0，剔除 19
   - 中国人保 2026年中期：输入表 16，保留 0，剔除 16
   - 中国再保险 2025年中期：输入表 66，保留 0，剔除 66
   - 中国再保险 2026年中期：输入表 63，保留 0，剔除 63
   - 中国太平 2023年度：输入表 237，保留 0，剔除 237
   - 中国太平 2024年度：输入表 235，保留 0，剔除 235
   - 中国太平 2024年中期：输入表 98，保留 0，剔除 98
   - 中国太平 2025年度：输入表 233，保留 0，剔除 233
   - 中国太平 2025年中期：输入表 98，保留 0，剔除 98
   - 中国太平 2026年中期：输入表 95，保留 0，剔除 95
2. **数字缺失报告（保留来源信息，正文块标记 unreliable）**：
   - 中国人保 2023年度：数字缺失页 303/311，产生块 402；来源 `http://static.cninfo.com.cn/finalpage/2024-03-27/1219411146.PDF`；文件 `中国人保_2023_annual.pdf`。
   - 中国人保 2025年度：数字缺失页 258/278，产生块 342；来源 `http://static.cninfo.com.cn/finalpage/2026-03-27/1225037867.PDF`；文件 `中国人保_2025_annual.pdf`。
   - 中国人保 2026年中期：数字缺失页 123/126，产生块 162；来源 `http://static.cninfo.com.cn/finalpage/2026-08-29/1225531317.PDF`；文件 `中国人保_2026_interim.pdf`。
   - 中国再保险 2023年度：数字缺失页 1/390，产生块 1；来源 `https://www1.hkexnews.hk/listedco/listconews/sehk/2024/0426/2024042601895_c.pdf`；文件 `中国再保险_2023_annual.pdf`。
   - 中国再保险 2024年度：数字缺失页 1/379，产生块 1；来源 `https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0429/2025042900914_c.pdf`；文件 `中国再保险_2024_annual.pdf`。
   - 中国再保险 2025年度：数字缺失页 1/370，产生块 1；来源 `https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0429/2026042901793_c.pdf`；文件 `中国再保险_2025_annual.pdf`。
   - 中国平安 2023年度：数字缺失页 1/334，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2024-03-22/1219376072.PDF`；文件 `中国平安_2023_annual.pdf`。
   - 中国平安 2024年度：数字缺失页 1/346，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2025-03-20/1222847447.PDF`；文件 `中国平安_2024_annual.pdf`。
   - 中国平安 2024年中期：数字缺失页 1/160，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2024-08-23/1220953914.PDF`；文件 `中国平安_2024_interim.pdf`。
   - 中国平安 2025年度：数字缺失页 1/370，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2026-03-27/1225038263.PDF`；文件 `中国平安_2025_annual.pdf`。
   - 中国平安 2025年中期：数字缺失页 1/172，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2025-08-27/1224583359.PDF`；文件 `中国平安_2025_interim.pdf`。
   - 中国平安 2026年中期：数字缺失页 1/176，产生块 1；来源 `http://static.cninfo.com.cn/finalpage/2026-08-21/1225487480.PDF`；文件 `中国平安_2026_interim.pdf`。
3. **全量表格输入缺少两个维护字段**：`all_tables_improved.jsonl` 中含 `source_review_id` 的记录 0，含 `pending_issues` 的记录 0。 切块保留这两个字段并置为空值，未从 v4 样本复制、未编造人工复核编号或待办事项。
4. **元数据 / 唯一性 / 空内容检查**：
   - 正文缺失必需元数据块：0；空正文块：0；重复 chunk_id：0
   - 表格缺失必需元数据块：0；空行块：0；重复 chunk_id：0
   - 保留表格中表头全空：19 张；这些块按原样保留空表头，未补造列名。

## 四、切块规则说明

- 正文：目标 800 字、重叠 120 字，优先句末切分；极短尾块并入上一块。空白页/疑似乱码/异常短文本页过滤。
- 正文不做跨页合并，每块 `page_number` 与 `page_numbers` 一致，页码不会丢失。
- 表格：每 12 行一块，每块重复完整表头、标题、币种、单位、全部页码及结构注释。
- 表格 `retrieval_eligible`：通过=true，待人工检查=false；剔除不生成块。
- `structure_annotations`、`column_header_annotations` 始终为独立字段，未写入 `rows`。

## 五、边界声明

- 未修改原始正文、原始表格、改进表格、v4 及任何历史版本。
- 未修改质量标签或人工复核状态；未清空或改写任何 pending_issues。
- 未补造章节、页码、数字或财务数据；未调用大模型 API。
- 未生成 embedding，未建立 FAISS/BM25 索引，未做额外大规模人工复核。

## 六、新增文件

- `scripts/chunk_text.py`、`scripts/chunk_tables.py`、`scripts/chunking_report.py`
- `data/processed/text_chunks.jsonl`、`data/processed/table_chunks.jsonl`
- `reports/text_chunk_stats.csv`、`reports/table_chunk_stats.csv`、`reports/chunking_summary.md`
- `reports/chunking_compat_text.jsonl`、`reports/chunking_compat_tables.jsonl`（4 份样本测试产物）
