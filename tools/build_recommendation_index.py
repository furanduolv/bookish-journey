#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build and save the TF-IDF recommendation index over all books."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, INDEX_DIR  # noqa: E402
from novel.recommender import RecommendationIndex  # noqa: E402


def main() -> int:
    df = pd.read_json(DATA_DIR / "books.jsonl", lines=True, dtype={"book_id": str})
    index = RecommendationIndex.from_dataframe(df)
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    index.save(INDEX_DIR / "recommend_index.pkl")
    meta = index.stats()
    meta["text_source"] = "title + tags + synopsis"
    meta["vectorizer"] = {
        "analyzer": "char",
        "ngram_range": [1, 2],
        "max_features": 60000,
        "min_df": 2,
        "sublinear_tf": True,
    }
    (INDEX_DIR / "index_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    # A quick smoke test.
    for q in ["我想看轻松搞笑的玄幻文，最好有御兽和系统", "推荐几本历史架空权谋争霸的小说"]:
        res = index.search(q, top_k=3)
        print("\nQUERY:", q)
        print("genre:", res["genre"], "keywords:", res["keywords"])
        for r in res["results"]:
            print(" ", r["title"], r["genre"], r["score"], r["reason"][:80])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
