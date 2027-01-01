#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clean the crawled Qidian metadata and build a grouped 70/15/15 split.

Output:
  data/books.csv / books.jsonl       cleaned dataset with split and text fields
  data/label_map.json                13 genre labels -> ids
  data/dataset_summary.json          counts, length stats, top tags
  data/splits.json                   book ids per split
  data/books_sample.csv              small sample for a public repo

The classification text is title + synopsis (no tags/genre).  Tags are kept in
``rec_text`` for the recommendation module, avoiding label leakage into the
genre classifier.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, GENRES, RAW_DIR, RANDOM_SEED  # noqa: E402


def clean_text(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def main() -> int:
    raw_path = RAW_DIR / "qidian_books.jsonl"
    if not raw_path.exists():
        print(f"missing {raw_path}; run tools/crawl_qidian_metadata.py first")
        return 1
    df = pd.read_json(raw_path, lines=True, dtype={"book_id": str})
    print("raw records:", len(df))

    for col in ["book_id", "title", "author", "genre", "subgenre", "description", "status"]:
        if col not in df.columns:
            df[col] = ""
    df["title"] = df["title"].map(clean_text)
    df["author"] = df["author"].map(clean_text)
    df["genre"] = df["genre"].map(clean_text)
    df["subgenre"] = df["subgenre"].map(clean_text)
    df["description"] = df["description"].map(clean_text)
    df["status"] = df["status"].map(clean_text)
    df["latest_chapter"] = df.get("latest_chapter", "").map(clean_text)
    df["source_category"] = df.get("source_category", "").map(clean_text)
    df["source_subcategory"] = df.get("source_subcategory", "").map(clean_text)

    # Normalise a few possible label variants.
    df["genre"] = df["genre"].replace({
        "悬疑": "悬疑灵异",
        "悬疑灵异类": "悬疑灵异",
        "轻小说类": "轻小说",
    })
    df = df[df["genre"].isin(GENRES)].copy()
    df = df.drop_duplicates("book_id").drop_duplicates("title")

    # Drop clearly unusable synopses and very short records.
    bad_desc = {"", "暂无简介", "暂无简介。", "暂无简介...", "暂无简介…", "无", "暂无"}
    df = df[
        (df["title"].str.len() >= 2)
        & (df["author"].str.len() >= 1)
        & (~df["description"].isin(bad_desc))
        & (~df["description"].str.contains("暂无简介", na=False))
        & (df["description"].str.len() >= 30)
    ].copy()

    # Cap per genre.  The crawler targets 60 per source genre; the book page's
    # primary genre occasionally differs, so rebalance by the primary genre.
    df["_rank"] = pd.to_numeric(df.get("source_rank"), errors="coerce").fillna(9999)
    df = df.sort_values(["genre", "_rank", "title"]).reset_index(drop=True)
    capped = []
    for genre in GENRES:
        part = df[df["genre"] == genre].head(60)
        capped.append(part)
        print(f"  {genre}: {len(part)}")
    df = pd.concat(capped, ignore_index=True)
    df = df[df["genre"].isin(GENRES)].copy()
    print("after cleaning/capping:", len(df))

    # Stable ids and labels.
    label2id = {g: i for i, g in enumerate(GENRES)}
    id2label = {str(i): g for i, g in enumerate(GENRES)}
    df["label_id"] = df["genre"].map(label2id).astype(int)

    def join_tags(tags: object) -> str:
        if isinstance(tags, list):
            out = []
            for t in tags:
                t = clean_text(t)
                if t and t not in out:
                    out.append(t)
            return " | ".join(out)
        return clean_text(tags)

    df["tag_text"] = df.get("tags", "").map(join_tags)
    df["tags"] = df["tag_text"].map(lambda s: [x for x in s.split(" | ") if x])
    df["text"] = (df["title"] + "。" + df["description"]).str.strip()
    df["rec_text"] = (
        df["title"] + " " + df["tag_text"].str.replace("|", " ", regex=False) + " " + df["description"]
    ).str.strip()

    # Group split by author, stratified by genre.  Using 20 folds and taking
    # 14/3/3 folds gives 70/15/15 while preventing author leakage.
    df["group"] = df["author"].replace("", "unknown")
    df["fold"] = -1
    split_note = "StratifiedGroupKFold by author (20 folds, 14/3/3)"
    try:
        sgkf = StratifiedGroupKFold(n_splits=20, shuffle=True, random_state=RANDOM_SEED)
        for fold, (_, test_idx) in enumerate(sgkf.split(df, df["label_id"], df["group"])):
            df.loc[test_idx, "fold"] = fold
        if (df["fold"] < 0).any():
            raise ValueError("some rows did not receive a fold")
        df["split"] = np.where(df["fold"] <= 13, "train", np.where(df["fold"] <= 16, "val", "test"))
    except Exception as exc:  # noqa: BLE001
        print("group split failed, falling back to stratified book split:", exc)
        split_note = "stratified book split (group split unavailable)"
        train_idx, temp_idx = train_test_split(
            np.arange(len(df)), test_size=0.30, stratify=df["label_id"], random_state=RANDOM_SEED
        )
        val_idx, test_idx = train_test_split(
            temp_idx, test_size=0.50, stratify=df.loc[temp_idx, "label_id"], random_state=RANDOM_SEED
        )
        df["split"] = "train"
        df.loc[val_idx, "split"] = "val"
        df.loc[test_idx, "split"] = "test"

    overlap = {}
    for a, b in [("train", "val"), ("train", "test"), ("val", "test")]:
        overlap[f"{a}_{b}"] = len(
            set(df.loc[df["split"] == a, "author"]) & set(df.loc[df["split"] == b, "author"])
        )

    # Summary stats.
    counts = df["genre"].value_counts().reindex(GENRES, fill_value=0).to_dict()
    split_counts = (
        df.groupby(["split", "genre"])
        .size()
        .unstack(fill_value=0)
        .reindex(index=["train", "val", "test"], columns=GENRES, fill_value=0)
        .fillna(0)
    )
    top_tags = {}
    tag_counter = Counter()
    for _, row in df.iterrows():
        tags = row["tags"]
        if isinstance(tags, list):
            tag_counter.update(tags)
            top_tags[row["genre"]] = Counter(tags)
    top_tags_out = {
        g: [t for t, _ in top_tags.get(g, Counter()).most_common(12)] for g in GENRES
    }
    summary = {
        "total": int(len(df)),
        "genres": GENRES,
        "counts_by_genre": {k: int(v) for k, v in counts.items()},
        "split_counts": {
            s: {g: int(split_counts.loc[s, g]) for g in GENRES} for s in ["train", "val", "test"]
        },
        "split_sizes": {s: int((df["split"] == s).sum()) for s in ["train", "val", "test"]},
        "split_method": split_note,
        "author_overlap": overlap,
        "unique_authors": int(df["author"].nunique()),
        "unique_titles": int(df["title"].nunique()),
        "avg_description_chars": round(float(df["description"].str.len().mean()), 1),
        "total_description_chars": int(df["description"].str.len().sum()),
        "avg_description_chars_by_genre": {
            g: round(float(df[df["genre"] == g]["description"].str.len().mean()), 1)
            for g in GENRES
        },
        "median_description_chars": float(df["description"].str.len().median()),
        "max_description_chars": int(df["description"].str.len().max()),
        "avg_tags": round(float(df["tags"].map(len).mean()), 2),
        "unique_tags": int(len(tag_counter)),
        "top_tags": dict(tag_counter.most_common(30)),
        "top_tags_by_genre": top_tags_out,
        "crawl_source": "Qidian mobile public book/category pages",
        "note": "Metadata and synopses only; no chapter/full-text content was crawled.",
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out_cols = [
        "book_id", "title", "author", "genre", "subgenre", "tags", "tag_text",
        "description", "status", "latest_chapter", "url", "source_category",
        "source_subcategory", "source_page", "source_rank", "text", "rec_text",
        "label_id", "group", "fold", "split",
    ]
    out_df = df[[c for c in out_cols if c in df.columns]].copy()
    out_df.to_csv(DATA_DIR / "books.csv", index=False, encoding="utf-8-sig")
    with (DATA_DIR / "books.jsonl").open("w", encoding="utf-8") as f:
        for rec in out_df.to_dict(orient="records"):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (DATA_DIR / "label_map.json").write_text(
        json.dumps({"labels": GENRES, "label2id": label2id, "id2label": id2label}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (DATA_DIR / "dataset_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    splits = {
        s: out_df.loc[out_df["split"] == s, "book_id"].astype(str).tolist()
        for s in ["train", "val", "test"]
    }
    (DATA_DIR / "splits.json").write_text(json.dumps(splits, ensure_ascii=False, indent=2), encoding="utf-8")
    sample = out_df.groupby("genre", group_keys=False).head(3).copy()
    sample.to_csv(DATA_DIR / "books_sample.csv", index=False, encoding="utf-8-sig")
    print(json.dumps({k: summary[k] for k in ["total", "counts_by_genre", "split_sizes", "split_method", "author_overlap"]}, ensure_ascii=False, indent=2))
    print("wrote", DATA_DIR / "books.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
