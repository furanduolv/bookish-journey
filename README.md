# 书海识类：基于文本分类与检索增强生成的小说推荐助手

一个面向中文网络小说的“类型识别 + 个性化推荐”助手：先判断一本书属于玄幻、都市、历史等哪种类型，再根据用户的一句话需求，从候选书目中找出符合心意的小说，并给出可核对的推荐理由。

代码仓库：https://github.com/furanduolv/bookish-journey

![推荐页面](docs/figures/ui.png)

## 功能

- **13 类小说类型分类**：TF-IDF + 逻辑回归基线，对比中文 RoBERTa 预训练模型微调；页面同时展示两种模型的预测、置信度和 Top-3 概率。
- **自然语言找书**：识别用户需求中的类型和关键词，按类型过滤，再用 TF-IDF 文本相似度、标签匹配和榜单热度排序。
- **对话式推荐**：先从用户需求中抓取关键词，再用一段话复述需求并逐本说明推荐理由；下方卡片给出类型、命中标签、榜单位置和相似度明细。
- **Web 界面**：暖黄色主题，找书/分类双标签页，侧栏可收起为窄导航条、模块默认折叠（窄屏默认收起），对话式回答、推荐卡片、简介展开、历史记录、用户反馈和评测图表。
- **可复现**：数据抓取、清洗划分、TF-IDF 训练、BERT 微调、推荐评测、图表和 Word 报告的全部脚本。

## 数据

- 来源：起点中文网移动端（`m.qidian.com`）公开分类页和书籍页。
- 当前数据集：746 本小说，13 个类型（每类最多 60 本）。
- 类型：玄幻、奇幻、武侠、仙侠、都市、现实、军事、历史、游戏、体育、科幻、悬疑灵异、轻小说。
- 字段：书名、作者、主类型、子类型、标签、简介、状态、最新章节、来源页排名等；详见 [`data/README.md`](data/README.md)。
- 只抓公开书目元数据，不抓正文、付费章节，不绕过登录或验证码；数据仅用于课程研究。
- 分类文本为“书名 + 简介”（不含标签，避免标签泄漏）；推荐文本为“书名 + 标签 + 简介”。
- 按作者分组、按类型分层划分训练/验证/测试，避免同一作者跨集合。

## 实验结果

以下结果由本地脚本生成，数字与 `data/` 下的 JSON/CSV 一致。

### 分类

| 模型 | 准确率 | 宏平均 F1 | 加权 F1 |
| --- | ---: | ---: | ---: |
| TF-IDF + 逻辑回归 | 54.03% | 55.77% | 53.76% |
| 中文 RoBERTa（3 种子平均） | 55.38% | 55.33% | 52.30% |

> TF-IDF 测试结果来自只在 train 上训练的模型，验证集用于选择 C；Web 部署模型在 train+val 上重训。BERT 用 train 训练、val 早停，测试集不参与模型选择。

### 推荐

| 策略 | Genre P@5 | Strict P@5 | MRR | NDCG@5 |
| --- | ---: | ---: | ---: | ---: |
| 仅类型 | 100.00% | 37.78% | 0.4940 | 0.3723 |
| 纯文本 | 38.29% | 36.75% | 0.5537 | 0.3911 |
| 关键词 | 39.49% | 38.46% | 0.5585 | 0.4052 |
| 类型感知 | 100.00% | 92.48% | 0.9915 | 0.9474 |

推荐评测使用测试集书籍的类型和标签自动生成查询，属于自动评测；真实用户分布还需要点击/收藏日志和人工标注。

## 项目结构

```text
novel-genre-assistant/
├─ app.py                         # Web 服务（标准库 http.server + SQLite）
├─ web/                           # 原生 HTML/CSS/JS 前端
├─ novel/
│  ├─ config.py                   # 13 类标签、别名、路径
│  ├─ text.py                     # 文本清洗与 TF-IDF 预处理
│  ├─ classifier.py               # TF-IDF/BERT 推理封装
│  ├─ recommender.py              # 类型识别、关键词抽取、推荐排序
│  └─ llm.py                      # 可选 OpenAI 兼容大模型客户端
├─ data/
│  ├─ README.md                   # 数据来源、字段与合规说明
│  ├─ raw/qidian_books.jsonl      # 抓取的原始书目元数据
│  ├─ books.csv / books.jsonl     # 清洗后的数据（含 split）
│  ├─ books_sample.csv            # 每类 3 本的小样本
│  ├─ index/                      # TF-IDF 推荐索引
│  ├─ eval_* / recommend_*        # 分类、推荐评测结果
│  └─ label_map.json              # 13 类标签映射
├─ models/                        # 训练好的基线、BERT 和索引模型
├─ docs/
│  ├─ figures/                    # 架构图、流程图、评测图、界面截图
│  ├─ 基于文本分类与检索增强生成的小说推荐助手_实验报告.docx
│  └─ 基于文本分类与检索增强生成的小说推荐助手_实验报告.pdf
├─ screenshots/                   # 页面截图
├─ tools/                         # 抓取、清洗、训练、评测、图表、报告脚本
├─ tests/                         # 单元测试
├─ requirements.txt
└─ README.md
```

## 快速开始

