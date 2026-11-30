# 上市保险公司财报智能问答知识库（Insurance Financial RAG）

> 第三周作业 · 最终交付状态（2026-11-30）
>
> 初始核查基准日：2026-11-26；最终运行与演示说明见 **第九节**。

---

## 一、项目目标

面向 10 家上市保险集团，建立 2023—2026 年年度报告与中期报告的官方来源清单，为后续构建财报智能问答知识库（RAG）做准备。

最终已完成 60 份官方报告下载与校验、正文/表格提取与切块、BGE-small-zh-v1.5 向量索引、jieba+BM25 与 RRF 混合检索、Streamlit 问答页面，以及 10 道题（含 2 道跨公司题）的评测。

---

## 二、当前进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| 1 | 公司样本确认 + 财报清单建立 | ✅ 已完成 |
| 2 | PDF 下载与文本解析 | ✅ 已完成（60/60，含校验） |
| 3 | 切分、向量化与检索 | ✅ 已完成（23,012 块双索引） |
| 4 | 问答页面与 10 题评测 | ✅ 已完成（含 2 道跨公司题） |

已完成核查：**10 家公司 × 6 份报告 = 60 条记录**，全部在官方渠道找到对应披露，无缺失报告。链接已完成本地格式与唯一性检查，并对 20 个主链接做了 HEAD 抽样验证（仅读取响应头，未下载 PDF 内容），详见 `data/url_validation.csv`。

> **注意**：HTTP 200 只说明链接可达且返回 PDF 类型，**不能据此认定文件就是对应公司的对应报告**。第一阶段未做正文核对；全量下载阶段已补做 SHA256、页数、PDF 头尾与公司/期间身份校验，详见 `reports/download_reports_final_summary.md`。

---

## 三、公司样本核查结果

A 股与 H 股双重上市的公司按**一个集团样本**计，不重复计数；母公司与上市子公司不重复计为不同独立集团。

| # | 公司 | 采用代码 | 上市情况 | 样本处理 |
|---|---|---|---|---|
| 1 | 中国平安 | 601318.SH | A+H（02318.HK） | 1 个样本；平安银行（000001.SZ）为子公司，不另计 |
| 2 | 中国人寿 | 601628.SH | A+H（02628.HK） | 1 个样本；采用 A 股披露版本 |
| 3 | 中国太保 | 601601.SH | A+H（02601.HK） | 1 个样本；采用 A 股披露版本 |
| 4 | 中国人保 | 601319.SH | A+H（01339.HK） | 1 个样本；人保财险（02328.HK）等子公司不另计 |
| 5 | 新华保险 | 601336.SH | A+H（01336.HK） | 1 个样本；采用 A 股披露版本 |
| 6 | 中国再保险 | 01508.HK | H 股 | 1 个样本；中再产险/中再寿险为子公司，其偿付能力报告未纳入 |
| 7 | 中国太平 | 00966.HK | H 股 | 1 个样本；上市主体为中国太平保险集团控股有限公司 |
| 8 | 阳光保险 | 06963.HK | H 股 | 1 个样本 |
| 9 | 众安在线 | 06060.HK | H 股 | 1 个样本 |
| 10 | 友邦保险 | 01299.HK | H 股 | 1 个样本；以美元列报，口径差异见备注 |

> 友邦保险（AIA Group）为香港上市的保险集团，报表以**美元（USD）**列报，与其余以人民币列报的公司不可直接横向比较金额。其 `fiscal_year_end` 为 **12月31日**，与其他公司一致，本次未作修改。

---

## 四、报告范围与查找情况

每家公司核查 6 份报告，共 60 份：

- 2023 年年度报告
- 2024 年年度报告
- 2025 年年度报告
- 2024 年中期报告 / 半年报
- 2025 年中期报告 / 半年报
- 2026 年中期报告 / 半年报

| 类别 | 应查 | 已找到官方链接 | 待核实 |
|---|---|---|---|
| 年度报告 | 30 | 30 | 0 |
| 中期报告 / 半年报 | 30 | 30 | 0 |
| **合计** | **60** | **60** | **0** |

**缺失报告清单：无。**

需要注意的口径问题：

