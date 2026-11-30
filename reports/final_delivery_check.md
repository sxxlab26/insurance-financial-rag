# 最终交付完整性检查（Xinyun API 接入后）

- 检查时间：2026-11-30 16:47:00
- 项目路径：`D://桌面//insurance-financial-rag`
- 说明：`.env` 仅检查存在性、长度与指纹一致性，**不读取内容写入报告**。

## 一、交付文件存在性与哈希

| 类别 | 文件 | 大小(B) | SHA256 前16位 | 结果 |
|---|---|---:|---|---|
| 页面 | `app.py` | 5,910 | `e1fd43ab4868066f` | 通过 |
| 页面截图 | `reports/qa_test_artifacts/qa_page_screenshot.png` | 397,897 | `ec75460b30ee7744` | 通过 |
| 最终10题评测 | `reports/qa_final_test_results_10.md` | 39,202 | `3bb344ab35f12c83` | 通过 |
| 10题题库 | `reports/qa_test_questions_10.txt` | 684 | `7c391e7abdfd8071` | 通过 |
| API连通性 | `reports/xinyun_connectivity_test.md` | 650 | `594c88d850ed7090` | 通过 |
| 一页结论 | `reports/project_conclusion_onepage.md` | 3,308 | `cb1590002d71df95` | 通过 |
| 完整性检查 | `reports/final_delivery_check.md` | 本报告 | 自引用 | 生成中 |
| 运行说明 | `RUN_QA.md` | 3,894 | `6eb757ebac2e7b25` | 通过 |
| 项目说明 | `README.md` | 13,073 | `a2eeb8e1dde59d93` | 通过 |
| 依赖清单 | `requirements.txt` | 217 | `9c11dba289038e65` | 通过 |
| 配置模板 | `.env.example` | 284 | `6e388fdc50fc9bcc` | 通过 |
| 检索过滤 | `scripts/hybrid_retrieval.py` | 12,673 | `04095cdce76f12db` | 通过 |
| 证据与API接入 | `scripts/qa_engine.py` | 14,864 | `feaaf894ce8a1e4a` | 通过 |
| 最终评测脚本 | `scripts/run_final_qa_evaluation.py` | 17,257 | `55a8febbda1d473d` | 通过 |
| 8题测试脚本 | `scripts/run_qa_tests.py` | 9,326 | `18a351c4d47ca659` | 通过 |
| 截图脚本 | `scripts/capture_qa_screenshot.py` | 3,886 | `0241c2dceda39158` | 通过 |
| 向量索引 | `data/index/vector/faiss.index` | 47,128,621 | `8f367182539ef76f` | 通过 |
| 向量映射 | `data/index/vector/chunk_map.jsonl` | 43,379,224 | `f01083e69f4ea3ab` | 通过 |
| BM25索引 | `data/index/bm25/bm25.pkl` | 72,321,682 | `f414298708b54cd3` | 通过 |
| BM25映射 | `data/index/bm25/chunk_map.jsonl` | 43,379,224 | `f01083e69f4ea3ab` | 通过 |
| 本地模型 | `models/bge-small-zh-v1.5/config.json` | 776 | `3853a7979202c348` | 通过 |
| 8题历史报告 | `reports/qa_test_results.md` | 13,405 | `c325b9b454ab51b6` | 通过 |
| PPT差距审计 | `reports/ppt_assignment_gap_audit.md` | 16,146 | `e41a3276bca69a59` | 通过 |

## 二、API 与评测检查

| 检查项 | 结果 | 说明 |
|---|---|---|
| 旧 Key 复用 | 通过 | 长度 51，指纹 46645b4bed82；与本机旧配置一致；未创建新 Key |
| .env 被 Git 忽略 | 通过 | `.gitignore` 含 `.env`，并放行 `.env.example` |
| API 连通性报告 | 通过 | `reports/xinyun_connectivity_test.md`，返回模型 kimi-k3 |
| 10 题题库 | 通过 | 10 题，含 2 道跨公司题 |
| 10 题真实调用 | 通过 | 10/10 状态 ok，响应ID记录 10 条 |
| 页码准确性 | 通过 | 汇总表中页码通过项 10 |
| 数字核验 | 通过 | 10 题数字核验列均为“通过” |
| Python 源码语法 | 通过 | app.py + scripts/*.py |
| 页面截图 | 通过 | 1574×2731 px（沿用已验证截图；本次新截图捕获受本机策略限制未覆盖） |
| 疑似 Key 字符串扫描 | 通过 | 未发现 |

## 三、只读约束

- 基线文件 408 个；发生变化 3 个：['scripts/hybrid_retrieval.py', 'README.md', '.gitignore']。
- 预期变更：['README.md', 'scripts/hybrid_retrieval.py', '.gitignore']（.gitignore 仅新增 `!.env.example` 例外）；非预期变更：无。
- `data/` 原始数据、切块、索引文件哈希未变；历史报告未改动。

## 四、结论

全部检查通过，最终交付文件可用。