本项目本机使用 conda 环境 `C:\Users\lenovo\.conda\envs\gsv`（Python 3.10，PyTorch 2.14.1+cu130，transformers 4.57.6，scikit-learn 1.7.2，jieba，matplotlib/Pillow）。在新环境中可执行：

```bash
python -m pip install -r requirements.txt
```

> 运行 Web、训练和推荐评测需要 `scikit-learn`、`jieba`、`numpy`、`pandas`、`torch`、`transformers`；生成报告需要 `python-docx`。

### 1. 运行 Web

```bash
python app.py --port 8000
```

浏览器打开 `http://127.0.0.1:8000`。如果模型或索引尚未生成，先按下面步骤训练；启动时会自动读取 `models/` 和 `data/index/`。

### 2. 生成数据（已有数据可跳过）

```bash
# 只抓公开书目元数据；已抓过的 book_id 会自动跳过
python tools/crawl_qidian_metadata.py --max-per-genre 60 --subcats 2 --delay 1.0
python tools/prepare_dataset.py
```

都市、轻小说等类型的候选书目较少时，可增加子分类页数量（本项目实际对这两类补充抓取）：

```bash
python tools/crawl_qidian_metadata.py --genres "都市,轻小说" --max-per-genre 90 --subcats 5 --delay 1.0
python tools/prepare_dataset.py
```

### 3. 训练与评测

```bash
# TF-IDF + 逻辑回归基线（自动在验证集选 C，并做 5 折分组交叉验证）
python tools/train_baseline.py

# 中文 RoBERTa 微调（默认 8 层 512 维、3 个种子、6 epoch、lr 5e-5）
python tools/train_bert.py --seeds 42,43,44

# 推荐索引、推荐评测
python tools/build_recommendation_index.py
python tools/evaluate_recommendation.py

# 图表与架构/流程图
python tools/build_figures.py
python tools/build_diagrams.py
```

### 4. 测试

```bash
python -m unittest discover -s tests -v
```

### 5. 生成报告（可选）

报告文件已包含在 `docs/` 中。重新生成时，使用带 `python-docx` 的 Python 运行：

```bash
python tools/build_report.py
```

再用 LibreOffice 将 DOCX 导出为 PDF。本机使用 LibreOffice Kit 的命令示例：

```bash
node "<libreoffice-kit>/lib/cli.js" convert \
  --input "docs/基于文本分类与检索增强生成的小说推荐助手_实验报告.docx" \
  --output "docs/基于文本分类与检索增强生成的小说推荐助手_实验报告.pdf"
```

目录页码可通过 `tools/make_page_map.py` 从 PDF 自动回填。

## 推荐策略

| 模式 | 做法 |
| --- | --- |
| 智能推荐（`genre_aware`） | 先识别类型并过滤候选，再按文本相似度 0.62 + 标签匹配 0.25 + 榜单热度 0.13 排序 |
| 关键词检索（`keyword_only`） | 不限定类型，按文本相似度 0.70 + 标签 0.20 + 热度 0.10 排序 |

类型识别使用 13 类名及其常见别名（如“修仙”对应仙侠、“网游”对应游戏、“末世/机甲”对应科幻）。关键词抽取使用 jieba，并保留“御兽”“系统流”“权谋”等领域词。推荐回答会先列关键词，再逐本说明类型、命中标签、榜单位置和文本相似度等理由；卡片保留同一份理由供展开核对。

## 大模型使用说明

- **TF-IDF + 逻辑回归**：传统分类基线和推荐检索排序。
- **中文 RoBERTa（`uer/chinese_roberta_L-8_H-512`）**：预训练分类模型，微调后用于 13 类分类；它是分类模型，不负责生成推荐文字。
- **OpenAI 兼容大模型接口（可选）**：配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 后，用于把候选书单润色成更自然的对话式回答；未配置时自动使用模板，不发送任何数据。
- **DeepSeek 编程助手**：在开发过程中辅助需求梳理、代码实现、测试和报告初稿；组员负责数据源核对、运行验证、结果检查和最终定稿。报告第 8 章如实说明了这一点。

配置示例：

```bash
set LLM_BASE_URL=https://api.deepseek.com/v1
set LLM_API_KEY=你的key
set LLM_MODEL=deepseek-chat
python app.py --port 8000
```

## 局限

- 数据覆盖起点男生频道 13 个类型，不包含言情、宫斗等女生频道类型；
- 每类最多 60 本，部分类型的公开候选较少；
- 分类只使用书名和简介，没有使用正文；
- 推荐评测是自动生成查询，不是真实用户点击日志；
- BERT 采用 8 层 512 维轻量中文 RoBERTa，未在更大的中文预训练模型上做充分对比；
- 生成式大模型只做了可选接口，没有在真实 API 下做完整对比评测。

## 数据与引用

- 数据来源：起点中文网移动端公开书目页（https://m.qidian.com/）。
- 13 类标签体系参考：ZHAO H, XIE J, YAN Y, et al. A Corpus for Named Entity Recognition in Chinese Novels with Multi-genres[C]//Proceedings of PACLIC, 2023: 398-405.
- 相关数据集：MultiGenre-ChineseNovel（https://github.com/hjzhao73/MultiGenre-ChineseNovel）、GenWebNovel（https://github.com/hjzhao73/GenWebNovel）。
- 本项目中抓取的数据和训练出的模型仅用于课程研究，不用于商业用途；完整数据与模型随课程提交包提供。
