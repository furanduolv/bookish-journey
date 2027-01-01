#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Content-based novel recommendation with a genre-aware filter.

The index contains a TF-IDF matrix over title + tags + synopsis.  A query is
first parsed into a requested genre and content terms; candidates are filtered
by genre, then combined with text similarity, tag match, and the source rank
from the Qidian category page.
"""

from __future__ import annotations

import json
import logging
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from novel.config import GENRE_ALIASES, GENRES, UNSUPPORTED_GENRES
from novel.text import normalize_for_tfidf

try:  # jieba is available in the project's conda environment
    import jieba

    jieba.setLogLevel(logging.WARNING)
except Exception:  # pragma: no cover - graceful fallback
    jieba = None

DOMAIN_WORDS = [
    "御兽", "御兽流", "系统流", "升级流", "重生", "穿越", "无限流", "副本",
    "克苏鲁", "规则怪谈", "种田", "基建", "幕后", "沙雕", "无敌", "轻松",
    "搞笑", "热血", "爽文", "甜宠", "虐恋", "群像", "日常", "恋爱", "电竞",
    "网游", "末世", "星际", "机甲", "赛博", "修仙", "修真", "宗门", "江湖",
    "武林", "魔法", "巫师", "剑与魔法", "权谋", "争霸", "架空", "王朝",
    "三国", "谍战", "抗战", "军旅", "篮球", "足球", "体育", "悬疑", "灵异",
    "推理", "惊悚", "怪谈", "侦探", "二次元", "原生幻想", "恋爱日常", "吐槽",
]
if jieba is not None:
    for _word in DOMAIN_WORDS:
        try:
            jieba.add_word(_word)
        except Exception:
            pass

STOPWORDS = {
    "我", "我们", "你", "你们", "他", "他们", "她", "她们", "它", "它们",
    "想", "想看", "想找", "找", "找一", "找一本", "推荐", "推荐几本",
    "有没有", "有", "没有", "一本", "几本", "看", "阅读", "读", "请",
    "帮我", "给我", "想要", "希望", "能", "可以", "适合", "符合", "心意",
    "需求", "要求", "小说", "书", "文", "类型", "类", "题材", "风格",
    "作品", "男生", "男生频道", "网文", "网络小说", "好看", "精彩",
    "不错", "值得", "经典", "的", "了", "吗", "呢", "吧", "啊", "和",
    "与", "或", "以及", "这", "那", "这个", "那个", "这些", "那些",
    "一点", "一些", "最好", "更", "比较", "很", "非常", "特别", "最",
    "太", "就", "都", "也", "还", "又", "在", "是", "有", "无", "请帮我",
    "麻烦", "谢谢", "你好", "您好", "一下", "几个", "本", "部", "篇",
    "种", "个", "几个", "那些", "这种", "那种",
}


def _flatten_aliases() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for genre in GENRES:
        for alias in GENRE_ALIASES.get(genre, []):
            if alias and alias != genre:
                rows.append((alias, genre))
    rows.sort(key=lambda x: (-len(x[0]), x[0]))
    return rows


ALIAS_ROWS = _flatten_aliases()


def detect_genre(query: str) -> tuple[str | None, str | None]:
    """Return (genre, unsupported_genre).  Rule-based, deterministic."""
    text = str(query or "")
    scores: dict[str, int] = {}
    positions: dict[str, int] = {}
    for genre in GENRES:
        score = 0
        pos = 10**9
        if genre in text:
            score += 4
            pos = min(pos, text.find(genre))
        else:
            for alias, alias_genre in ALIAS_ROWS:
                if alias_genre != genre:
                    continue
                idx = text.find(alias)
                if idx >= 0:
                    score += 2
                    pos = min(pos, idx)
                    # "都市文/历史类/题材" style suffix makes it stronger.
                    tail = text[idx + len(alias) : idx + len(alias) + 3]
                    if any(tail.startswith(s) for s in ("小说", "文", "类", "题材", "类型")):
                        score += 1
        if score:
            scores[genre] = score
            positions[genre] = pos
    if scores:
        best = sorted(scores, key=lambda g: (-scores[g], positions[g], -len(g)))[0]
        return best, None
    for bad in UNSUPPORTED_GENRES:
        if bad in text:
            return None, bad
    return None, None


def _cut(text: str) -> list[str]:
    if jieba is not None:
        return [t.strip() for t in jieba.lcut(text) if t.strip()]
    return re.findall(r"[\u4e00-\u9fff]{2,4}|[A-Za-z0-9]+", text)


def _is_exact_genre_token(token: str) -> bool:
    if token in GENRES:
        return True
    for suffix in ("小说", "文", "类", "题材", "类型", "频道"):
        if token.endswith(suffix):
            stem = token[: -len(suffix)]
            if stem in GENRES:
                return True
    return False


def extract_terms(query: str, limit: int = 8) -> list[str]:
    """Extract content terms, dropping request words and exact genre labels."""
    terms: list[str] = []
    for token in _cut(str(query or "")):
        token = token.strip("，。！？、；：,.!?;:（）()[]【】\"'“”‘’ ")
        if not token or token in STOPWORDS:
            continue
        if _is_exact_genre_token(token):
            continue
        if token.isdigit():
            continue
        if len(token) == 1 and token not in {"快", "爽", "甜", "虐", "燃"}:
            continue
        if token not in terms:
            terms.append(token)
        if len(terms) >= limit:
            break
    # jieba may split a domain word such as 御兽 into single characters.  Add
    # protected content terms from the original query when that happens.
    for word in DOMAIN_WORDS:
        if word in query and word not in terms and not _is_exact_genre_token(word):
            if not any(word in t or t in word for t in terms):
                terms.append(word)
        if len(terms) >= limit:
            break
    return terms


def _keyword_sentence(terms: list[str]) -> str:
    if terms:
        return "我抓到的关键词是「" + "、".join(terms[:6]) + "」。"
    return "这句话里没有特别具体的关键词，我就按整体描述来找。"


def _compact_reason(item: dict[str, Any], requested_genre: str | None) -> str:
    """Return a short reason suitable for a spoken-style paragraph."""
    reason = str(item.get("reason") or "").strip()
    if requested_genre:
        reason = reason.replace(f"属于{requested_genre}类，符合你想要的类型，", "")
    return reason.rstrip("。 ")


def _conversational_answer(
    terms: list[str],
    genre: str | None,
    unsupported: str | None,
    results: list[dict[str, Any]],
    candidate_count: int,
    genre_for_filter: str | None,
    method_natural: str,
    mode: str,
) -> str:
    """Build the user-facing reply as one conversational paragraph.

    It always mentions the extracted keywords and gives a reason for every
    recommended book; the structured cards remain as supporting details.
    """
    keyword_sentence = _keyword_sentence(terms)
    if not results:
        if genre_for_filter:
            return (
                f"你想看的是「{genre_for_filter}」类小说，{keyword_sentence}"
                f"我按{method_natural}找了一遍，但这个类型暂时没有合适的候选。"
                "你可以换一个类型，或者少说一个限制词再试。"
            )
        return (
            f"{keyword_sentence}我没有找到匹配的小说，可以换一种说法，"
            "或者直接说类型，比如「玄幻」「都市」「历史」。"
        )

    if unsupported:
        lead = (
            f"你提到的「{unsupported}」不在当前支持的 13 个类型里；"
            f"我先按关键词在全部 {candidate_count} 本小说里找了一圈，"
            "下面这些结果可能不够贴切。"
        )
    elif genre_for_filter:
        lead = (
            f"你想看的是「{genre_for_filter}」类小说，{keyword_sentence}"
            f"在这 {candidate_count} 本候选里，我按{method_natural}比较后，"
            "排在前面的几本是："
        )
    elif genre:
        if mode == "tfidf_only":
            lead = (
                f"你提到了「{genre}」类，不过这次没有按类型过滤，"
                f"而是在全部 {candidate_count} 本小说里按{method_natural}找的，"
                f"{keyword_sentence}排在前面的几本是："
            )
        else:
            lead = (
                f"你提到了「{genre}」类，不过这次是按关键词在全部 "
                f"{candidate_count} 本小说里找的，{keyword_sentence}"
                f"我按{method_natural}比较后，排在前面的几本是："
            )
    else:
        if mode == "tfidf_only":
            lead = (
                f"你没有限定类型，这次按{method_natural}在全部 "
                f"{candidate_count} 本小说里找了一圈，{keyword_sentence}"
                "排在前面的几本是："
            )
        else:
            lead = (
                f"你没有限定类型，{keyword_sentence}我在全部 "
                f"{candidate_count} 本小说里按{method_natural}比较后，"
                "排在前面的几本是："
            )

    books = []
    for item in results:
        title = str(item.get("title") or "")
        reason = _compact_reason(item, genre_for_filter) or "综合匹配度较高"
        books.append(f"《{title}》{reason}")
    answer = lead + "；".join(books) + "。"
    if unsupported:
        answer += "如果你更想找的是这个未覆盖类型，目前版本还没有相应数据，可以换一个已支持的类型再试。"
    else:
        first = str(results[0].get("title") or "")
        answer += f"如果只挑一本，我会先点开《{first}》。"
    return answer


@dataclass
class RecommendationIndex:
    books: list[dict[str, Any]]
    vectorizer: TfidfVectorizer
    matrix: Any
    total_books: int = 0

    def __post_init__(self) -> None:
        if not self.total_books:
            self.total_books = len(self.books)

    @classmethod
    def from_dataframe(cls, df: pd.DataFrame) -> "RecommendationIndex":
        if "rec_text" not in df.columns:
            raise ValueError("dataframe must contain rec_text")
        vec = TfidfVectorizer(
            analyzer="char",
            ngram_range=(1, 2),
            max_features=60000,
            min_df=2,
            sublinear_tf=True,
            preprocessor=normalize_for_tfidf,
            lowercase=False,
        )
        matrix = vec.fit_transform(df["rec_text"].astype(str).tolist())
        books = df.to_dict(orient="records")
        for book in books:
            if isinstance(book.get("tags"), str):
                book["tags"] = [t for t in re.split(r"\s*\|\s*", book["tags"]) if t]
            if not isinstance(book.get("tags"), list):
                book["tags"] = []
        return cls(books=books, vectorizer=vec, matrix=matrix, total_books=len(books))

    @classmethod
    def load(cls, path: str | Path) -> "RecommendationIndex":
        obj = joblib.load(path)
        return cls(
            books=obj["books"],
            vectorizer=obj["vectorizer"],
            matrix=obj["matrix"],
            total_books=obj.get("total_books", len(obj["books"])),
        )

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "books": self.books,
                "vectorizer": self.vectorizer,
                "matrix": self.matrix,
                "total_books": self.total_books,
            },
            path,
            compress=3,
        )

    @staticmethod
    def _rank_score(rank: Any) -> float:
        try:
            r = int(rank)
        except Exception:
            return 0.0
        r = max(1, min(r, 30))
        return max(0.0, 1.0 - (r - 1) / 29.0)

    def search(
        self,
        query: str,
        top_k: int = 5,
        mode: str = "genre_aware",
        exclude_book_id: str | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        query = str(query or "").strip()
        genre, unsupported = detect_genre(query)
        terms = extract_terms(query)
        mode = mode if mode in {"genre_aware", "keyword_only", "tfidf_only", "genre_only"} else "genre_aware"

        if mode == "tfidf_only":
            genre_for_filter = None
            weight_text, weight_tag, weight_rank = 1.0, 0.0, 0.0
            method_label = "纯文本相似度（不限定类型）"
            method_natural = "文本相似度"
        elif mode == "genre_only":
            genre_for_filter = genre
            weight_text, weight_tag, weight_rank = 0.0, 0.0, 1.0
            method_label = "类型过滤和榜单热度"
            method_natural = "类型和榜单热度"
        elif mode == "keyword_only":
            genre_for_filter = None
            weight_text, weight_tag, weight_rank = 0.70, 0.20, 0.10
            method_label = "内容相似度、标签匹配和榜单热度（不限定类型）"
            method_natural = "关键词、标签、内容相似度和榜单热度"
        else:
            genre_for_filter = genre
            if genre:
                weight_text, weight_tag, weight_rank = 0.62, 0.25, 0.13
                method_label = "类型过滤、内容相似度、标签匹配和榜单热度"
                method_natural = "类型、标签、内容相似度和榜单热度"
            else:
                weight_text, weight_tag, weight_rank = 0.70, 0.20, 0.10
                method_label = "内容相似度、标签匹配和榜单热度"
                method_natural = "关键词、标签、内容相似度和榜单热度"

        candidates: list[int] = []
        for idx, book in enumerate(self.books):
            if exclude_book_id and str(book.get("book_id")) == str(exclude_book_id):
                continue
            if genre_for_filter and book.get("genre") != genre_for_filter:
                continue
            candidates.append(idx)
        if not candidates:
            latency_ms = (time.perf_counter() - t0) * 1000
            answer = _conversational_answer(
                terms, genre, unsupported, [], 0, genre_for_filter, method_natural, mode
            )
            return {
                "query": query,
                "genre": genre or "",
                "unsupported_genre": unsupported or "",
                "keywords": terms,
                "answer": answer,
                "results": [],
                "candidate_count": 0,
                "total_books": self.total_books,
                "method": mode,
                "method_label": method_label,
                "method_natural": method_natural,
                "latency_ms": round(float(latency_ms), 2),
            }

        q_for_tfidf = " ".join(terms) if terms else query
        q_vec = self.vectorizer.transform([q_for_tfidf])
        sims = (self.matrix[candidates] @ q_vec.T).toarray().ravel()
        max_sim = float(sims.max()) if len(sims) else 0.0

        rows: list[dict[str, Any]] = []
        for pos, idx in enumerate(candidates):
            book = self.books[idx]
            tags = book.get("tags") or []
            title = str(book.get("title", ""))
            desc = str(book.get("description", ""))
            tag_text = " ".join(tags)
            tag_hits = [t for t in terms if any(t in tg or tg in t for tg in tags)]
            text_hits = [t for t in terms if t and (t in title or t in desc)]
            if terms:
                tag_match = min(
                    1.0,
                    0.6 * len(tag_hits) / len(terms) + 0.4 * len(text_hits) / len(terms),
                )
            else:
                tag_match = 0.0
            rank_score = self._rank_score(book.get("source_rank"))
            sim = float(sims[pos])
            sim_norm = sim / max_sim if max_sim > 0 else 0.0
            score = weight_text * sim_norm + weight_tag * tag_match + weight_rank * rank_score
            rows.append(
                {
                    "index": idx,
                    "simp": sim,
                    "sim_norm": sim_norm,
                    "tag_match": tag_match,
                    "rank_score": rank_score,
                    "score": score,
                    "tag_hits": tag_hits,
                    "text_hits": text_hits,
                }
            )
        rows.sort(key=lambda r: (-r["score"], -r["simp"], int(r["rank_score"])))
        rows = rows[: max(1, top_k)]

        results: list[dict[str, Any]] = []
        for row in rows:
            book = self.books[row["index"]]
            tags = book.get("tags") or []
            rank = book.get("source_rank")
            parts: list[str] = []
            book_genre = book.get("genre")
            if book_genre:
                if genre and book_genre == genre:
                    parts.append(f"属于{book_genre}类，符合你想要的类型")
                else:
                    parts.append(f"属于{book_genre}类")
            if row["tag_hits"]:
                parts.append("标签命中「" + "、".join(row["tag_hits"][:3]) + "」")
            elif row["text_hits"]:
                parts.append("简介/书名提到「" + "、".join(row["text_hits"][:3]) + "」")
            try:
                if int(rank) <= 30:
                    parts.append(f"起点{book.get('genre')}分类页第{int(rank)}位")
            except Exception:
                pass
            if row["simp"] > 0:
                parts.append(f"内容相似度{row['simp']:.2f}")
            reason = "，".join(parts) + "。" if parts else "综合匹配度较高。"
            results.append(
                {
                    "book_id": str(book.get("book_id", "")),
                    "title": book.get("title", ""),
                    "author": book.get("author", ""),
                    "genre": book.get("genre", ""),
                    "subgenre": book.get("subgenre", ""),
                    "tags": tags,
                    "description": book.get("description", ""),
                    "url": book.get("url", ""),
                    "source_rank": book.get("source_rank"),
                    "score": round(float(row["score"]), 4),
                    "text_sim": round(float(row["simp"]), 4),
                    "tag_match": round(float(row["tag_match"]), 4),
                    "rank_score": round(float(row["rank_score"]), 4),
                    "reason": reason,
                    "matched_tags": row["tag_hits"][:4],
                    "matched_terms": row["text_hits"][:4],
                }
            )

        candidate_count = len(candidates)
        answer = _conversational_answer(
            terms,
            genre,
            unsupported,
            results,
            candidate_count,
            genre_for_filter,
            method_natural,
            mode,
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        return {
            "query": query,
            "genre": genre or "",
            "unsupported_genre": unsupported or "",
            "keywords": terms,
            "answer": answer,
            "results": results,
            "candidate_count": candidate_count,
            "total_books": self.total_books,
            "method": mode,
            "method_label": method_label,
            "method_natural": method_natural,
            "latency_ms": round(float(latency_ms), 2),
        }

    def stats(self) -> dict[str, Any]:
        from collections import Counter

        genres = Counter(b.get("genre", "") for b in self.books)
        return {
            "total_books": self.total_books,
            "num_genres": len(genres),
            "genres": dict(genres),
            "matrix_shape": list(self.matrix.shape),
            "vocab_size": len(self.vectorizer.vocabulary_),
        }
