#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fill README result placeholders from the final metrics files."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
README = ROOT / "README.md"


def load(name: str) -> dict:
    path = DATA / name
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def pct(x: object) -> str:
    return f"{float(x or 0) * 100:.2f}%"


def f4(x: object) -> str:
    return f"{float(x or 0):.4f}"


def main() -> int:
    summary = load("dataset_summary.json")
    base = load("baseline_metrics.json")
    bert = load("bert_metrics.json")
    rec = load("recommend_eval_summary.json")
    modes = {m.get("mode"): m for m in rec.get("modes", []) if isinstance(m, dict)}
    mapping = {
        "N_BOOKS": str(summary.get("total", "")),
        "TFIDF_ACC": pct(base.get("test_accuracy")),
        "TFIDF_F1": pct(base.get("test_macro_f1")),
        "TFIDF_WF1": pct(base.get("test_weighted_f1")),
        "BERT_ACC": pct(bert.get("test_accuracy_mean")),
        "BERT_F1": pct(bert.get("test_macro_f1_mean")),
        "BERT_WF1": pct(bert.get("test_weighted_f1_mean")),
    }
    labels = {
        "GENRE_ONLY": "genre_only",
        "TFIDF": "tfidf_only",
        "KW": "keyword_only",
        "GA": "genre_aware",
    }
    for prefix, mode in labels.items():
        m = modes.get(mode, {})
        mapping[f"REC_{prefix}_P5"] = pct(m.get("genre_precision5"))
        mapping[f"REC_{prefix}_STRICT"] = pct(m.get("precision5"))
        mapping[f"REC_{prefix}_MRR"] = f4(m.get("mrr"))
        mapping[f"REC_{prefix}_NDCG"] = f4(m.get("ndcg5"))
    text = README.read_text(encoding="utf-8")
    for key, value in mapping.items():
        text = text.replace(f"<!-- {key} -->", value)
    README.write_text(text, encoding="utf-8")
    print("filled", len(mapping), "placeholders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
