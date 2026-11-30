# 混合检索索引 · 环境与模型检查报告

- 检查时间：2026-11-27
- 项目路径：`D:\桌面\insurance-financial-rag`
- 检查性质：**只读**。未安装任何依赖、未下载任何模型、未建立任何索引、未修改任何文件。
- 结论：**存在依赖缺失、模型未下载、显存/内存不足问题，按用户要求先报告，不擅自安装、下载或切换方案。**

---

## 一、Python 与依赖

- Python 3.13.14（Windows 11 x64）

| 依赖 | 状态 | 说明 |
|---|---|---|
| numpy | 已安装 2.5.5 | 可用 |
| psutil | 已安装 7.2.2 | 可用 |
| torch | **缺失** | PyPI 有 2.15.0，支持 Python 3.13 |
| transformers | **缺失** | PyPI 有 5.24.1 |
| sentence-transformers | **缺失** | PyPI 有 6.3.0 |
| faiss / faiss-cpu | **缺失** | PyPI 有 faiss-cpu 1.16.0 |
| jieba | **缺失** | PyPI 有 0.42.1 |
| rank-bm25 | **缺失** | PyPI 有 0.2.2 |
| FlagEmbedding | **缺失** | 可选，BGE-M3 也可用 sentence-transformers 直接加载 |

> 所有必需依赖均可从 PyPI 安装（pip 源可达，无报错）。但当前一个都没装。

## 二、Embedding 模型状态

- 本地**无任何** HuggingFace / ModelScope 模型缓存（`~/.cache/huggingface`、`~/.cache/modelscope` 均不存在）。
- `BAAI/bge-m3` 未下载；官方权重 `pytorch_model.bin` = **2.27 GB**（2024-07-03 版），另需 tokenizer 等小文件。
- 网络可达 HuggingFace（HEAD 请求返回 200），下载本身可行。

## 三、硬件资源

| 资源 | 实测 | 影响 |
|---|---|---|
| GPU | NVIDIA GeForce MX350，显存 **2 GB**（可用 1.98 GB） | 入门级老卡、无 Tensor Core。装不下 fp32 BGE-M3（2.27 GB）；fp16 约 1.13 GB 勉强可放，但算力弱 |
| 内存 | 共 16.9 GB，**当前可用仅 3.8 GB** | 加载 fp32 模型后仅剩约 1.5 GB，23000+ 块批处理有 OOM 风险 |
| 磁盘 | C 盘余 27.2 GB，D 盘余 155.4 GB | 空间充足，可容纳依赖与模型 |

## 四、切块数据规模（只读核对）

| 数据 | 记录数 | 关键字段 |
|---|---:|---|
| `text_chunks.jsonl` | 22,390 | `numeric_reliability`：reliable 21,475 / unreliable 915 |
| `table_chunks.jsonl` | 1,264 | `retrieval_eligible`：true 622 / false 642；质量：通过 622 / 待人工检查 642 |
| 预计向量化总量 | **23,012 块** | 正文全量 + 仅合格表格 |
| chunk_id 唯一性 | 通过 | 两类文件内均无重复 |
| `data/index/` | 不存在 | 需新建 |

- 筛选规则已确认可执行：正文全量入检索（保留 `numeric_reliability`），表格仅 `retrieval_eligible=true` 入检索。
- 待人工检查表格（642 块）不会入索引；unreliable 正文块（915 块）会保留在一般文本检索中，但需在结果标注"不可作为可靠财务数字证据"。
- 中国太平等无合格表格的覆盖缺口，将在统计报告中如实保留，不假设其无财务表格。

## 五、关键风险

1. **显存不足**：MX350 2 GB 无法承载 fp32 BGE-M3，GPU 路径基本不可用。
2. **内存吃紧**：可用仅 3.8 GB，CPU 加载 2.27 GB 模型后批处理能力有限。
3. **向量化耗时长**：约 23,000 块在 CPU 上用 BGE-M3 逐块编码，预计数小时级别。
4. **依赖需全新安装**：torch 等核心库均未安装，属于首次搭建。

## 六、用户决策（2026-11-27）

- **执行授权：暂不执行**。保持现状，本轮不进行任何依赖安装、模型下载或索引构建。
- **向量化策略（备用，仅记录未落地）**：CPU 分批。若后续授权执行，按此策略在有更小 batch + 分批落盘的前提下进行，避免 3.8 GB 可用内存下 OOM。

### 当前阻塞项（后续恢复执行的前置条件）

1. 安装 CPU 版依赖：torch、transformers、sentence-transformers、faiss-cpu、jieba、rank-bm25。
2. 下载 BGE-M3 权重（2.27 GB）及 tokenizer。
3. 确认向量化在 3.8 GB 可用内存下可稳定运行（建议小 batch + 分批落盘）。

> 上述三项在用户明确授权前均不执行。本阶段产物仅为本报告；未新增脚本、未建 `data/index/`、未修改任何切块或历史数据、未调用任何 API。