1. **报告所属期间 ≠ 实际发布日期**。清单中 `report_period` / `period_start` / `period_end` 为报告覆盖期间，`publication_date` 为官方披露日。例如 2025 年年度报告普遍在 2026 年 3—4 月披露。
2. **中国平安使用「中期报告」命名**，其余 A 股公司使用「半年度报告」命名，清单中统一归为 `中期报告/半年报`。
3. H 股公司同期报告通常同时披露中文版与英文版，清单 `source_url` 为中文版，`source_url_en` 为英文版，`language` 字段标明版本。
4. **会计准则**：仅 3 份报告经核实标记为 `IFRS`——中国再保险 2025 年年度报告、中国再保险 2026 年中期报告、阳光保险 2025 年年度报告。其余 H 股报告一律保留「待核实」，包括友邦保险（此前按常识推断的 IFRS 已撤销）；A 股 30 份为中国企业会计准则（CAS）。不做自动推断。
5. 所有 A 股公司执行中国企业会计准则（CAS），财政年度均为自然年度（截至 12 月 31 日）；友邦保险为美元列报，其余公司为人民币列报。
6. **日期差异**：中国再保险 2026 年中期报告，港交所披露日期为 **2026-09-22**，公司投资者关系网页显示日期为 **2026-10-13**。`publication_date` 保留港交所披露日期，差异原因尚未核实，已在 `notes` 中标注。

### 链接检查与抽样验证

- **格式检查**：60 个主链接与 30 个英文链接均无多余反斜杠，全部为有效 http/https URL。
- **唯一性**：60 个主链接互不重复。
- **英文链接完整性**：30 份港股报告均有对应英文链接，无缺失。
- **抽样验证**：每家公司抽取「2025 年度」「2026 年中期」两份主链接，共 20 份，以 HEAD 请求读取响应头；20 份均返回 HTTP 200、`Content-Type=application/pdf`。
- **验证局限**：未下载 PDF 正文，无法确认文件内容即为对应报告；抽样外的 40 个主链接未做 HTTP 验证。逐条结果见 `data/url_validation.csv`，`validation_result` 字段已说明局限。

---

## 五、资料来源

仅使用官方渠道，未采用搜索引擎摘要或第三方财经网站转载内容作为下载来源。

