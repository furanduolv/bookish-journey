# -*- coding: utf-8 -*-
"""Generate the system architecture and recommendation flow diagrams."""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from novel.config import FIGURE_DIR  # noqa: E402

FIG = str(FIGURE_DIR)
os.makedirs(FIG, exist_ok=True)

FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def box(d, xy, text, fill="#E8F0FF", outline="#2F6FED", size=20, bold=False):
    x, y, w, h = xy
    d.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=fill, outline=outline, width=2)
    d.multiline_text((x + w / 2, y + h / 2), text, font=font(size, bold),
                     fill="#1F2A3D", anchor="mm", align="center", spacing=7)


def arrow(d, x1, y1, x2, y2, color="#2F6FED", width=3, head=11):
    d.line([(x1, y1), (x2, y2)], fill=color, width=width)
    ang = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2 - head * math.cos(ang - 0.5), y2 - head * math.sin(ang - 0.5))
    p2 = (x2 - head * math.cos(ang + 0.5), y2 - head * math.sin(ang + 0.5))
    d.polygon([(x2, y2), p1, p2], fill=color)


def architecture():
    W, H = 1500, 1160
    img = Image.new("RGB", (W, H), "#F7FAFF")
    d = ImageDraw.Draw(img)
    d.text((W / 2, 42), "书海识类：小说分类与推荐助手总体架构", font=font(34, True),
           fill="#1F2A3D", anchor="mm")

    box(d, (600, 78, 300, 60), "用户 / 浏览器", fill="#E8F0FF", outline="#2F6FED", size=20)
    arrow(d, 750, 138, 750, 168)
    box(d, (460, 168, 580, 64), "Web 前端  index.html + style.css + app.js",
        fill="#EAF7F3", outline="#15A58A", size=20)
    arrow(d, 750, 232, 750, 263)
    box(d, (330, 263, 840, 74),
        "HTTP API  app.py  |  /api/recommend · /api/classify · /api/history · /api/feedback",
        fill="#FFF4E2", outline="#D98B1F", size=18)

    # branches
    d.line([(750, 337), (750, 360)], fill="#2F6FED", width=3)
    d.line([(380, 360), (1120, 360)], fill="#2F6FED", width=3)
    d.line([(380, 360), (380, 392)], fill="#2F6FED", width=3)
    d.line([(1120, 360), (1120, 392)], fill="#2F6FED", width=3)
    arrow(d, 380, 360, 380, 392)
    arrow(d, 1120, 360, 1120, 392)

    box(d, (70, 395, 620, 180),
        "推荐服务\n类型识别 → 关键词抽取\n候选过滤 → TF-IDF / 标签 / 热度\nTop-k + 推荐理由",
        fill="#F2F7FF", outline="#7FA6F5", size=19)
    box(d, (810, 395, 620, 180),
        "分类服务\nTF-IDF + 逻辑回归\n中文 RoBERTa 微调\nTop-3 类型与置信度",
        fill="#F2F7FF", outline="#7FA6F5", size=19)

    box(d, (70, 660, 620, 150),
        "数据层（离线）\n起点公开书目页\n抓取 → 清洗 / 去重 → 按作者划分\nbooks.csv + 标签",
        fill="#EAF7F3", outline="#15A58A", size=18)
    box(d, (810, 660, 620, 150),
        "模型层\nTF-IDF 分类 / 推荐索引\nRoBERTa 权重\n可选 LLM 接口",
        fill="#EAF7F3", outline="#15A58A", size=18)
    arrow(d, 380, 660, 380, 575, color="#15A58A")
    arrow(d, 1120, 660, 1120, 575, color="#15A58A")
    d.line([(690, 735), (810, 735)], fill="#15A58A", width=3)
    arrow(d, 690, 735, 690, 575, color="#15A58A")
    d.text((700, 760), "数据与模型", font=font(15), fill="#6B7A90")

    box(d, (420, 930, 660, 120),
        "历史记录（在线写入）  SQLite history.db\n推荐 / 分类记录、耗时、反馈",
        fill="#FFF4E2", outline="#D98B1F", size=18)
    d.line([(330, 300), (28, 300), (28, 990), (420, 990)],
           fill="#D98B1F", width=3)
    arrow(d, 420, 990, 420, 990, color="#D98B1F")
    d.text((50, 320), "由 API 写入", font=font(15), fill="#6B7A90")
    d.text((120, 860), "数据层与模型层位于服务层下方，\n推荐与分类共用同一份书目数据。",
           font=font(15), fill="#6B7A90", spacing=7)

    img.save(os.path.join(FIG, "architecture.png"))


def flow():
    W, H = 1240, 980
    img = Image.new("RGB", (W, H), "#F7FAFF")
    d = ImageDraw.Draw(img)
    d.text((W / 2, 44), "一次小说推荐请求的处理流程", font=font(34, True),
           fill="#1F2A3D", anchor="mm")

    steps = [
        ("① 用户输入需求", "Web 前端提交到 /api/recommend"),
        ("② 类型识别与关键词抽取", "13 类规则匹配 + jieba + 领域词保护"),
        ("③ 候选过滤与检索", "类型过滤 + TF-IDF / 标签匹配 / 榜单热度"),
        ("④ 生成推荐说明", "模板理由；配置 API 时由大模型润色"),
        ("⑤ 返回 Top-k 与卡片", "书名、类型、标签、简介、理由、链接"),
        ("⑥ 保存历史与反馈", "SQLite history.db"),
    ]
    colors = [("#E8F0FF", "#2F6FED"), ("#EAF7F3", "#15A58A"),
              ("#FFF4E2", "#D98B1F"), ("#E8F0FF", "#2F6FED"),
              ("#EAF7F3", "#15A58A"), ("#FFF4E2", "#D98B1F")]
    y = 105
    for i, (t1, t2) in enumerate(steps):
        fill, outline = colors[i]
        box(d, (240, y, 760, 84), t1 + "\n" + t2, fill=fill, outline=outline, size=20)
        if i < len(steps) - 1:
            arrow(d, 620, y + 84, 620, y + 110)
        y += 110
    d.text((W / 2, 900), "分类请求：书名 + 简介 → TF-IDF / BERT → Top-3 类型与置信度 → 写入历史",
           font=font(17), fill="#6B7A90", anchor="mm")
    img.save(os.path.join(FIG, "flow.png"))


if __name__ == "__main__":
    architecture()
    flow()
    print("diagrams generated")
