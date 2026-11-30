# PPT 作业 A 差距审计（只读）

- 审计时间：2026-11-27 13:15 GMT+8
- 项目路径：`D:\桌面\insurance-financial-rag`
- 依据 PPT：`D:\xwechat_files\wxid_bzavtldr5cw512_337c\msg\file\2026-11\学会使用大模型_第三课.pptx`
- 审计性质：**只读盘点**。未下载文件、未修改代码/数据/历史版本、未创建索引、未调用任何 API。
- 本轮唯一新增文件：本报告 `reports/ppt_assignment_gap_audit.md`。
- 当前正式表格数据版本：`data/processed/sample_tables_improved_repaired_v4.jsonl`
  - SHA256：`915dd1722e17138e21bc669b1771b36bd14b9166df4cdf0ca4855da1290ae1d6`
  - 与 `reports/MR020_multi_level_header_repair_log.md` 记录一致；v3 哈希 `8ef8bf63c6472329c0825e0888343c85912bd56bf483ad297d8ee8a1883b77f2` 未变。
  - v3 → v4 仅第 37 行（`MR-020`）变化，实际变更顶层字段仅 `header`、`column_header_annotations`、`pending_issues`。**MR-020 已完成，本轮不重做。**

---

## 一、PPT 作业 A 的准确要求（审计基准）

作业要求位于 PPT 第 163 页《作业 3：两个方向，任选一个》的 A 栏《下载财报，做一个问答知识库》。原文要点如下：

1. 选一个行业或一组公司（**10 家以上**），从交易所网站下载年报 / 半年报全文。
2. 提取文字，**表格按行列还原**；切块时带上**公司、章节、页码**。
3. 建**向量 + BM25 索引**，做一个能提问、**答案带出处**的问答页面。
4. 出 **10 道题**（至少 **2 道跨公司的全景题**），逐题记录：**召回了哪些块、答对没有、错在哪**。
5. 交付：**代码仓库 + 页面截图 + 一页结论**（哪类题答得好、哪类翻车、为什么）。

课程中另有可作为实现参考、但**不是作业 A 明文硬性要求**的口径：

- 第 25 页附近备注：半年报库切块示例为 800 字一块、重合 120 字、句末收尾；每块带公司、章节、页码、块序号；表格按行切开；向量化时把公司名与章节名一起放进文本。
- 第 16 页附近备注：`BGE-M3` 被列为中文本地模型选项，支持稀疏 + 稠密混合；并非作业 A 指定模型。
- 第 35 页附近备注：`BM25` 用 jieba 分词建倒排，与向量并排跑，不替代向量。
- 本次可读的 PPT 文本与备注中，未检出 `FAISS`、`RRF`、`Streamlit` 作为作业 A 明文要求；`Kimi` 仅在模型对错核验案例中作为对比模型出现。它们可以是本项目实现选型，但不能写成“PPT 已要求”。

---

## 二、逐项盘点结论（对照用户 8 个检查点）

### 1. 当前 60 份报告清单及下载状态

`data/report_manifest.csv` 共 **60 行、17 字段**，结构完整：

| 维度 | 统计 |
|---|---|
| 公司 | 10 家 × 6 份 = 60；中国人保、中国人寿、中国再保险、中国太保、中国太平、中国平安、众安在线、友邦保险、新华保险、阳光保险 |
| 报告类型 | 年度报告 30、中期报告/半年报 30 |
| 报告期间 | 2023 年度 10、2024 年度 10、2025 年度 10、2024 年中期 10、2025 年中期 10、2026 年中期 10 |
| 官方来源 | 巨潮资讯网 30、香港交易所披露易 30 |
| `download_status` | **60 条全部为“未下载”** |
| `local_path` | **60 条全部为空** |

`data/url_validation.csv` 共 **20 行、7 字段**：每家公司抽取“2025 年度”“2026 年中期”两份主链接，均为 HTTP 200、`Content-Type=application/pdf`。该验证只覆盖响应头，**不证明 PDF 正文就是对应报告**；其余 40 个链接未做 HTTP 验证。

**重要不一致**：实际已有 4 份 PDF，且 `download_metadata.json` 记录了它们与清单中 4 条“2025 年度”行的 URL 完全对应，但清单 `download_status` / `local_path` 从未回填。因此清单不能作为当前下载进度的准确来源。

### 2. 实际已下载 PDF 数量及完整性

实际 PDF：**4 份**，均在 `data/raw/`，均为 2025 年年度报告（无半年报）。

