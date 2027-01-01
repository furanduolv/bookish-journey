#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evaluate the recommendation pipeline with generated test-set queries.

For every test book we build a natural-language request from its genre and up
to two of its tags that also occur in another book of the same genre.  The
source book is excluded from the candidate set, so the task is "find similar
books", not "return the query book".  Four strategies are compared:

  genre_only     genre filter + source-page rank
  tfidf_only     pure text similarity, no genre filter
  keyword_only   text + tag + rank, no genre filter
  genre_aware    genre filter + text + tag + rank (default)

A book is strictly relevant when it has the requested genre and shares at
least one requested tag.  Metrics are averages over all generated queries.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, INDEX_DIR  # noqa: E402
from novel.recommender import RecommendationIndex  # noqa: E402

MODES = ["genre_only", "tfidf_only", "keyword_only", "genre_aware"]


def tag_match(a: str, b: str) -> bool:
    return bool(a) and bool(b) and (a in b or b in a)


def pick_query_tags(book: dict, genre_books: list[dict]) -> list[str]:
    tags: list[str] = []
    for tag in book.get("tags") or []:
        if not tag:
            continue
        if tag in {book.get("genre"), book.get("subgenre")}:
            continue
        if book.get("subgenre") and book["subgenre"] in tag:
            continue
        shared = any(
            tag_match(tag, other_tag)
            for other in genre_books
            if str(other.get("book_id")) != str(book.get("book_id"))
            for other_tag in (other.get("tags") or [])
        )
        if shared:
            tags.append(tag)
        if len(tags) >= 2:
            break
    return tags


def main() -> int:
    df = pd.read_json(DATA_DIR / "books.jsonl", lines=True, dtype={"book_id": str})
    index = RecommendationIndex.load(INDEX_DIR / "recommend_index.pkl")
    by_id = {str(b["book_id"]): b for b in index.books}
    genre_books: dict[str, list[dict]] = {}
    for book in index.books:
        genre_books.setdefault(book["genre"], []).append(book)

    test_books = [by_id[str(b)] for b in df.loc[df["split"] == "test", "book_id"].tolist()]
    queries: list[dict] = []
    for book in test_books:
        tags = pick_query_tags(book, genre_books.get(book["genre"], []))
        if not tags:
            continue
        if len(tags) == 2:
            q = f"我想看{book['genre']}类、{tags[0]}和{tags[1]}风格的小说"
        else:
            q = f"我想看{book['genre']}类、{tags[0]}风格的小说"
        queries.append(
            {
                "query_id": str(book["book_id"]),
                "book_id": str(book["book_id"]),
                "title": book["title"],
                "genre": book["genre"],
                "tags": tags,
                "query": q,
            }
        )
    print("queries:", len(queries), flush=True)

    rows: list[dict] = []
    for qi, item in enumerate(queries, start=1):
        genre = item["genre"]
        qtags = item["tags"]
        source_id = item["book_id"]
        # strict relevance: same genre + any tag overlap, source excluded
        relevant_ids = {
            str(b["book_id"])
            for b in genre_books.get(genre, [])
            if str(b["book_id"]) != source_id
            and any(tag_match(qt, rt) for qt in qtags for rt in (b.get("tags") or []))
        }
        if not relevant_ids:
            continue
        for mode in MODES:
            res = index.search(item["query"], top_k=5, mode=mode, exclude_book_id=source_id)
            results = res["results"]
            ids = [str(r["book_id"]) for r in results]
            rels = [1 if bid in relevant_ids else 0 for bid in ids]
            genre_hits = [1 if r["genre"] == genre else 0 for r in results]
            tag_hits = [
                1 if any(tag_match(qt, rt) for qt in qtags for rt in (r.get("tags") or [])) else 0
                for r in results
            ]
            dcg = sum(rel / math.log2(i + 2) for i, rel in enumerate(rels))
            ideal_len = min(len(relevant_ids), 5)
            idcg = sum(1 / math.log2(i + 2) for i in range(ideal_len))
            ndcg = dcg / idcg if idcg > 0 else 0.0
            first_rel = next((i + 1 for i, x in enumerate(rels) if x), 0)
            rows.append(
                {
                    "query_id": item["query_id"],
                    "book_id": source_id,
                    "title": item["title"],
                    "expected_genre": genre,
                    "query_tags": " | ".join(qtags),
                    "query": item["query"],
                    "mode": mode,
                    "genre_precision5": sum(genre_hits) / max(1, len(results)),
                    "tag_match5": sum(tag_hits) / max(1, len(results)),
                    "precision5": sum(rels) / max(1, len(results)),
                    "recall5": sum(rels) / len(relevant_ids),
                    "hit5": 1 if sum(rels) else 0,
                    "mrr": (1.0 / first_rel) if first_rel else 0.0,
                    "ndcg5": ndcg,
                    "latency_ms": res["latency_ms"],
                    "top5": " ; ".join(f"{r['title']}({r['genre']})" for r in results),
                }
            )
        if qi % 20 == 0:
            print(f"  evaluated {qi}/{len(queries)}", flush=True)

    per = pd.DataFrame(rows)
    per.to_csv(DATA_DIR / "recommend_eval_per_query.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(queries).to_csv(DATA_DIR / "recommend_queries.csv", index=False, encoding="utf-8-sig")

    metric_cols = [
        "genre_precision5", "tag_match5", "precision5", "recall5", "hit5", "mrr", "ndcg5", "latency_ms",
    ]
    summary_rows = []
    for mode in MODES:
        part = per[per["mode"] == mode]
        row = {"mode": mode, "num_queries": int(len(part))}
        for col in metric_cols:
            row[col] = round(float(part[col].mean()), 4) if len(part) else 0.0
        summary_rows.append(row)
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(DATA_DIR / "recommend_eval_summary.csv", index=False, encoding="utf-8-sig")
    summary = {
        "num_queries": int(per["query_id"].nunique()) if len(per) else 0,
        "top_k": 5,
        "modes": summary_rows,
        "relevance": "same genre and at least one shared query tag; source book excluded",
        "note": "Queries are generated from test-set books; candidates are all books.",
    }
    (DATA_DIR / "recommend_eval_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Save a few natural-language examples for the report and demo.
    example_queries = [
        "我想看轻松搞笑的玄幻文，最好有御兽和系统",
        "有没有节奏快、热血一点的都市异能小说",
        "推荐几本历史架空、权谋争霸的小说",
        "想看星际、末世、机甲类的科幻文",
        "来点轻松日常的轻小说，最好带点恋爱元素",
    ]
    examples = []
    for q in example_queries:
        res = index.search(q, top_k=3, mode="genre_aware")
        examples.append(
            {
                "query": q,
                "genre": res.get("genre", ""),
                "keywords": res.get("keywords", []),
                "answer": res.get("answer", ""),
                "top": [
                    {
                        "title": r.get("title", ""),
                        "genre": r.get("genre", ""),
                        "score": r.get("score", 0),
                        "reason": r.get("reason", ""),
                    }
                    for r in res.get("results", [])
                ],
            }
        )
    (DATA_DIR / "recommend_examples.json").write_text(
        json.dumps(examples, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(summary_df.to_string(index=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
