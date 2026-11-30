# 保险财报 RAG 问答页面运行说明

## 1. 环境准备

项目使用已构建好的本地索引与本地模型，不需要重新下载 PDF、重新切块或重建索引。

- Python 3.10+（当前环境 3.13 可用）
- 已安装：`faiss-cpu`、`sentence-transformers`、`jieba`、`rank-bm25`
- 页面依赖：`streamlit`

如未安装页面依赖：

```bash
python -m pip install streamlit
```

## 2. 启动页面

在项目根目录执行：

```bash
cd "D:\桌面\insurance-financial-rag"
python -m streamlit run app.py --server.port 8501
```

浏览器打开：<http://localhost:8501>

停止服务：在终端按 `Ctrl+C`。

### 一键演示链接

页面支持 URL 预填问题并自动提问，便于演示：

```text
http://localhost:8501/?q=%E4%B8%AD%E5%9B%BD%E5%B9%B3%E5%AE%892025%E5%B9%B4%E7%9A%84%E5%87%80%E5%88%A9%E6%B6%A6%E6%98%AF%E5%A4%9A%E5%B0%91%EF%BC%9F&auto=1
```

即“中国平安2025年的净利润是多少？”。

## 3. 接入 Xinyun API（`kimi-k3`）

已复用本机已有的 `XINYUN_API_KEY`，写入项目 `.env`（已被 `.gitignore` 忽略）。未创建新 Key，代码中不写入 Key，页面/日志/报告也不显示 Key。

- Base URL：`https://xinyuntoken.com/v1`
- Chat Completions：`https://xinyuntoken.com/v1/chat/completions`
- 模型：`kimi-k3`
- 配置模板：`.env.example`（复制为 `.env` 并填入已有 Key）

也可通过环境变量提供（PowerShell）：

```powershell
$env:XINYUN_API_KEY = "你的已有Key"
python -m streamlit run app.py --server.port 8501
```

可选覆盖：`XINYUN_BASE_URL`、`XINYUN_MODEL`。旧 `KIMI_API_KEY` / `MOONSHOT_API_KEY` 仍兼容但未启用。未配置 Key 时页面仍展示检索证据，不虚构回答。

## 4. 演示一次完整问答

1. 打开页面，确认顶部显示索引文档数（23,012）和 API 状态。
2. 在输入框输入：`中国平安2025年的净利润是多少？`
3. 点击“提问”。
4. 依次查看：
   - **答案区**：当前显示 Xinyun `kimi-k3` 基于证据的回答；证据不足时模型会回答“当前知识库无法确认”。
   - **来源引用区**：公司、报告年份、报告类型、章节、页码；展开可看原始检索文本。
   - **检索结果区**：三个标签页分别显示向量、BM25、RRF 的排名与得分。
5. 再试 `众安在线的保险服务收入主要来自哪些业务？`，可见首位结果已锁定众安在线，不再串到中国人保。
6. 试 `中国平安2099年的净利润是多少？`，可见严格过滤后无证据并提示“当前知识库无法确认”，不会放宽条件。

## 5. 批量测试

```bash
python scripts/run_qa_tests.py
```

结果写入 `reports/qa_test_results.md`。配置 Key 后如需额外验证模型链：

```bash
python scripts/run_qa_tests.py --llm
```

按老师 PPT 口径的 10 题最终评测（含 2 道跨公司题）：

```bash
python scripts/run_final_qa_evaluation.py
```

结果写入 `reports/qa_final_test_results_10.md`。当前已配置 Xinyun Key，脚本会实际调用 `kimi-k3` 并记录响应 ID、用量、数字与页码核验；无 Key 时不生成模型答案。

页面运行截图：`reports/qa_test_artifacts/qa_page_screenshot.png`。
如需重新截图（先启动页面服务）：`python scripts/capture_qa_screenshot.py`。

## 6. 安全约束

- 公司/年份/报告类型显式指定时在候选阶段严格过滤，未指定时不强行过滤。
- 页码只取原始元数据：正文用 `page_number`，表格用 `page_numbers`；两者缺失显示“页码缺失（不伪造）”。
- `numeric_reliability=unreliable` 的正文块只作背景，不能确认财务数字；待人工检查/剔除表格不能作为证据。
- 模型回答中的数字若无法逐字在可靠证据原文中找到，则不展示模型原文。
- 原始 PDF、切块数据、历史报告与已建索引均未被修改。