| 公司 | 文件 | 大小 | 页数 | SHA256 与元数据 | PDF 头/尾 | 文本页 | 乱码页 |
|---|---|---:|---:|---|---|---:|---:|
| 中国再保险 | `中国再保险_2025_annual.pdf` | 8,205,754 B | 370 | 一致 | `%PDF-1.7` / 有 `%%EOF` | 363 | 0 |
| 中国太保 | `中国太保_2025_annual.pdf` | 13,107,566 B | 310 | 一致 | `%PDF-1.6` / 有 `%%EOF` | 307 | 0 |
| 中国平安 | `中国平安_2025_annual.pdf` | 9,497,402 B | 370 | 一致 | `%PDF-1.6` / 有 `%%EOF` | 368 | 0 |
| 友邦保险 | `友邦保险_2025_annual.pdf` | 9,157,028 B | 363 | 一致 | `%PDF-1.6` / 有 `%%EOF` | 363 | 4 |

四份文件均可被 PyMuPDF 正常打开，页数与 `download_metadata.json` 一致，SHA256 全部匹配；完整性层面无损坏证据。覆盖进度：**4/60 = 6.7%**，尚缺 **56 份**（26 份年度报告 + 30 份中期/半年报）。

### 3. 正文提取、表格提取、表格修复脚本

当前 `scripts/` 共 8 个 Python 文件：

| 类别 | 脚本 | 说明 |
|---|---|---|
| 下载脚本 | **无** | 4 份 PDF 的下载过程没有留存可复用脚本，只有 `download_metadata.json` 结果 |
| 正文提取脚本 | **无** | `sample_text.jsonl` 已生成，但项目内没有生成它的脚本；不可直接复现到其余 56 份 |
| 原始表格提取脚本 | **无** | `sample_tables.jsonl` 已生成，但对应原始 pdfplumber 策略脚本未留在仓库 |
| 改进表格提取 | `scripts/table_parser_v2.py` | 从 PDF word 坐标重建行列；按 `top` 聚行、按右边缘 `x1` 聚类数值列锚点；输出改进版，不覆盖原始文件 |
| 表格提取报告 | `scripts/table_parser_report.py` | 生成对照报告与统计，不负责提取 |
| 人工复核准备 | `scripts/table_manual_review_prep.py`、`scripts/export_cross_page_review.py` | 只读生成复核清单、追踪表、跨页核验材料；不改数据 |
| 表格修复 | `scripts/repair_cross_page_tables.py` | 第一轮：9 张跨页表结构修复 + MR-021 拆表 → repaired |
| 表格修复 | `scripts/repair_cross_page_tables_v2.py` | 第二轮：5 项明确错误定点修复 → v2 |
| 表格修复 | `scripts/repair_mr001_structure.py` | MR-001 方案 B → v3 |
| 表格修复 | `scripts/repair_mr020_multi_level_header.py` | MR-020 方案 A → v4；本次已是最终版本，不再执行 |

结论：**表格修复链完整且版本隔离良好；下载与正文提取的可复现脚本缺失。**

### 4. 当前数据文件记录数量、字段结构与质量状态

#### 4.1 核心 JSONL

| 文件 | 记录数 | 字段数 | 质量状态 / 说明 |
|---|---:|---:|---|
| `sample_text.jsonl` | 1,413 | 7 | 字段：`company_name, stock_code, report_year, report_type, source_url, page_number, text`；**无 `quality_status`、无章节字段** |
| `sample_tables.jsonl` | 105 | 15 | 原始表格提取；无质量状态字段 |
| `sample_tables_improved.jsonl` | 100 | 16 | 通过 24 / 待人工检查 18 / 剔除 58 |
| `sample_tables_improved_repaired.jsonl` | 101 | 31 | 25 / 18 / 58；9 张跨页表修复，MR-021 拆为 2 条 |
| `..._repaired_v2.jsonl` | 101 | 31 | 25 / 18 / 58；5 项定点修复 |
| `..._repaired_v3.jsonl` | 101 | 31 | 25 / 18 / 58；MR-001 结构修复 |
| **`..._repaired_v4.jsonl`（正式）** | **101** | **32** | **25 / 18 / 58**；新增 `column_header_annotations` 字段；9 条 MR 记录均为“通过” |
| `table_parser_rejected.jsonl` | 470 | 3 | 原始解析阶段的被拒候选（公司、页码、原因），**不等于**最终 improved 中的 58 条“剔除” |
| `reports/cross_page_manual_review.jsonl` | 9 | 12 | 9 张跨页表人工核验材料，`quality_status` 全为“通过” |

