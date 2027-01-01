# 数据说明

## 来源

本项目的数据来自起点中文网移动端（`m.qidian.com`）的公开分类页与书籍页。只收集公开的书目元数据，不抓取正文、付费章节，也不绕过登录或验证码。

13 个类型沿用多体裁中文小说语料库 MultiGenre-ChineseNovel 的分类体系：

玄幻、奇幻、武侠、仙侠、都市、现实、军事、历史、游戏、体育、科幻、悬疑灵异、轻小说。

当前数据快照：原始记录 860 条（都市、轻小说各补采到 100 条，其余 11 类各 60 条）；清洗后 746 条，13 个类型，每类 53–60 条；训练/验证/测试为 514/108/124 条；按作者分组后三个集合的作者无重叠。

## 采集

抓取脚本：`tools/crawl_qidian_metadata.py`

```bash
python tools/crawl_qidian_metadata.py --max-per-genre 60 --subcats 2 --delay 1.0
```

都市、轻小说等候选较少的类型可补充抓取更多子分类页：

```bash
python tools/crawl_qidian_metadata.py --genres "都市,轻小说" --max-per-genre 90 --subcats 5 --delay 1.0
```

脚本会：

1. 从每个类型的主分类页和若干子分类页收集书目；候选较少的类型可增加子分类页数量；
2. 抓取书籍页 JSON-LD 与页面中的书名、作者、主类型、子类型、标签、简介、状态、最新章节等字段；
3. 以约 1 秒间隔请求，支持断点续抓（已抓过的 `book_id` 会跳过）。

字段说明：

| 字段 | 说明 |
| --- | --- |
| `book_id` | 起点书籍 ID |
| `title` | 书名 |
| `author` | 作者 |
| `genre` | 主类型（13 类标签之一） |
| `subgenre` | 起点子类型 |
| `tags` | 标签列表 |
| `description` | 简介/摘要 |
| `status` | 连载/完结 |
| `latest_chapter` | 最新章节 |
| `source_category` / `source_subcategory` | 采集来源分类 |
| `source_rank` | 来源分类页中的位置 |
| `url` | 起点书籍页面 |

## 清洗与划分

`tools/prepare_dataset.py` 完成：

- NFKC 规范化、空白清理、无效简介过滤；
- 按 `book_id` 和书名去重；
- 每个主类型最多保留 60 本；
- 生成分类文本 `text = 书名 + 简介`（不含类型/子类型/标签，避免标签泄漏）；
- 生成推荐文本 `rec_text = 书名 + 标签 + 简介`；
- 按作者分组、按类型分层，划分为约 70%/15%/15% 的训练/验证/测试集；
- 输出 `books.csv`、`books.jsonl`、`dataset_summary.json`、`label_map.json` 和 `books_sample.csv`。

`books_sample.csv` 可用于快速查看数据格式；完整数据由抓取脚本生成。

## 合规说明

- 只抓取公开书目元数据，不抓取正文；
- 不访问 `/so/`、CSS/JS、`/webcommon/`、`/majax/` 等 robots.txt 禁止的路径；
- 不绕过登录、验证码或付费章节；
- 数据仅用于课程研究，不用于商业用途；
- 引用相关研究：

```text
ZHAO H, XIE J, YAN Y, et al. A Corpus for Named Entity Recognition in Chinese Novels with Multi-genres[C]//Proceedings of PACLIC, 2023: 398-405.
```

起点中文网：https://www.qidian.com/
