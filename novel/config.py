#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Project-wide constants for the novel genre assistant."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INDEX_DIR = DATA_DIR / "index"
FIGURE_DIR = ROOT / "docs" / "figures"
MODEL_DIR = ROOT / "models"

# The 13 male-oriented Qidian genres used in the course project.
GENRES = [
    "玄幻",
    "奇幻",
    "武侠",
    "仙侠",
    "都市",
    "现实",
    "军事",
    "历史",
    "游戏",
    "体育",
    "科幻",
    "悬疑灵异",
    "轻小说",
]

# Query terms that imply a genre.  Values are canonical labels.
GENRE_ALIASES = {
    "玄幻": ["玄幻", "异界", "异世", "高武", "升级流", "御兽"],
    "奇幻": ["奇幻", "魔法", "巫师", "剑与魔法", "史诗奇幻"],
    "武侠": ["武侠", "江湖", "武林", "侠客", "国术"],
    "仙侠": ["仙侠", "修仙", "修真", "飞升", "宗门"],
    "都市": ["都市", "校园", "总裁", "重生", "娱乐圈", "商战"],
    "现实": ["现实", "生活", "家庭", "职场", "时代"],
    "军事": ["军事", "战争", "军旅", "谍战", "抗战"],
    "历史": ["历史", "架空", "王朝", "三国", "权谋", "争霸"],
    "游戏": ["游戏", "网游", "电竞", "副本", "玩家"],
    "体育": ["体育", "篮球", "足球", "竞技", "球队"],
    "科幻": ["科幻", "星际", "末世", "机甲", "赛博", "未来"],
    "悬疑灵异": ["悬疑", "灵异", "推理", "惊悚", "怪谈", "侦探"],
    "轻小说": ["轻小说", "二次元", "恋爱日常", "吐槽", "原生幻想"],
}

DEFAULT_SPLIT = "data/books.csv"
RANDOM_SEED = 42

# Categories outside the current 13-class male-oriented Qidian scope.  They are
# used only to produce a clear "not supported" message, not as training labels.
UNSUPPORTED_GENRES = ["言情", "宫斗", "宅斗", "纯爱", "百合", "女频", "女频频道", "青春", "古言", "现言"]

# Optional OpenAI-compatible LLM configuration.  The app works without it.
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")
LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "30"))