v4 的 32 个字段覆盖：公司/代码/年度/报告类型、标题与标准标题、页码、币种与单位、`header`、`rows`、提取方法、`quality_status`、`quality_issues`、`table_index`、`source_page_record`，以及修复追溯字段 `source_review_id`、`source_jsonl_line`、`source_pdf_file_name`、`source_pdf_page_numbers`、`original_table_title`、`structure_annotations`、`row_notes`、`repair_actions`、`pending_issues`、`numeric_integrity`、`numeric_token_count_before/after`、`verification_basis`、`split_part`、`split_note`、`column_header_annotations` 等。

#### 4.2 元数据与报告型数据

| 文件 | 记录/结构 | 关键状态 |
|---|---|---|
| `download_metadata.json` | 4 条，20 字段 | 4 条均“成功”，含 SHA256、页数、首页文本与身份核验 |
| `text_extraction_stats.json` | 4 条，8 字段 | 总页 1,413；空白页 12；友邦 4 页乱码 |
| `table_extraction_stats.json` | 4 条，8 字段 | 原始候选页 195，保留表 105，拒表 251 |
| `table_improvement_stats.json` | 字典 | 105 → 42 张有效表（24 通过 + 18 待检查），58 张剔除；10 张跨页合并候选 |
| `repair_internal_stats.json` | 字典 | 100 → 101 条；9 个目标 review_id；逐项对照在 `comparisons` |
| `table_parser_comparison.json` | 字典 | 按公司记录原始/改进对照及关键页 |
| `reports/table_manual_review.csv` | 24 行，16 字段 | `quality_status` 全为“通过”，但 `review_status` 仍是“待人工核验”；这是复核准备表的旧状态，**不能当最终状态** |
| `reports/cross_page_fix_todo.csv` | 45 行，9 字段 | 跨页人工结论对应的待办 |
| `reports/stage3_remaining_issues.csv` | 33 行，10 字段 | 已解决 5、已解决/无未解决 1、未解决 10、待人工核验 15、待统一 2；17 条标“阻碍切块” |
| `reports/MR020_multi_level_header_repair_comparison.csv` | 4 行，7 字段 | 4 项 PASS |

注意：`stage3_final_status_report.md` 写于 v3 时代，仍称 MR-020 是唯一明确阻碍切块项；v4 已完成该项修复。**应以 v4 + `MR020_multi_level_header_repair_log.md` 为准，不得依据旧报告重做 MR-020。** MR-020 仍保留 1 条 `pending_issues`（FIX-042 人工逐列确认），不得擅自删除或改状态。

### 5. 是否已有文本切块、表格切块脚本

**没有。**

- `scripts/` 下不存在 `chunk*.py`、`*chunk*.py` 或任何切块函数。
- 代码中出现的 `chunk` 命中均为文件哈希分块读取、`split_part` 跨页表拆分记录，或“本轮未开始切块”的说明文字，不是 RAG 切块实现。
- 没有 `text_chunks.jsonl`、`table_chunks.jsonl`、chunk_id 方案或引用 ID 映射。

### 6. 是否已有 BGE-M3、FAISS、BM25、RRF 实现

**均没有。**

- 全部脚本的 import 仅为标准库 + `pdfplumber`；无 `numpy`、`sentence-transformers`、`FlagEmbedding`、`faiss`、`rank_bm25`、`jieba` 等依赖。
- 项目内无 `requirements.txt`、`pyproject.toml`、索引文件或 embedding 产物。
- 无向量化、倒排、相似度、召回、RRF 融合或重排代码。
- PPT 只把 BM25 作为作业 A 的硬性检索要求；BGE-M3/FAISS/RRF 属于可选实现路线，当前均未落地。

### 7. 是否已有 Streamlit 问答页面及 Kimi API 接入

**均没有。**

- 无 `app.py`、`streamlit_app.py` 或任何 Web UI 文件；无 `st.` 调用。
- 无 Kimi / Moonshot / OpenAI / DashScope 客户端代码、`.env` 或密钥配置；无 API 调用记录。
- 无问答样例、回答页截图或带出处的前端展示。

### 8. 与 PPT 作业 A 相比缺少的交付物

