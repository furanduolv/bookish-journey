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


