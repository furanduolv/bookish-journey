# -*- coding: utf-8 -*-
"""生成《基于文本分类与检索增强生成的小说推荐助手》实验报告 Word。"""
import csv
import json
import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "docs", "templates", "人工智能课程报告模板.docx")
OUT_DOCX = os.path.join(ROOT, "docs", "基于文本分类与检索增强生成的小说推荐助手_实验报告.docx")
FIG = os.path.join(ROOT, "docs", "figures")
PAGE_MAP_PATH = os.path.join(ROOT, "docs", "page_map.json")
TOTAL_PAGES_PATH = os.path.join(ROOT, "docs", "total_pages.txt")


def load_json(name):
    path = os.path.join(ROOT, "data", name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


SUMMARY = load_json("dataset_summary.json")
BASE = load_json("baseline_metrics.json")
BERT = load_json("bert_metrics.json")
REC = load_json("recommend_eval_summary.json")
REC_MODES = {m.get("mode"): m for m in REC.get("modes", []) if isinstance(m, dict)}
GA = REC_MODES.get("genre_aware", {})
LABELS = SUMMARY.get("genres", [])


def read_per_class(name):
    path = os.path.join(ROOT, "data", name)
    rows = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                rows[row["genre"]] = row
    return rows


BASE_PER = read_per_class("baseline_per_class_f1.csv")
BERT_PER = read_per_class("bert_per_class_f1.csv")


def pct(x):
    return f"{x * 100:.2f}%"


def load_template():
    doc = Document(TEMPLATE)
    body = doc.element.body
    for child in list(body):
        if child.tag.endswith("sectPr"):
            continue
        body.remove(child)

    # 章节标题用模板的 Heading 1 自动编号；参考文献/附录用不编号的同款标题
    from docx.enum.style import WD_STYLE_TYPE
    if "Unnumbered Heading 1" not in [s.name for s in doc.styles]:
        st = doc.styles.add_style("Unnumbered Heading 1", WD_STYLE_TYPE.PARAGRAPH)
        st.base_style = doc.styles["Normal"]
        st.font.name = "黑体"
        st.font.size = Pt(15)
        st.font.bold = True
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        st.paragraph_format.space_before = Pt(12)
        st.paragraph_format.space_after = Pt(6)

    # 关闭“对齐到网格”，避免 1.5 倍行距被文档网格放大
    def snap_off(style):
        pPr = style.element.pPr
        if pPr is None or pPr.find(qn("w:snapToGrid")) is not None:
            return
        snap = OxmlElement("w:snapToGrid")
        snap.set(qn("w:val"), "0")
        idx = len(pPr)
        for tag in ["w:spacing", "w:ind", "w:jc", "w:rPr"]:
            el = pPr.find(qn(tag))
            if el is not None:
                idx = list(pPr).index(el)
                break
        pPr.insert(idx, snap)

    for name in ["main", "toc 1", "toc 2", "Caption", "code",
                 "Heading 1", "Heading 2", "Unnumbered Heading 1"]:
        try:
            snap_off(doc.styles[name])
        except Exception:
            pass
    return doc


def set_first_page_footer_empty(doc):
    sec = doc.sections[-1]
    sec.different_first_page_header_footer = True
    for part in (sec.first_page_header, sec.first_page_footer):
        try:
            part.is_linked_to_previous = False
            for child in list(part._element):
                part._element.remove(child)
            part.add_paragraph()
        except Exception:
            pass


def add_header(doc):
    sec = doc.sections[-1]
    sec.header.is_linked_to_previous = False
    header = sec.header
    for p in list(header.paragraphs):
        p._element.getparent().remove(p._element)
    p = header.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("书海识类  基于文本分类与检索增强生成的小说推荐助手")
    r.font.name = "宋体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    r.font.size = Pt(9)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    pBdr.append(bottom)
    jc = pPr.find(qn("w:jc"))
    if jc is not None:
        jc.addprevious(pBdr)
    else:
        pPr.append(pBdr)


def set_total_pages(doc, total):
    """把页脚里的“共 X 页”替换成实际页数。"""
    for sec in doc.sections:
        for ftr in (sec.footer, sec.first_page_footer):
            try:
                for t in ftr._element.iter(qn("w:t")):
                    if t.text and "共 X 页" in t.text:
                        t.text = t.text.replace("共 X 页", f"共 {total} 页")
            except Exception:
                pass


def add_cover(doc):
    def cp(text, font_name="黑体", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
           space_after=6):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_after = Pt(space_after)
        r = p.add_run(text)
        r.font.name = font_name
        r._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
        r.font.size = Pt(size)
        r.bold = bold
        return p

    cp("长 沙 理 工 大 学", "隶书", 22)
    cp("《人工智能高级》", "隶书", 22)
    for _ in range(2):
        cp("", size=12, space_after=0)
    cp("书海识类", "黑体", 18)
    cp("基于文本分类与检索增强生成的小说推荐助手设计与实现", "黑体", 17)
    for _ in range(3):
        cp("", size=12, space_after=0)

    def info(line):
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.tab_stops.add_tab_stop(Cm(7.5))
        r = p.add_run(line)
        r.font.name = "黑体"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        r.font.size = Pt(14)
        r.bold = True

    info("学    院    计算机学院\t专    业  数据科学与大数据技术")
    info("班    级    大数据2201班\t指导教师  ____________")
    info("姓    名    曾志雄（队长）\t学    号  202508170239")
    info("姓    名    成员二\t学    号  ____________")
    info("姓    名    成员三\t学    号  ____________")
    info("课程成绩    ________\t完成日期  2026年12月31日")
    doc.add_page_break()


def add_abstract(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("基于文本分类与检索增强生成的小说推荐助手设计与实现")
    r.font.name = "黑体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    r.font.size = Pt(16)
    r.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("摘要")
    r.font.name = "黑体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    r.font.size = Pt(16)
    r.bold = True

    n_books = SUMMARY.get("total", 0)
    base_acc = BASE.get("test_accuracy", 0)
    base_f1 = BASE.get("test_macro_f1", 0)
    bert_acc = BERT.get("test_accuracy_mean", 0)
    bert_f1 = BERT.get("test_macro_f1_mean", 0)
    rec_n = REC.get("num_queries", 0)
    ga_p5 = GA.get("genre_precision5", 0)
    ga_mrr = GA.get("mrr", 0)
    ga_ndcg = GA.get("ndcg5", 0)
    abstract = (
        "针对网文数量多、类型杂、读者难以按类型和偏好快速选书的问题，本文设计并实现了一个基于文本分类与检索增强生成的小说推荐助手。"
        f"系统从起点中文网移动端公开书目页抓取 13 个类型、{n_books} 本小说的书名、作者、类型、标签和简介等元数据，"
        "完成清洗、去重、按作者分组的 70%/15%/15% 数据划分；分类模块比较 TF-IDF + 逻辑回归基线和中文 RoBERTa 预训练模型微调，"
        f"测试集上 TF-IDF 的准确率为 {pct(base_acc)}、宏平均 F1 为 {pct(base_f1)}，"
        f"RoBERTa 的准确率为 {pct(bert_acc)}、宏平均 F1 为 {pct(bert_f1)}。"
        "推荐模块先用规则识别用户需求中的类型和关键词，再在候选小说中按文本相似度、标签匹配和榜单热度排序；"
        "回答会以一段对话式文字复述需求、列出关键词并逐本说明推荐理由，可由模板生成，也可调用可选的 OpenAI 兼容大模型接口润色。"
        "前端使用原生 HTML/CSS/JavaScript，后端使用 Python 标准库 HTTP 服务和 SQLite 保存历史记录。"
        f"在 {rec_n} 个测试查询上，类型感知推荐的 Genre P@5 为 {pct(ga_p5)}、MRR 为 {ga_mrr:.4f}、NDCG@5 为 {ga_ndcg:.4f}。"
        "系统结构清晰、可在普通笔记本上运行，为网文类型识别和个性化推荐提供了一个可复现的课程项目示例。"
    )
    pa = doc.add_paragraph(abstract, style="main")
    pa.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pk = doc.add_paragraph("关键词：文本分类；预训练语言模型；检索增强生成；小说推荐；个性化推荐", style="main")
    pk.alignment = WD_ALIGN_PARAGRAPH.LEFT
    doc.add_page_break()


TOC_ENTRIES = [
    (1, "1", "绪论"),
    (2, "1.1", "小组成员及任务分配说明"),
    (2, "1.2", "项目背景与意义"),
    (2, "1.3", "本文主要内容"),
    (2, "1.4", "设计平台"),
    (1, "2", "主要技术"),
    (2, "2.1", "文本分类与 TF-IDF"),
    (2, "2.2", "预训练语言模型与 BERT"),
    (2, "2.3", "检索与排序"),
    (2, "2.4", "大模型接口与降级策略"),
    (1, "3", "需求分析"),
    (2, "3.1", "可行性分析"),
    (2, "3.2", "业务流程"),
    (2, "3.3", "功能需求"),
    (2, "3.4", "非功能需求"),
    (1, "4", "总体设计"),
    (2, "4.1", "项目总体架构"),
    (2, "4.2", "项目功能模块"),
    (1, "5", "前后端及数据可视化模块设计与实现"),
    (2, "5.1", "页面结构与交互"),
    (2, "5.2", "后端接口与历史记录"),
    (2, "5.3", "数据可视化"),
    (1, "6", "数据采集、分析及预处理模块设计与实现"),
    (2, "6.1", "数据来源与采集"),
    (2, "6.2", "清洗与去重"),
    (2, "6.3", "数据划分与统计"),
    (2, "6.4", "标签体系"),
    (1, "7", "人工智能算法模块设计与实现"),
    (2, "7.1", "问题定义与总体流程"),
    (2, "7.2", "TF-IDF 与逻辑回归基线"),
    (2, "7.3", "BERT 预训练模型微调"),
    (2, "7.4", "个性化推荐算法"),
    (2, "7.5", "评测方法与结果"),
    (1, "8", "大模型使用情况说明"),
    (2, "8.1", "使用的工具及其职责"),
    (2, "8.2", "具体使用环节与提问示例"),
    (2, "8.3", "大模型辅助的占比与实际分工"),
    (2, "8.4", "使用中的收获与问题"),
    (1, "9", "总结与展望"),
    (2, "9.1", "实验结论"),
    (2, "9.2", "遇到的问题与改进方向"),
    (1, "", "参考文献"),
    (1, "", "附录 部分代码"),
]


def add_toc(doc):
    page_map = {}
    if os.path.exists(PAGE_MAP_PATH):
        with open(PAGE_MAP_PATH, encoding="utf-8") as f:
            page_map = json.load(f)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("目  录")
    r.font.name = "黑体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    r.font.size = Pt(18)
    r.bold = True
    for level, num, title in TOC_ENTRIES:
        key = f"{num} {title}".strip()
        page = page_map.get(key, "0")
        style = "toc 1" if level == 1 else "toc 2"
        doc.add_paragraph(f"{key}\t{page}", style=style)
    doc.add_page_break()


def h1(doc, title, first=False):
    p = doc.add_paragraph(title, style="Heading 1")
    if not first:
        p.paragraph_format.page_break_before = True


def h1_unnumbered(doc, title):
    p = doc.add_paragraph(title, style="Unnumbered Heading 1")
    p.paragraph_format.page_break_before = True


def h2(doc, title):
    doc.add_paragraph(title, style="Heading 2")


def body(doc, text):
    p = doc.add_paragraph(text, style="main")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def item(doc, text):
    p = doc.add_paragraph(text, style="main")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def caption(doc, text, keep_with_next=False):
    p = doc.add_paragraph(text, style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if keep_with_next:
        p.paragraph_format.keep_with_next = True
    return p


def figure(doc, fname, cap, width_cm=14.0, keep_with_next=False):
    p = doc.add_paragraph(style="main")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.add_run().add_picture(os.path.join(FIG, fname), width=Cm(width_cm))
    if keep_with_next:
        p.paragraph_format.keep_with_next = True
    caption(doc, cap)


def table(doc, headers, rows, cap, widths=None, font_size=9):
    caption(doc, cap, keep_with_next=True)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(h))
        r.font.name = "宋体"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        r.font.size = Pt(font_size)
        r.bold = True
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(v))
            r.font.name = "宋体"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
            r.font.size = Pt(font_size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    # Keep rows intact across pages and repeat the header if a table splits.
    for row in t.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
    header_trPr = t.rows[0]._tr.get_or_add_trPr()
    header_trPr.append(OxmlElement("w:tblHeader"))


# -*- coding: utf-8 -*-
"""Report body for the novel genre classification and recommendation report.

This file is concatenated after the helper functions in build_report.py.
"""


def build_body(doc):
    n_books = SUMMARY.get("total", 0)
    n_genres = SUMMARY.get("num_genres", len(LABELS))
    avg_chars = SUMMARY.get("avg_description_chars", 0)
    total_chars = SUMMARY.get("total_description_chars", 0)
    base_acc = BASE.get("test_accuracy", 0)
    base_f1 = BASE.get("test_macro_f1", 0)
    base_wf1 = BASE.get("test_weighted_f1", 0)
    base_cv_acc = BASE.get("cv_mean_accuracy", 0)
    base_cv_f1 = BASE.get("cv_mean_macro_f1", 0)
    base_c = BASE.get("best_C", "-")
    base_lat = BASE.get("inference_ms_per_item", 0)
    bert_acc = BERT.get("test_accuracy_mean", 0)
    bert_acc_std = BERT.get("test_accuracy_std", 0)
    bert_f1 = BERT.get("test_macro_f1_mean", 0)
    bert_f1_std = BERT.get("test_macro_f1_std", 0)
    bert_wf1 = BERT.get("test_weighted_f1_mean", 0)
    bert_lat = BERT.get("inference_ms_per_item", 0)
    bert_model = BERT.get("model", "uer/chinese_roberta_L-8_H-512")
    bert_params = BERT.get("trainable_parameters", 0)
    bert_params_text = f"{int(bert_params):,}" if isinstance(bert_params, (int, float)) and bert_params else "-"
    if "L-8_H-512" in bert_model:
        bert_layers, bert_hidden, bert_size = 8, 512, "约 146 MB"
    elif "L-4_H-256" in bert_model:
        bert_layers, bert_hidden, bert_size = 4, 256, "约 35 MB"
    else:
        bert_layers, bert_hidden, bert_size = "未知", "未知", "未知"
    bert_lr = BERT.get("learning_rate", 5e-5)
    bert_fp16 = bool(BERT.get("use_fp16", False))
    fp16_text = "GPU 上使用半精度" if bert_fp16 else "GPU 上训练（关闭半精度以保证稳定）"
    seeds = BERT.get("seeds", [])
    rec_n = REC.get("num_queries", 0)
    ga_p5 = GA.get("genre_precision5", 0)
    ga_tag = GA.get("tag_match5", 0)
    ga_p = GA.get("precision5", 0)
    ga_recall = GA.get("recall5", 0)
    ga_mrr = GA.get("mrr", 0)
    ga_ndcg = GA.get("ndcg5", 0)
    ga_lat = GA.get("latency_ms", 0)
    kw = REC_MODES.get("keyword_only", {})
    tfidf_only = REC_MODES.get("tfidf_only", {})
    genre_only = REC_MODES.get("genre_only", {})
    f1_diff = (bert_f1 - base_f1) * 100
    f1_cmp = f"高 {abs(f1_diff):.2f} 个百分点" if f1_diff >= 0 else f"低 {abs(f1_diff):.2f} 个百分点"
    acc_diff = (bert_acc - base_acc) * 100
    acc_cmp = f"高 {abs(acc_diff):.2f} 个百分点" if acc_diff >= 0 else f"低 {abs(acc_diff):.2f} 个百分点"

    # 1 绪论
    h1(doc, "绪论", first=True)
    h2(doc, "小组成员及任务分配说明")
    body(doc, "小组成员：曾志雄（队长，202508170239）、成员二（学号待填）、成员三（学号待填）。")
    body(doc, "任务分配如下：")
    item(doc, "（1）曾志雄：负责选题与总体方案、数据采集与清洗、分类与推荐算法、Web 前后端、实验分析和报告统稿。")
    item(doc, "（2）成员二：负责数据源核对、书目字段检查、标签体系整理、测试集抽查和系统测试。")
    item(doc, "（3）成员三：负责界面体验检查、评测数据复核、参考文献与报告格式校对。")
    body(doc, "代码仓库：https://github.com/furanduolv/bookish-journey。")
    table(doc, ["成员", "学号", "主要任务"], [
        ["曾志雄（队长）", "202508170239", "总体方案、数据采集、分类与推荐、前后端、实验分析、报告统稿"],
        ["成员二", "待填", "数据源核对、字段检查、标签整理、测试集抽查、系统测试"],
        ["成员三", "待填", "界面检查、评测复核、参考文献与格式校对"],
    ], "表 1-1  小组成员与任务分配", widths=[3.5, 3.0, 9.0])

    h2(doc, "项目背景与意义")
    body(doc, "网络小说数量庞大、类型繁多，读者面对大量书名和简介时，往往需要先确认“这是什么类型”，再判断“是否符合自己的口味”。传统榜单只能按热度排序，关键词搜索只能匹配书名或简介中的字面词，难以同时处理“类型偏好”和“内容偏好”。例如，读者说“想看轻松搞笑、节奏快的都市异能文”，系统需要先识别“都市”类型，再在都市类中找到带有“轻松”“搞笑”“异能”等特征的作品。")
    body(doc, "文本分类可以把书名和简介映射到类型标签，个性化推荐则可以根据用户需求对候选小说排序。预训练语言模型的出现，使中文文本分类不再必须从零训练；检索与排序技术则可以在不调用大模型的情况下完成候选筛选。把两者结合，可以构建一个结构清晰、可解释、可离线运行的找书助手。")
    body(doc, "本项目以起点中文网移动端公开书目页为数据源，抓取 13 个类型的书名、作者、类型、子类型、标签和简介等元数据，比较 TF-IDF + 逻辑回归与中文 RoBERTa 预训练模型微调的分类效果，并实现一个根据用户需求推荐小说的 Web 助手。项目既可作为课程中的文本分类与推荐系统案例，也可以作为检索增强生成（RAG）思想的轻量化实践。")

    h2(doc, "本文主要内容")
    body(doc, "本文完成的主要工作包括：（1）从起点移动端公开书目页抓取 13 个类型的小说元数据，完成清洗、去重、按作者分组的数据划分和统计；（2）实现 TF-IDF + 逻辑回归分类基线，并在验证集上选择正则化参数；（3）微调中文 RoBERTa 预训练模型，用 3 个随机种子与 TF-IDF 做对比；（4）实现基于类型识别、关键词抽取、TF-IDF 检索、标签匹配和榜单热度的个性化推荐；（5）实现 Web 前端、后端 API、SQLite 历史记录和用户反馈；（6）构造推荐评测查询，比较四种推荐策略；（7）整理可复现代码、README、测试和实验报告。")

    h2(doc, "设计平台")
    body(doc, "实验在 Windows 11 笔记本上完成，GPU 为 NVIDIA GeForce RTX 5070 Laptop（8 GB 显存）。Python 使用 conda 环境中的 3.10.22，PyTorch 2.14.1+cu130，transformers 4.57.6，scikit-learn 1.7.2，jieba 分词和 SQLite。Web 服务使用 Python 标准库 ThreadingHTTPServer；前端使用原生 HTML/CSS/JavaScript；图表使用 matplotlib；报告使用 python-docx 生成。分类实验不需要从零下载大模型权重，预训练模型采用 Hugging Face 上的轻量中文 RoBERTa。")

    # 2 主要技术
    h1(doc, "主要技术")
    h2(doc, "文本分类与 TF-IDF")
    body(doc, "文本分类的目标是学习一个从文本到类别标签的映射。经典的词袋模型把文本表示为词项向量，TF-IDF 用词频和逆文档频率的乘积衡量词项重要性，并对向量做 L2 归一化[1]。对于中文文本，分词质量会直接影响词项质量；本项目在基线中使用字符 n-gram（1 到 3 元）作为特征，避免依赖分词器，同时保留英文、数字和标点中的部分模式。")
    body(doc, "分类器采用逻辑回归。对于 13 个类别，逻辑回归学习每个类别的线性评分，再通过 softmax 得到类别概率。它训练快、可解释、对高维稀疏的 TF-IDF 特征比较稳定，适合作为基线。为了防止模型记住类型标签，分类文本只使用书名和简介，不使用类型、子类型、来源分类或标签字段。")
    body(doc, "TF-IDF 的向量维度由字符 n-gram 的词表决定。项目设置最大特征数为 30000、最小文档频率为 2，并对词频做次线性处理。正则化参数 C 在 0.25、0.5、1、2、4、8 中选择，选择依据是验证集宏平均 F1。为了避免同一作者同时出现在训练集和测试集，数据按作者分组切分；同时用 5 折分组交叉验证检查基线稳定性。")

    h2(doc, "预训练语言模型与 BERT")
    body(doc, "BERT 使用 Transformer 编码器，通过掩码语言模型和下一句预测在大规模语料上预训练[2]。与 TF-IDF 不同，BERT 的每个 token 表示都包含上下文信息，因此可以区分“异能”“御兽”“权谋”等词在不同语境中的含义。RoBERTa 在 BERT 的基础上采用动态掩码、去掉下一句预测等改进[3]，中文 RoBERTa 通常使用全词掩码和更大的中文语料。")
    body(doc, f"本项目采用轻量中文 RoBERTa {bert_model}。该模型有 {bert_layers} 层 Transformer、隐藏维度 {bert_hidden}，权重文件{bert_size}，适合在消费级 GPU 上快速微调。微调时在模型顶部加一个 13 类分类头，最大输入长度为 256，批量大小为 {BERT.get('batch_size', 16)}，学习率为 {bert_lr}，训练 {BERT.get('epochs', 6)} 个 epoch，并用验证集宏平均 F1 做早停。为了减少随机初始化带来的偶然性，使用 {len(seeds) if seeds else 3} 个随机种子重复训练并报告均值与标准差。")
    body(doc, f"在本项目约 {total_chars:,} 字符、13 个类型、每类最多 60 本的规模下，BERT 不一定全面超过强基线，因此报告会同时给出两种模型的结果和适用场景，而不是简单宣称某一种模型一定更好。")

    h2(doc, "检索与排序")
    body(doc, "推荐模块可以看作一个轻量级检索增强生成流程：先根据用户需求识别类型和关键词，再在候选小说中检索、排序，最后用模板或大模型生成一段对话式推荐回答。检索阶段把书名、标签和简介拼接成一个文档，使用字符 1-2 元 TF-IDF 计算查询与每本小说的余弦相似度。标签和简介是两类不同信息：标签短而集中，简介长而具体，因此排序时同时考虑文本相似度和标签命中。")
    body(doc, "排序分数由三部分组成：文本相似度、标签匹配和榜单热度。文本相似度先对候选集合做最大值归一化；标签匹配统计查询关键词在小说标签和书名/简介中的命中比例；榜单热度根据小说在起点分类页中的位置计算，位置越靠前分数越高。默认的“类型感知”模式会先用规则识别用户想要的类型，把候选限制在该类型内，再按上述三项综合排序。为了分析各因素的贡献，评测中还比较了“仅类型”“纯文本”“关键词（不限定类型）”和“类型感知”四种策略。")
    body(doc, "推荐回答是一段对话式文字：先复述用户需求、列出提取的关键词，再逐本说明推荐理由；理由来自类型、标签、排名和相似度，可由模板离线生成，也可用可选的 LLM 润色。LLM 只能根据候选书单写一段更自然的说明，不能编造书名或情节；未配置 API 时系统只使用模板回答，推荐流程仍完整可运行。")

    h2(doc, "大模型接口与降级策略")
    body(doc, "系统通过环境变量 LLM_BASE_URL、LLM_API_KEY、LLM_MODEL 和 LLM_TIMEOUT 配置 OpenAI 兼容的 /chat/completions 接口。调用时只把用户需求、识别到的类型、关键词和排名前 5 的候选书单（书名、作者、类型、标签和简介片段）发给模型，并要求模型先用一段话复述需求、列出关键词，再根据候选书单逐本说明推荐理由，不能编造书名、作者或情节。")
    body(doc, "如果未配置 API，页面会显示“未配置大模型 API · 模板推荐理由”，推荐请求仍会返回对话式回答和结果卡片；如果 API 调用失败，系统保留模板回答并在页面提示。这样既保证离线演示，也避免在课程环境中依赖外部服务。")

    # 3 需求分析
    h1(doc, "需求分析")
    h2(doc, "可行性分析")
    body(doc, "数据上，起点中文网移动端分类页和书籍页公开显示书名、作者、类型、子类型、标签、简介、状态和最新章节等元数据。项目只抓取这些公开字段，不抓取正文、不访问付费章节、不绕过登录或验证。13 个类型各抓取最多 60 本，规模足以训练和比较分类模型，也足以构建一个可演示的推荐目录。")
    body(doc, "技术上，TF-IDF 和逻辑回归可以直接用 scikit-learn 在 CPU 上完成；中文 RoBERTa 可以在 RTX 5070 上微调，单次训练时间在分钟级；Web 服务使用 Python 标准库，前端不依赖框架，部署简单。操作上，用户只需要打开浏览器、输入一句需求或一段简介；需要接入生成式大模型时再配置 API。")
    body(doc, "需要说明的是，当前数据只覆盖起点男生频道的 13 个类型，不包含言情、宫斗等女生频道类型；分类和推荐效果受数据规模和标签体系影响。这些局限将在第 9 章讨论。")

    h2(doc, "业务流程")
    body(doc, "一次推荐请求的处理流程如图 3.1 所示：用户在前端输入需求，后端先用规则识别类型和关键词，再把候选限制在对应类型内，计算文本相似度、标签匹配和榜单热度，取 Top-k 后用模板或大模型生成一段对话式推荐回答，最后把结果和反馈写入 SQLite。分类请求的流程更短：输入书名和简介，分别经过 TF-IDF 和 BERT，返回 Top-3 类型和置信度。")
    figure(doc, "flow.png", "图 3.1  一次小说推荐请求的处理流程", width_cm=12.5)

    h2(doc, "功能需求")
    body(doc, "系统需要满足以下功能需求：")
    table(doc, ["需求", "说明", "验收条件"], [
        ["数据抓取", "抓取 13 个类型的公开书目元数据", "生成 qidian_books.jsonl，字段完整"],
        ["类型分类", "对书名和简介进行 13 类分类，展示 TF-IDF 与 BERT", "返回预测类型、置信度和 Top-3"],
        ["个性化推荐", "根据自然语言需求推荐小说并给出理由", "返回对话式回答、Top-k 书名、类型、标签、理由和链接"],
        ["推荐策略", "支持类型感知和关键词检索两种模式", "切换模式后结果可比较"],
        ["历史记录", "保存查询、结果、耗时和反馈", "刷新页面后仍可查看最近记录"],
        ["数据可视化", "展示类型分布、分类评测和推荐评测", "侧栏和图表可正常加载"],
        ["可复现", "提供 README、requirements、训练和评测脚本", "按 README 可启动并跑通测试"],
    ], "表 3-1  功能需求与验收条件", widths=[3.0, 8.0, 5.0])

    h2(doc, "非功能需求")
    body(doc, "（1）易用性：页面使用中文，提供示例需求和分类示例；推荐结果先给出一段对话式回答，再以卡片展示书名、作者、类型、标签、简介、理由和链接；侧栏可收起为窄导航条、模块默认折叠，窄屏默认收起。")
    body(doc, "（2）可靠性：未配置大模型 API、网络不可用或接口报错时，系统保留模板回答；分类模型未加载时给出明确提示；请求失败时返回错误信息。")
    body(doc, "（3）性能：推荐在毫秒级完成；TF-IDF 分类单条推理在毫秒级；BERT 单条推理在毫秒到几十毫秒级，适合本地演示。")
    body(doc, "（4）可维护性：数据抓取、清洗、分类训练、BERT 微调、推荐索引、Web 服务和评测各自独立成模块，便于替换模型或扩充类型。")
    body(doc, "（5）安全与隐私：默认只监听 127.0.0.1；API Key 只从环境变量读取，不写入仓库；未配置 API 时用户需求和候选书单不会离开本机。")
    body(doc, "（6）合规：只抓取公开书目元数据，遵守 robots.txt 的通用页面许可，不抓取 /so/、CSS/JS、/webcommon/、/majax/，不访问正文、付费章节，不绕过登录和验证码；数据仅用于课程研究，不用于商业用途。")

    # 4 总体设计
    h1(doc, "总体设计")
    h2(doc, "项目总体架构")
    body(doc, "系统总体架构如图 4.1 所示。数据层由起点公开书目页经抓取、清洗和切分得到 books.csv；模型层包括 TF-IDF + 逻辑回归分类器、微调后的中文 RoBERTa、TF-IDF 推荐索引和可选的大模型客户端；服务层由 app.py 提供推荐、分类、历史、反馈和静态资源接口；前端层是原生 HTML/CSS/JavaScript 单页应用。")
    figure(doc, "architecture.png", "图 4.1  小说分类与推荐助手总体架构", width_cm=14.0)
    doc.add_page_break()

    h2(doc, "项目功能模块")
    body(doc, "项目按职责划分为以下模块：")
    table(doc, ["模块", "主要文件", "功能"], [
        ["数据抓取", "tools/crawl_qidian_metadata.py", "抓取起点分类页和书籍页的公开元数据"],
        ["数据清洗", "tools/prepare_dataset.py", "清洗、去重、按作者分组划分、统计"],
        ["分类基线", "tools/train_baseline.py", "TF-IDF 字符 n-gram + 逻辑回归"],
        ["预训练模型", "tools/train_bert.py", "中文 RoBERTa 微调与多随机种子评测"],
        ["推荐索引", "tools/build_recommendation_index.py", "书名 + 标签 + 简介的 TF-IDF 索引"],
        ["推荐评测", "tools/evaluate_recommendation.py", "四种推荐策略的自动评测"],
        ["Web 服务", "app.py、web/", "推荐、分类、历史、反馈、静态资源"],
        ["测试与图表", "tests/、tools/build_figures.py", "单元测试、架构图、流程图和评测图"],
    ], "表 4-1  系统模块说明", widths=[2.8, 5.0, 8.2])

    # 5 前后端及数据可视化
    h1(doc, "前后端及数据可视化模块设计与实现")
    h2(doc, "页面结构与交互")
    body(doc, "前端是一个单页应用，使用原生 HTML、CSS 和 JavaScript 实现，不依赖外部框架。页面左侧是数据概览、示例需求、推荐设置和评测结果；右侧是“找书”和“分类”两个标签页以及最近记录。侧栏右上角的“«/»”按钮可以把侧栏收起为窄导航条，每个模块标题右侧的“⌄/›”按钮可以折叠或展开单个模块；四个模块默认折叠为标题栏，点击标题展开；窄屏下侧栏默认收起为顶部横向导航条，点击“»”可展开完整侧栏。图 5.1 是推荐页面的运行截图，图 5.2 是分类页面的运行截图。")
    figure(doc, "ui.png", "图 5.1  小说推荐页面（示例：轻松搞笑的玄幻文，最好有御兽和系统）", width_cm=14.5)
    body(doc, "在“找书”页面，用户可以直接输入需求或点击示例。提交后，页面先显示“正在理解需求、检索候选小说…”，随后展示识别类型、关键词、一段对话式推荐回答和候选卡片；回答先复述需求并列出提取的关键词，再逐本说明推荐理由。每张卡片包含排名、书名、作者、类型、子类型、标签、简介、推荐理由和起点链接；简介默认折叠，点击“展开简介”可以查看完整内容。每条推荐还支持“有帮助/没帮助”反馈。")
    figure(doc, "classify_ui.png", "图 5.2  小说类型识别页面（TF-IDF 与 BERT 对比）", width_cm=14.5)
    body(doc, "在“分类”页面，用户输入书名和简介后，页面同时展示 TF-IDF 和 BERT 的预测类型、置信度与 Top-3 概率条。示例按钮会填入测试集中的真实样本，页面同时显示示例真实类型，便于观察命中情况。")

    doc.add_page_break()
    h2(doc, "后端接口与历史记录")
    body(doc, "后端使用 Python 标准库的 ThreadingHTTPServer，所有接口都以 JSON 返回。主要接口如表 5-1 所示。")
    table(doc, ["接口", "方法", "说明"], [
        ["/api/stats", "GET", "小说数、类型数、平均简介字数、分类与推荐评测、模型状态"],
        ["/api/examples", "GET", "推荐示例需求列表"],
        ["/api/classify_samples", "GET", "分类示例（测试集样本与真实类型）"],
        ["/api/history", "GET", "最近 30 条推荐/分类记录"],
        ["/api/recommend", "POST", "提交需求，返回对话式回答、Top-k 小说、关键词和耗时"],
        ["/api/classify", "POST", "提交文本，返回 TF-IDF 与 BERT 的预测"],
        ["/api/feedback", "POST", "记录有帮助/没帮助反馈"],
        ["/charts/<name>", "GET", "返回评测图等静态图片"],
    ], "表 5-1  后端接口", widths=[4.0, 2.0, 10.0])
    body(doc, "history.db 使用 SQLite，保存记录类型（推荐或分类）、查询文本、回答、识别类型、方法、Top-k、耗时、是否使用大模型、结果 JSON、时间和反馈。每次推荐或分类都会插入一条记录，前端在请求后自动刷新最近记录；点击历史条目可以重新运行。")

    h2(doc, "数据可视化")
    body(doc, "系统把数据分布、分类评测和推荐评测以图表形式展示。侧栏模块默认折叠；点击“数据概览”后显示类型数、小说数、平均简介字数和分类宏平均 F1，点击“评测结果”后显示分类模型对比图。图 5.1 和 5.2 的侧栏默认只显示模块标题。")
    body(doc, "图表由 tools/build_figures.py 使用 matplotlib 生成，包括类型划分图、简介长度图、分类模型对比图、混淆矩阵、各类 F1 和推荐策略对比图。所有图表都从 data/ 目录下的 JSON/CSV 结果文件读取，重新运行对应训练和评测脚本后即可复现。")

    # 6 数据采集、分析及预处理
    h1(doc, "数据采集、分析及预处理模块设计与实现")
    h2(doc, "数据来源与采集")
    body(doc, "数据来自起点中文网移动端（m.qidian.com）的公开分类页和书籍页。项目使用 13 个类型：玄幻、奇幻、武侠、仙侠、都市、现实、军事、历史、游戏、体育、科幻、悬疑灵异、轻小说。这一类型体系与多体裁中文小说语料库 MultiGenre-ChineseNovel 的 13 个类型基本一致[4]。每个类型从主分类页和若干子分类页收集候选书目，再抓取书籍页的公开元数据；都市、轻小说等候选较少的类型补充了更多子分类页。")
    body(doc, "抓取脚本只请求分类页和书籍页，不请求正文、付费章节或登录接口；请求之间保持约 1 秒的间隔，并记录来源页面和抓取时间。脚本从书籍页的 JSON-LD 和页面标签中读取书名、作者、主类型、子类型、标签、简介、状态、最新章节、发布日期和封面地址。表 6-1 是主要字段。")
    table(doc, ["字段", "说明", "示例"], [
        ["book_id", "起点书籍 ID", "1051859144"],
        ["title", "书名", "谁教你这么御兽的？"],
        ["author", "作者", "熊猫载酒"],
        ["genre", "主类型（13 类标签）", "玄幻"],
        ["subgenre", "起点子类型", "异世大陆"],
        ["tags", "用户向标签列表", "轻松、御兽、系统流"],
        ["description", "书籍简介/摘要", "这是一个不一样的卡牌御兽时代……"],
        ["status", "连载/完结", "连载"],
        ["source_rank", "来源分类页中的位置", "3"],
        ["url", "起点书籍页面", "https://m.qidian.com/book/1051859144/"],
    ], "表 6-1  小说元数据字段", widths=[3.0, 6.0, 7.0])
    body(doc, "需要说明三点合规边界：第一，只抓取公开书目元数据，不抓取正文；第二，不访问付费章节、不绕过登录或验证码；第三，数据仅用于课程研究，不用于商业用途。抓取脚本使用通用浏览器 User-Agent，但会遵守 robots.txt 对通用页面的许可，不访问被禁止的 /so/、CSS/JS、/webcommon/、/majax/ 等路径。")

    h2(doc, "清洗与去重")
    body(doc, "抓取结果先做 NFKC 规范化，把兼容字符转换为标准字符；随后去除零宽字符、压缩空白、清理书名和简介中的多余空格。清洗时删除缺少书名、作者、类型或简介的记录，删除“暂无简介”等无效摘要，并按 book_id 和书名去重。每个类型最多保留 60 本，排序依据是来源分类页中的位置。")
    body(doc, "标签统一整理成用竖线分隔的文本，同时保留标签列表。分类文本只使用书名和简介，避免标签泄漏；推荐文本则包含书名、标签和简介，利用用户可见的偏好信号。")

    h2(doc, "数据划分与统计")
    body(doc, f"清洗后共得到 {n_genres} 个类型、{n_books} 本小说，简介平均长度 {avg_chars:.1f} 字，简介总字符数约 {total_chars:,}。为避免同一作者的书同时出现在训练集和测试集，数据按作者分组，并在每个类型内部分层，使用 20 折分组后取 14/3/3 折作为训练/验证/测试，约为 70%/15%/15%。划分后作者在三个集合之间没有重叠，降低了作者风格造成的乐观偏差。")
    rows = []
    for g in LABELS:
        total = SUMMARY.get("counts_by_genre", {}).get(g, 0)
        train = SUMMARY.get("split_counts", {}).get("train", {}).get(g, 0)
        val = SUMMARY.get("split_counts", {}).get("val", {}).get(g, 0)
        test = SUMMARY.get("split_counts", {}).get("test", {}).get(g, 0)
        rows.append([g, total, train, val, test])
    table(doc, ["类型", "总数", "训练", "验证", "测试"], rows,
          "表 6-2  各类型样本数量与数据划分", widths=[3.0, 2.2, 2.2, 2.2, 2.2], font_size=8)
    figure(doc, "genre_distribution.png", "图 6.1  各类型训练/验证/测试样本数量", width_cm=12.5)
    body(doc, "图 6.1 显示各类型的训练、验证和测试数量大体均衡；由于按作者分组，个别类型的验证/测试数量会略有波动。图 6.2 是各类型简介的平均长度。不同题材的简介长度差异反映了作者写作习惯和起点页面的摘要长度差异，这也是分类模型需要面对的文本长度分布。")
    figure(doc, "description_length.png", "图 6.2  各类型简介平均长度", width_cm=12.5)

    h2(doc, "标签体系")
    body(doc, "类型标签是 13 个互斥类别：玄幻、奇幻、武侠、仙侠、都市、现实、军事、历史、游戏、体育、科幻、悬疑灵异、轻小说。每个类型下还有起点子类型和用户标签。子类型和标签不参与分类输入，但会用于推荐文本和推荐理由。")


    # 7 人工智能算法
    h1(doc, "人工智能算法模块设计与实现")
    h2(doc, "问题定义与总体流程")
    body(doc, "分类任务：给定一本书的书名和简介 x，预测其类型 y ∈ {1, …, 13}。训练集、验证集和测试集按作者分组切分，分类文本不含标签。推荐任务：给定自然语言需求 q，先识别类型 g 和关键词 K，再在候选小说中按内容、标签和热度排序，返回 Top-k 及一段对话式推荐回答。")
    body(doc, "整体流程是“数据 → 分类模型 → 推荐索引 → Web 服务”。分类模型用于“类型识别”页面，推荐索引用于“找书”页面；两者共享同一份清洗后的书目数据，但使用不同的文本字段：分类用书名 + 简介，推荐用书名 + 标签 + 简介。")

    h2(doc, "TF-IDF 与逻辑回归基线")
    body(doc, f"基线使用字符 1-3 元 TF-IDF，最大特征数 30000、最小文档频率 2、次线性词频。分类器为逻辑回归，类别权重设为 balanced，最大迭代次数 3000。正则化参数 C 在 0.25、0.5、1、2、4、8 中选择，依据验证集宏平均 F1；最终选择 C={base_c}。在训练+验证集上做 5 折分组交叉验证，准确率均值 {pct(base_cv_acc)}、宏平均 F1 均值 {pct(base_cv_f1)}。")
    body(doc, f"在测试集上，TF-IDF + 逻辑回归的准确率为 {pct(base_acc)}、宏平均 F1 为 {pct(base_f1)}、加权 F1 为 {pct(base_wf1)}；单条推理约 {base_lat:.3f} ms。字符 n-gram 在中文短文本上不需要分词，能够覆盖“御兽”“系统流”“权谋”等词及其组合，因此基线并不弱。")
    body(doc, "需要说明的是，表 7-2 中的 TF-IDF 测试结果来自只在 train 上训练的模型，验证集只用于选择 C；部署到 Web 页面的 TF-IDF 模型则在 train+val 上重训。BERT 用 train 训练、val 做早停，测试集不参与模型选择。两者都保留了独立的测试集，但 TF-IDF 的部署模型比测试模型多用了验证集，这一点在解读结果时需要注意。")

    h2(doc, "BERT 预训练模型微调")
    body(doc, f"预训练模型为 {bert_model}。分类头输出 13 类，输入为书名 + 简介，最大长度 256，批量大小 {BERT.get('batch_size', 16)}，学习率 {bert_lr}，权重衰减 0.01，训练 {BERT.get('epochs', 6)} 个 epoch，使用验证集宏平均 F1 早停（耐心 2），{fp16_text}。模型可训练参数约 {bert_params_text} 个。")
    body(doc, f"为了减少随机种子造成的波动，使用 {len(seeds) if seeds else 3} 个随机种子重复训练。测试集上准确率为 {pct(bert_acc)} ± {bert_acc_std * 100:.2f} 个百分点，宏平均 F1 为 {pct(bert_f1)} ± {bert_f1_std * 100:.2f} 个百分点，加权 F1 为 {pct(bert_wf1)}；单条推理约 {bert_lat:.2f} ms（批量 1，GPU）。与 TF-IDF 相比，BERT 的宏平均 F1 {f1_cmp}，准确率 {acc_cmp}。")
    body(doc, f"这里的 BERT 是轻量 {bert_layers} 层模型，不是完整的 BERT-base；它在本项目的数据规模上训练更快、显存占用更低，但语义容量也有限。实验的目的不是证明“预训练模型一定更好”，而是比较两种技术路线在小规模中文分类任务上的实际表现：TF-IDF 基线快、稳定、易部署；BERT 提供了上下文表示，但需要更多数据、算力和调参。")

    h2(doc, "个性化推荐算法")
    body(doc, "推荐模块的输入是用户的一句话需求。类型识别使用规则匹配：统计 13 个类型名及其常见别名在查询中的出现情况，类型名出现得 4 分，别名出现得 2 分，若后面紧跟“文/小说/类/题材/类型”再加 1 分，取最高分；若没有识别到支持的类型但出现了言情、宫斗等未覆盖类型，则返回明确提示。关键词抽取使用 jieba 分词，去掉请求词、通用名词和类型名，并保留“御兽”“系统流”“权谋”等领域词；不足时从原查询中补充受保护的领域词。")
    body(doc, "候选集合根据类型过滤（类型感知模式）或不限定类型（关键词/纯文本模式）。每本小说的文本由书名、标签和简介拼接，使用字符 1-2 元 TF-IDF 计算余弦相似度；标签匹配统计查询关键词在标签、书名和简介中的命中比例；榜单热度使用来源分类页的位置计算。默认类型感知模式的权重为文本 0.62、标签 0.25、热度 0.13；不限定类型时权重为 0.70/0.20/0.10。推荐回答会先复述需求、列出关键词，再把类型、命中标签/关键词、榜单位置和文本相似度组织成一段话，逐本说明推荐理由；卡片再展示结构化明细。")
    body(doc, "推荐流程支持两种交互模式：智能推荐（类型感知）和关键词检索（不限定类型）。前者先识别类型再排序，适合“想看某类文”的需求；后者在全部书中按文本和标签排序，适合“说不清类型但知道要什么元素”的需求。两种模式都会返回候选数量、识别类型、关键词、一段对话式推荐回答和耗时。")

    h2(doc, "评测方法与结果")
    body(doc, "分类评测使用测试集，指标为准确率、宏平均 F1、加权 F1 和单条推理耗时；宏平均 F1 对 13 个类别等权，能反映少数类/难类的表现。")
    body(doc, "表 7-1 是两种分类模型的主要设置。TF-IDF 使用字符 n-gram 和逻辑回归，BERT 使用轻量中文 RoBERTa 微调；两者都使用书名 + 简介作为输入，避免标签泄漏。")
    table(doc, ["模型", "输入", "主要设置"], [
        ["TF-IDF + 逻辑回归", "书名 + 简介",
         f"字符 1-3 元，max_features=30000，min_df=2，C={base_c}"],
        ["中文 RoBERTa", "书名 + 简介",
         f"{bert_model}，max_length=256，batch={BERT.get('batch_size', 16)}，"
         f"epochs={BERT.get('epochs', 6)}，lr={bert_lr}，{len(seeds) if seeds else 3} 个随机种子"],
    ], "表 7-1  主要模型设置", widths=[3.0, 3.0, 9.5], font_size=8)
    body(doc, "表 7-2 是两种分类模型在测试集上的总体结果，表 7-3 是各类型的 F1。由于测试集规模不大，单类 F1 的波动会比较明显；报告给出的是单次划分上的结果，BERT 的均值和标准差来自多个随机种子，TF-IDF 的稳定性参考 5 折交叉验证。表 7-3 和图 7.2 使用 seed 42 的模型，表 7-2 使用 3 个随机种子的均值。")
    table(doc, ["模型", "准确率", "宏平均 F1", "加权 F1", "推理耗时"], [
        ["TF-IDF + 逻辑回归", pct(base_acc), pct(base_f1), pct(base_wf1), f"{base_lat:.3f} ms"],
        [f"RoBERTa（{len(seeds) if seeds else 3} 种子平均）",
         f"{pct(bert_acc)} ± {bert_acc_std * 100:.2f}pp",
         f"{pct(bert_f1)} ± {bert_f1_std * 100:.2f}pp",
         pct(bert_wf1), f"{bert_lat:.2f} ms"],
    ], "表 7-2  分类模型在测试集上的总体结果", widths=[4.0, 3.1, 3.1, 2.8, 2.4], font_size=8)
    per_rows = []
    for g in LABELS:
        b = BASE_PER.get(g, {})
        r = BERT_PER.get(g, {})
        per_rows.append([
            g,
            pct(float(b.get("f1", 0))) if b else "-",
            pct(float(r.get("f1", 0))) if r else "-",
            b.get("support", "-") if b else "-",
        ])
    table(doc, ["类型", "TF-IDF F1", "BERT F1", "测试样本数"], per_rows,
          "表 7-3  各类型 F1", widths=[3.2, 3.2, 3.2, 2.4], font_size=8)
    body(doc, "分类模型对比如图 7.1 所示，BERT 的混淆矩阵如图 7.2 所示，各类型 F1 如图 7.3 所示。从混淆矩阵看，现实、军事、体育、武侠、仙侠等类型的召回较高；都市、悬疑灵异、轻小说、科幻等类型的混淆较多。例如，都市样本有相当一部分被分到科幻、现实、奇幻、武侠等类别，悬疑灵异与奇幻、武侠、都市、科幻等互相混淆，轻小说样本则被分到奇幻、武侠、仙侠等类别。这说明仅凭书名和简介，类型边界并不总是清晰；都市/现实、奇幻/仙侠、悬疑/科幻等相近题材之间的区分仍需要更多数据或更细的特征。")
    figure(doc, "classification_metrics.png", "图 7.1  TF-IDF 与 BERT 分类评测结果", width_cm=12.5)
    doc.add_page_break()
    figure(doc, "confusion_matrix.png", "图 7.2  BERT 在测试集上的混淆矩阵", width_cm=11.5)
    figure(doc, "per_class_f1.png", "图 7.3  各类型 F1 对比", width_cm=12.5)

    body(doc, f"推荐评测从测试集书籍自动生成 {rec_n} 个查询：每个查询由书名所属类型和最多两个在同类其它书中也出现的标签组成，原书从候选集中排除；一本书被判为相关当且仅当它与查询同类型且至少共享一个查询标签。对比四种策略：仅类型（类型过滤 + 榜单热度）、纯文本（不限定类型）、关键词（文本 + 标签 + 热度，不限定类型）、类型感知（类型过滤 + 文本 + 标签 + 热度）。")
    rows = []
    mode_names = {
        "genre_only": "仅类型",
        "tfidf_only": "纯文本",
        "keyword_only": "关键词",
        "genre_aware": "类型感知",
    }
    for mode in ["genre_only", "tfidf_only", "keyword_only", "genre_aware"]:
        m = REC_MODES.get(mode, {})
        rows.append([
            mode_names[mode],
            pct(m.get("genre_precision5", 0)),
            pct(m.get("tag_match5", 0)),
            pct(m.get("precision5", 0)),
            pct(m.get("recall5", 0)),
            f"{m.get('mrr', 0):.4f}",
            f"{m.get('ndcg5', 0):.4f}",
        ])
    table(doc, ["策略", "Genre P@5", "Tag@5", "Strict P@5", "Recall@5", "MRR", "NDCG@5"], rows,
          "表 7-4  四种推荐策略在自动生成查询上的评测结果",
          widths=[2.2, 1.9, 1.7, 1.9, 1.7, 1.5, 1.7], font_size=8)
    body(doc, f"从结果看，类型感知策略的 Genre P@5 为 {pct(ga_p5)}，高于不限定类型的关键词检索 {pct(kw.get('genre_precision5', 0))} 和纯文本检索 {pct(tfidf_only.get('genre_precision5', 0))}；这说明类型识别和过滤是提升“类型符合度”的关键。类型感知的严格 P@5 为 {pct(ga_p)}、MRR 为 {ga_mrr:.4f}、NDCG@5 为 {ga_ndcg:.4f}，整体优于仅按热度排序的“仅类型”策略（严格 P@5 {pct(genre_only.get('precision5', 0))}、MRR {genre_only.get('mrr', 0):.4f}），说明标签匹配和文本相似度确实在类型之外提供了额外信息。")
    body(doc, "需要注意的是，自动生成的查询由测试集书籍的类型和标签构造，查询本身包含明确的类型名和标签，因此类型识别准确率接近 100%，Genre P@5 也会偏高；这不是真实用户查询分布。更严格的评估需要收集真实用户点击、收藏或阅读记录，并做人工相关性标注。当前结果应理解为“流程可运行、排序信号有效”的初步验证，而不是线上效果的承诺。")
    body(doc, "推荐策略对比如图 7.4 所示。")
    figure(doc, "recommendation_metrics.png", "图 7.4  四种推荐策略的评测结果", width_cm=12.5, keep_with_next=True)
    # 推荐示例表
    examples = load_json("recommend_examples.json")
    if isinstance(examples, list) and examples:
        ex_rows = []
        for ex in examples[:4]:
            top = ex.get("top", [])
            top_text = "；".join([f"{t.get('title', '')}（{t.get('genre', '')}）" for t in top[:3]])
            ex_rows.append([ex.get("query", ""), ex.get("genre", ""), top_text])
        table(doc, ["用户需求", "识别类型", "Top-3 推荐"], ex_rows,
              "表 7-5  推荐结果示例", widths=[6.5, 1.8, 7.0], font_size=8)
        body(doc, "表 7-5 中的示例由 Web 页面使用的同一套推荐索引生成。可以看到，用户只说“轻松搞笑”“御兽”“系统”等偏好时，系统会把类型限定在玄幻，并把带有相应标签和简介关键词的书排在前面；当用户说“历史架空权谋”时，系统会限定在历史类型。回答和卡片中的标签、榜单位置、相似度都可以在数据中核对。")

    # 8 大模型使用情况
    h1(doc, "大模型使用情况说明")
    h2(doc, "使用的工具及其职责")
    body(doc, "本项目开发过程中使用了 DeepSeek 编程助手（本对话中的 AI 助手）辅助完成需求梳理、代码实现与调试、数据抓取脚本、训练与评测脚本、Web 页面和报告初稿；组员负责选题确认、数据源核对、运行验证、结果检查和最终定稿。此外，项目使用了中文 RoBERTa 预训练模型做分类，使用了可选的 OpenAI 兼容大模型接口做推荐回答润色。")
    table(doc, ["模型或工具", "实际用途", "可核对的材料"], [
        ["DeepSeek 编程助手", "需求梳理、代码实现、测试运行、实验汇总、报告初稿", "对话记录、代码仓库、测试记录"],
        [f"RoBERTa（{bert_model}）", "预训练分类模型，微调后用于 13 类小说分类", "models/bert-genre、train_bert.py、bert_metrics.json"],
        ["OpenAI 兼容大模型接口（可选）", "配置 API 时根据候选书单润色推荐回答", "novel/llm.py、页面中的“模板推荐理由”标记"],
        ["TF-IDF + 逻辑回归", "传统文本分类基线；推荐模块的检索排序", "train_baseline.py、baseline_metrics.json"],
        ["jieba", "查询关键词抽取", "novel/recommender.py"],
    ], "表 8-1  项目所用模型、工具及其职责", widths=[4.0, 7.0, 5.0])

    h2(doc, "具体使用环节与提问示例")
    body(doc, "表 8-2 节选了开发过程中的四类提问。它们分别对应需求确定、数据采集、模型训练和报告写作。")
    table(doc, ["使用环节", "提问或要求（节选）", "具体用途"], [
        ["需求确定", "“设计小说分类 + 推荐助手，要求 TF-IDF 与 BERT 对比、Web 界面和报告。”", "确定系统边界与交付物"],
        ["数据采集", "“抓取起点公开书目元数据，只抓书名、作者、类型、标签和简介，不抓正文。”", "生成数据集与字段说明"],
        ["模型训练", "“训练 TF-IDF 基线和中文 RoBERTa，比较准确率、宏平均 F1。”", "生成训练脚本和评测结果"],
        ["报告写作", "“按模板写第 7、8 章，不夸大结果，如实写明大模型使用情况。”", "生成并核对报告初稿"],
    ], "表 8-2  开发与写作过程中的代表性提问", widths=[2.6, 9.0, 4.0])

    h2(doc, "大模型辅助的占比与实际分工")
    body(doc, "项目没有分项记录工时，无法准确折算百分比。按实际分工，选题确认、数据源核对、运行验证、结果检查和最终定稿由组员参与；代码实现、数据抓取、训练评测脚本、Web 前后端和报告初稿大部分有大模型参与，未完全由组员独立完成。这一点需要如实说明。")
    body(doc, "具体来说，数据抓取和清洗脚本、TF-IDF 与 BERT 训练脚本、推荐排序和评测脚本、Web 页面和报告初稿都在大模型辅助下完成；组员负责确认数据来源是否允许抓取、检查字段和标签是否合理、运行脚本并核对指标、修正报告中不准确的描述。大模型参与最多的环节是代码实现和报告文字撰写，数据合规判断、实验运行和最终结论由组员核对。")

    h2(doc, "使用中的收获与问题")
    body(doc, "大模型最大的帮助是加快代码脚手架、数据脚本、训练流程和文档结构的产出，尤其是在不熟悉的 Hugging Face 接口、报告章节组织上节省了时间。它也可以结合报错信息和实验输出给出排查思路。")
    body(doc, "但使用中也遇到问题：大模型容易给出看似合理但没有验证的结论，生成的代码可能存在导入错误、库版本差异或边界问题；它有时会把数据来源和合规边界说得过于简单，需要人工核对。因此本项目所有指标都来自本地脚本运行结果，报告中的数字与 data/ 下的 JSON/CSV 保持一致，代码通过单元测试后再写入报告。另一个问题是当前环境没有配置生成式大模型 API，推荐回答默认使用模板；BERT 是预训练分类模型，不属于生成式大模型，报告中没有把它和“调用大模型生成推荐语”混为一谈。")

    # 9 总结与展望
    h1(doc, "总结与展望")
    h2(doc, "实验结论")
    body(doc, f"本文实现了一个基于文本分类与检索增强生成的小说推荐助手。系统从起点公开书目页抓取了 {n_genres} 个类型、{n_books} 本小说的元数据，按作者分组划分数据，比较了 TF-IDF + 逻辑回归和中文 RoBERTa 的分类效果。测试集上，TF-IDF 的准确率为 {pct(base_acc)}、宏平均 F1 为 {pct(base_f1)}；BERT 的准确率为 {pct(bert_acc)}、宏平均 F1 为 {pct(bert_f1)}。推荐模块在 {rec_n} 个自动生成的测试查询上，类型感知策略的 Genre P@5 为 {pct(ga_p5)}、MRR 为 {ga_mrr:.4f}、NDCG@5 为 {ga_ndcg:.4f}。Web 页面可以展示对话式推荐回答、卡片、分类对比、历史记录和反馈；未配置生成式大模型 API 时系统仍可离线运行。")
    body(doc, "两种分类模型总体接近：TF-IDF 在宏平均和加权 F1 上略优，RoBERTa 在准确率上略高；在当前约 500 条训练样本、13 类的规模下，预训练模型没有表现出明显优势，数据规模和模型容量仍是主要瓶颈。")
    body(doc, "实验也说明，文本分类和推荐系统不是“接上某个模型”就结束了：数据来源、标签体系、作者分组、字段选择（是否使用标签）、类型过滤、标签匹配和榜单先验都会影响结果。对于课程项目而言，一个可复现、可解释、能演示完整流程的系统，比单纯追求某个模型的最高分更有价值。")

    h2(doc, "遇到的问题与改进方向")
    body(doc, "（1）数据覆盖有限。当前只覆盖起点男生频道 13 个类型，未覆盖言情、宫斗等女生频道类型；每类最多 60 本，数据规模较小。后续可以补充女生频道和其它平台的公开元数据，建立更完整的类型体系，并重新划分训练/验证/测试。")
    body(doc, "（2）只使用公开元数据。分类只看书名和简介，没有使用正文；这降低了版权和合规风险，也限制了模型可用的文本长度。后续可以在获得授权的前提下使用公开章节摘要或正文片段，并比较“书名 + 简介”与“加入正文”的效果。")
    body(doc, "（3）作者分组划分会让类内分布变化更大。按作者分组避免了同一作者跨集合，但也使训练集和测试集的作者风格差异更明显；后续可以尝试“作者分组 + 类别分层”的联合优化，或报告多组随机划分的方差。")
    body(doc, "（4）推荐评测是自动构造的。查询由类型和标签生成，类型识别接近 100%，Genre P@5 偏高；真实用户查询可能模糊、含多类型、带否定或情绪词。后续可以收集真实用户需求，做人工相关性标注，并引入点击、收藏、阅读时长等隐式反馈。")
    body(doc, "（5）生成式大模型尚未在真实 API 下评测。当前推荐回答默认模板，LLM 只是可选润色；后续可以比较不同模型、不同 Prompt、是否给出候选书单约束对推荐说明的影响，并加入“不得编造书名”的自动检查。")
    body(doc, f"（6）分类模型规模较小。BERT 采用轻量 {bert_layers} 层中文 RoBERTa，主要为了在消费级 GPU 上快速实验；后续可以尝试更大的中文 BERT/RoBERTa、MacBERT、ELECTRA 或参数高效微调，并报告训练时间、显存和效果的权衡。")

    # 参考文献
    h1_unnumbered(doc, "参考文献")
    refs = [
        "[1] SALTON G, BUCKLEY C. Term-weighting Approaches in Automatic Text Retrieval[J]. Information Processing & Management, 1988, 24(5): 513-523.",
        "[2] DEVLIN J, CHANG M W, LEE K, et al. BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding[C]//Proceedings of NAACL-HLT, 2019: 4171-4186.",
        "[3] LIU Y, OTT M, GOYAL N, et al. RoBERTa: A Robustly Optimized BERT Pretraining Approach[EB]. arXiv:1907.11692, 2019.",
        "[4] ZHAO H, XIE J, YAN Y, et al. A Corpus for Named Entity Recognition in Chinese Novels with Multi-genres[C]//Proceedings of PACLIC, 2023: 398-405.",
        "[5] ZHAO H, YAN Y, ZHU S, et al. GenWebNovel: A Genre-oriented Corpus of Entities in Chinese Web Novels[C]//Proceedings of COLING, 2025: 3836-3849.",
        "[6] LEWIS P, PEREZ E, PIKTUS A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems (NeurIPS), 2020.",
        "[7] PEDREGOSA F, VAROQUAUX G, GRAMFORT A, et al. Scikit-learn: Machine Learning in Python[J]. Journal of Machine Learning Research, 2011, 12: 2825-2830.",
        "[8] WOLF T, DEBUT L, SANH V, et al. Transformers: State-of-the-Art Natural Language Processing[C]//Proceedings of EMNLP: System Demonstrations, 2020: 38-45.",
        "[9] 起点中文网. https://www.qidian.com/（访问日期：2026-12-31）.",
        "[10] fxsjy. jieba: 结巴中文分词. https://github.com/fxsjy/jieba.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref, style="main")
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.left_indent = Pt(21)
        p.paragraph_format.first_line_indent = Pt(-21)

    # 附录
    h1_unnumbered(doc, "附录 部分代码")
    body(doc, "本附录给出与数据抓取、分类基线、BERT 微调、推荐排序和 Web 接口相关的核心代码片段。完整代码见代码仓库。")

    def code_block(title, code):
        p = doc.add_paragraph(title, style="main")
        p.paragraph_format.first_line_indent = Pt(0)
        if p.runs:
            p.runs[0].bold = True
        for line in code.strip("\n").split("\n"):
            doc.add_paragraph(line, style="code")

    code_block("A.1 起点书籍页 JSON-LD 解析（tools/crawl_qidian_metadata.py）", '''
for m in re.finditer(
    r'<script[^>]*type="application/ld\\+json"[^>]*>(.*?)</script>',
    html, re.S,
):
    obj = json.loads(m.group(1).strip())
    graph = obj.get("@graph", [obj])
    book = next(x for x in graph if x.get("@type") == "Book")
    title = book.get("name")
    author = book.get("author", {}).get("name")
    description = book.get("description")
    subgenre = book.get("genre")
''')

    code_block("A.2 TF-IDF 与逻辑回归基线（tools/train_baseline.py）", '''
vec = TfidfVectorizer(
    analyzer="char", ngram_range=(1, 3), max_features=30000,
    min_df=2, sublinear_tf=True, preprocessor=normalize_for_tfidf,
)
X_train = vec.fit_transform(train["text"])
clf = LogisticRegression(
    C=best_C, max_iter=3000, class_weight="balanced",
    random_state=42,
)
clf.fit(X_train, train["label_id"])
''')

    code_block("A.3 中文 RoBERTa 微调（tools/train_bert.py）", '''
model = AutoModelForSequenceClassification.from_pretrained(
    model_name, num_labels=13, id2label=id2label, label2id=label2id,
)
args = TrainingArguments(
    output_dir="models/bert-genre",
    eval_strategy="epoch", save_strategy="epoch",
    learning_rate=5e-5, per_device_train_batch_size=16,
    num_train_epochs=6, fp16=False,
    load_best_model_at_end=True, metric_for_best_model="macro_f1",
    report_to="none",
)
trainer = Trainer(
    model=model, args=args, train_dataset=train_ds,
    eval_dataset=val_ds, compute_metrics=compute_metrics,
    callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
)
trainer.train()
''')

    code_block("A.4 推荐排序（novel/recommender.py）", '''
candidates = [
    i for i, b in enumerate(self.books)
    if not genre or b["genre"] == genre
]
sims = (self.matrix[candidates] @ q_vec.T).toarray().ravel()
sim_norm = sims / max_sim if max_sim > 0 else 0
score = (
    0.62 * sim_norm
    + 0.25 * tag_match
    + 0.13 * rank_score
)
''')

    code_block("A.5 推荐接口（app.py）", '''
result = INDEX.search(query, top_k=top_k, mode=mode)
if use_llm and LLM.available:
    answer, used, err = enhance_recommendation(query, result, LLM)
    if used:
        result["answer"] = answer
        result["llm_used"] = True
result["id"] = save_history(
    "recommend", query=query, answer=result["answer"],
    genre=result["genre"], mode=result["method"],
    top_k=top_k, latency_ms=result["latency_ms"],
    result=result,
)
''')


def main():
    doc = load_template()
    set_first_page_footer_empty(doc)
    add_header(doc)
    add_cover(doc)
    add_abstract(doc)
    add_toc(doc)
    build_body(doc)
    total = "X"
    if os.path.exists(TOTAL_PAGES_PATH):
        total = open(TOTAL_PAGES_PATH, encoding="utf-8").read().strip() or "X"
    set_total_pages(doc, total)
    doc.save(OUT_DOCX)
    print("saved", OUT_DOCX)


if __name__ == "__main__":
    main()