- [巨潮资讯网（中国证监会指定信息披露网站）](http://www.cninfo.com.cn/) — A 股 5 家公司全部 30 份报告
- [上海证券交易所](https://www.sse.com.cn/) — A 股披露平台备查
- [深圳证券交易所](https://www.szse.cn/) — 备查
- [香港交易所披露易](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh) — H 股 5 家公司全部 30 份报告
- 公司官方投资者关系网站 — 后续交叉核对用

核查使用的官方查询接口（便于复现）：

- 巨潮公告查询：`http://www.cninfo.com.cn/new/hisAnnouncement/query`
- 巨潮静态 PDF 域名：`http://static.cninfo.com.cn/finalpage/...`
- 港交所证券代码匹配：`https://www1.hkexnews.hk/search/prefix.do`
- 港交所公告检索：`https://www1.hkexnews.hk/search/titleSearchServlet.do`

---

## 六、文件结构

```
insurance-financial-rag/
├── app.py                       # Streamlit 问答页面
├── README.md / RUN_QA.md        # 项目说明 / 运行说明
├── scripts/                     # 下载、提取、切块、索引、检索、评测与截图脚本
├── models/bge-small-zh-v1.5/    # 本地 BGE-small-zh-v1.5 模型
├── data/
│   ├── raw/                     # 60 份官方 PDF
│   ├── processed/               # 正文、表格与切块数据
│   ├── index/                   # FAISS 向量索引 + BM25 索引
│   ├── report_manifest.csv      # 60 份报告清单
│   └── url_validation.csv       # 20 份主链接 HEAD 抽样验证记录
└── reports/                     # 提取/切块/检索/问答评测报告与页面截图
```

`report_manifest.csv` 字段：

`company_name`, `stock_code`, `report_type`, `report_period`, `period_start`, `period_end`, `publication_date`, `source_name`, `source_url`, `source_url_en`, `language`, `currency`, `accounting_standard`, `fiscal_year_end`, `download_status`, `local_path`, `notes`

`download_status` / `local_path` 已在全量下载阶段回填；第一阶段抽样验证记录仍保留在 `url_validation.csv`。

`url_validation.csv` 字段：`company_name`, `report_period`, `source_url`, `http_status`, `content_type`, `is_pdf`, `validation_result`

---

## 七、第一阶段历史建议（仅作背景，最终状态见第九节）

1. **补会计准则确认**：其余 27 份 H 股报告（含友邦保险 6 份）仍标「待核实」，需下载后从「编制基础」章节确认 IFRS / CAS 再回填；已核实为 IFRS 的 3 份无需重复确认。
2. **核实日期差异**：核对中国再保险 2026 年中期报告在公司 IR 网页显示 2026-10-13 的原因（如网页更新时间与首次披露日不同）。
3. **再按清单批量下载**：优先下载近 3 年（2024—2026）报告，使用官方 URL，遵守访问频率限制；PDF 存放于 `data/pdfs/`（已被 `.gitignore` 排除）。
4. **解析质量校验**：对比中文版与英文版关键财务指标（如保险服务收入、净利润），确认口径一致后再进入切分环节；同时核对 PDF 正文标题与清单报告是否一致，弥补本次未下载内容的验证局限。
5. **元数据结构化**：为每份报告补充页码范围、表格清单、auditor、是否为修订版等字段，便于后续定位引用。
6. **建库前先定评测集**：设计 30—50 条覆盖跨报告、跨公司对比的问题，用于后续 RAG 效果评估。
7. **注意可比性**：友邦保险以美元列报，跨公司金额比较需统一币种；不同公司会计政策细节不同，问答回答中应保留来源与口径说明。

---

## 八、合规说明

- 报告下载来源均为交易所官方渠道；未将搜索引擎摘要或第三方转载内容作为下载来源。
- 第一阶段的 HEAD 抽样验证记录保留；全量 PDF 下载阶段另做 SHA256、页数、PDF 头尾与公司/期间身份校验，详见 `reports/download_reports_final_summary.md`。
- 会计准则仅按已核实结果填写，其余标注「待核实」，未自动推断。
- 已复用本机已有的 `XINYUN_API_KEY` 完成真实模型调用（未创建新 Key、未打印或提交 Key）；调用证据见 `reports/xinyun_connectivity_test.md` 与 10 题评测报告。
- 本项目仅在此目录内新增/修改文件，未修改电脑上其他项目；原始数据、历史报告与已建索引在收尾阶段未改动。

---

## 九、最终交付：安装、配置、启动与使用

### 9.1 安装依赖

在本项目根目录执行（模型已随项目放在 `models/bge-small-zh-v1.5/`，无需重新下载）：

```bash
cd "D:\桌面\insurance-financial-rag"
python -m pip install -r requirements.txt
```

### 9.2 配置 API Key（Xinyun）

当前已复用本机已有的 `XINYUN_API_KEY`，配置在 `.env`（已被 `.gitignore` 忽略，未创建新 Key、未提交仓库）。请求地址与模型固定为：

- Base URL：`https://xinyuntoken.com/v1`
- Chat Completions：`https://xinyuntoken.com/v1/chat/completions`
- 模型：`kimi-k3`

Key 只从环境变量或项目 `.env` 读取，禁止写入代码、日志、测试报告或 Git 仓库。如需在新机器配置，可复制 `.env.example` 为 `.env` 并填入**已有** Key；也可用环境变量：

```powershell
$env:XINYUN_API_KEY = "你的已有Key"
```

可选覆盖：`XINYUN_BASE_URL`、`XINYUN_MODEL`；旧 `KIMI_API_KEY` / `MOONSHOT_API_KEY` 仍兼容但未在本项目启用。未配置 Key 时页面只展示检索证据，不虚构回答。

### 9.3 启动页面

```bash
python -m streamlit run app.py --server.port 8501
```

浏览器打开 <http://localhost:8501>，停止服务按 `Ctrl+C`。

### 9.4 使用说明

1. 在输入框输入自然语言问题，例如 `中国平安2025年的净利润是多少？`，点击“提问”。
2. 答案区显示 Xinyun `kimi-k3` 基于检索证据生成的答案；证据不足时模型会明确回答“当前知识库无法确认”。
3. 来源引用区显示公司、报告年份、报告类型、章节、页码；可展开查看原始检索文本。
4. 检索结果区可切换“向量检索（BGE）”“BM25（jieba）”“RRF 融合”，查看排名与得分。
5. 指定公司/年份时严格过滤；未指定时不强行过滤；过滤后无证据会提示“当前知识库无法确认”。
6. 一键演示链接：`http://localhost:8501/?q=%E4%B8%AD%E5%9B%BD%E5%B9%B3%E5%AE%892025%E5%B9%B4%E7%9A%84%E5%87%80%E5%88%A9%E6%B6%A6%E6%98%AF%E5%A4%9A%E5%B0%91%EF%BC%9F&auto=1`。

### 9.5 复跑评测与交付物

```bash
python scripts/run_final_qa_evaluation.py    # 10 题最终评测（含 2 道跨公司题）
python scripts/run_qa_tests.py               # 原 8 题检索测试
```

主要交付物：

- 页面：`app.py`；页面截图：`reports/qa_test_artifacts/qa_page_screenshot.png`
- 10 题评测：`reports/qa_final_test_results_10.md`；题库：`reports/qa_test_questions_10.txt`
- API 连通性证据：`reports/xinyun_connectivity_test.md`；配置模板：`.env.example`
- 一页结论：`reports/project_conclusion_onepage.md`
- 完整性检查：`reports/final_delivery_check.md`；运行说明：`RUN_QA.md`