| 作业 A 要求 | 当前状态 | 差距 |
|---|---|---|
| 10 家以上、交易所官方下载全文 | 清单 10 家/60 份齐全，但仅 4 份 PDF | 缺 56 份；清单下载状态未回填；缺可复用下载脚本 |
| 提取文字 + 表格按行列还原 | 4 份样本已做；表格 v4 已修复到 MR-020 | 缺全量文本/表格提取；正文提取脚本缺失；样本均为年报，无半年报 |
| 切块带公司、章节、页码 | 数据有公司与页码，**无章节**；无切块脚本 | 缺章节推导、文本/表格切块器、chunk_id 与引用映射 |
| 向量 + BM25 索引 | 无任何实现 | 缺 embedding、FAISS/向量库、jieba BM25、融合召回 |
| 能提问、答案带出处的页面 | 无 | 缺 Streamlit/Q&A 应用、证据拼接、出处回跳 |
| 10 道题评测（含 2 道跨公司） | 无 | 缺题目集、召回块记录、对错与错因分析 |
| 交付物 | 有代码仓库雏形与多份审计报告 | 缺端到端代码、页面截图、一页结论；README 仍停留在“阶段一完成/阶段二未开始”，与实际进度矛盾 |

---

## 三、切块前应保留的质量过滤规则（草案，不在本轮执行）

用户明确要求保留质量标签、后续切块时设计质量过滤规则。建议把以下规则写入未来切块器，而不是回改 v4：

1. **唯一表格输入**：只读取 `sample_tables_improved_repaired_v4.jsonl`；历史版本只读保留，禁止覆盖。
2. **硬过滤**：`quality_status == "通过"` 的表格才进入权威表格块；`待人工检查`（18 条）与 `剔除`（58 条）不进入检索索引，但保留在数据中供追溯。
3. **条件保留**：`quality_status == "通过"` 且 `pending_issues` 非空时，照常切块但把 `pending_issues` 写入 chunk 元数据；回答涉及该字段时降权或提示“该项待人工确认”。不为追求完美扩大人工复核范围。
4. **结构注释不进 rows**：`structure_annotations`、`column_header_annotations` 只作为标题/列组上下文进入 chunk，不还原成数据行。MR-020 的 `header[8]` 与列组 `[6,7,8,9,10]` 已修好，切块器直接消费，不得重修。
5. **文本块来源**：`sample_text.jsonl` 无质量标签，按页统计过滤空白页；友邦 4 个乱码页打标排除或降权。不得凭空生成章节。
6. **章节字段**：切块器从目录/标题推导 `section`；推导失败写 `未知章节` 并标记，不伪造。
7. **引用字段**：每个 chunk 至少带 `chunk_id, company_name, report_period, report_type, section, page_number, source_url, quality_status`；表格块另带 `table_title, currency, unit, header, source_review_id`。

---

## 四、明确的下一步建议（等待确认后执行）

**建议下一步不是切块、不是建索引、不是调 API，而是先把语料从 4 份扩展到 60 份，并补齐可复现脚本。** 具体顺序如下：

1. **冻结当前成果**：以 v4 为唯一正式表格基准；记录所有历史版本哈希；不重做 MR-020，不修改任何 `quality_status` / `review_status`。
2. **补脚本（新增，不覆盖）**：编写下载脚本与正文提取脚本，输入为 `report_manifest.csv`，逐份校验 PDF 头尾、SHA256、页数、公司/期间身份，并回填 `download_status`、`local_path`、`sha256`、`page_count`。先下载剩余 **56 份**（26 年报 + 30 半年报），保留速率限制与失败重试记录。
3. **扩展到全量解析**：对 60 份统一生成 `text.jsonl`、`tables_raw.jsonl`、`tables_improved.jsonl`，沿用 `table_parser_v2.py` 的解析策略和质量标签体系；新表只做自动质量门槛 + 抽样复核，不把 v4 的 18 条待检查/58 条剔除重新拉开人工复核。
4. **补章节与切块**：按 PPT 口径生成 `text_chunks.jsonl` 与 `table_chunks.jsonl`，带公司、章节、页码、块序号、来源 URL 和质量标签；表格块按行切，表头/列组/币种单位随行保留。
5. **建混合检索**：向量侧用 BGE-M3 生成 embedding 并建 FAISS 索引；关键词侧用 jieba + BM25 建倒排；查询侧向量与 BM25 各取 Top-K，用 RRF 融合去重，保留两路召回明细供评测记录使用。
6. **问答页与出处**：做一个 Streamlit 页面，展示问题 → 两路召回 → 融合证据 → Kimi 生成的回答；每句答案附 chunk_id，点击回到原文页码/表格行。API key 只从环境变量读取，本轮不接入、不调用。
7. **评测与交付**：按作业 A 出 10 道题，其中至少 2 道跨公司全景题；逐题保存召回块、标准答案、是否正确、错因分类；最后补页面截图与“一页结论”，并更新 README 的阶段状态。

**本轮结束状态：只读盘点完成，等待用户确认后再从第 2 步开始。**
