#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inference wrappers for the TF-IDF baseline and the fine-tuned RoBERTa."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from novel.config import DATA_DIR, MODEL_DIR

try:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
except Exception:  # pragma: no cover - the baseline can still run
    torch = None
    AutoModelForSequenceClassification = None
    AutoTokenizer = None


def _label_map() -> tuple[list[str], dict[str, int]]:
    path = DATA_DIR / "label_map.json"
    if path.exists():
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj["labels"], {k: int(v) for k, v in obj["label2id"].items()}
    # fallback (kept in the same order as the training data)
    labels = [
        "玄幻", "奇幻", "武侠", "仙侠", "都市", "现实", "军事", "历史",
        "游戏", "体育", "科幻", "悬疑灵异", "轻小说",
    ]
    return labels, {g: i for i, g in enumerate(labels)}


class BaselineClassifier:
    def __init__(self, model_dir: Path | None = None):
        self.model_dir = Path(model_dir or MODEL_DIR)
        self.labels, self.label2id = _label_map()
        self.available = False
        self.error = ""
        self.model_name = "TF-IDF + LogisticRegression"
        self.vectorizer = None
        self.model = None
        try:
            self.vectorizer = joblib.load(self.model_dir / "tfidf_vectorizer.pkl")
            self.model = joblib.load(self.model_dir / "logreg.pkl")
            self.available = True
        except Exception as exc:  # noqa: BLE001
            self.error = f"baseline model not loaded: {exc}"

    def predict(self, text: str, top_k: int = 3) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "model": self.model_name, "error": self.error}
        from novel.text import normalize_for_tfidf  # ensure module import on load

        t0 = time.perf_counter()
        try:
            X = self.vectorizer.transform([text])
            proba_raw = self.model.predict_proba(X)[0]
            proba = np.zeros(len(self.labels), dtype=float)
            for j, cls in enumerate(self.model.classes_):
                proba[int(cls)] = proba_raw[j]
            order = np.argsort(-proba)[: max(1, top_k)]
            top = [
                {"genre": self.labels[int(i)], "prob": round(float(proba[int(i)]), 4)}
                for i in order
            ]
            latency = (time.perf_counter() - t0) * 1000
            return {
                "available": True,
                "model": self.model_name,
                "pred": top[0]["genre"],
                "confidence": top[0]["prob"],
                "top3": top,
                "latency_ms": round(float(latency), 2),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "available": False,
                "model": self.model_name,
                "error": f"baseline inference failed: {exc}",
            }


class BertClassifier:
    def __init__(self, model_dir: Path | None = None):
        self.model_dir = Path(model_dir or MODEL_DIR) / "bert-genre"
        self.labels, self.label2id = _label_map()
        self.available = False
        self.error = ""
        self.model_name = "Chinese RoBERTa (fine-tuned)"
        self.tokenizer = None
        self.model = None
        self.device = None
        try:
            if torch is None or AutoModelForSequenceClassification is None:
                raise RuntimeError("torch/transformers not installed")
            if not self.model_dir.exists():
                raise FileNotFoundError(str(self.model_dir))
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            self.tokenizer = AutoTokenizer.from_pretrained(str(self.model_dir))
            self.model = AutoModelForSequenceClassification.from_pretrained(str(self.model_dir))
            self.model.to(self.device)
            self.model.eval()
            self.available = True
            # Warm up CUDA/inference kernels so the first user request is not slow.
            try:
                self.predict("测试")
            except Exception:
                pass
        except Exception as exc:  # noqa: BLE001
            self.error = f"BERT model not loaded: {exc}"

    def predict(self, text: str, top_k: int = 3, max_length: int = 256) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "model": self.model_name, "error": self.error}
        t0 = time.perf_counter()
        try:
            enc = self.tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=max_length,
                return_token_type_ids=False,
            )
            enc = {k: v.to(self.device) for k, v in enc.items()}
            with torch.no_grad():
                logits = self.model(**enc).logits
            proba = torch.softmax(logits, dim=-1).cpu().numpy()[0]
            order = np.argsort(-proba)[: max(1, top_k)]
            top = [
                {"genre": self.labels[int(i)], "prob": round(float(proba[int(i)]), 4)}
                for i in order
            ]
            latency = (time.perf_counter() - t0) * 1000
            return {
                "available": True,
                "model": self.model_name,
                "pred": top[0]["genre"],
                "confidence": top[0]["prob"],
                "top3": top,
                "latency_ms": round(float(latency), 2),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "available": False,
                "model": self.model_name,
                "error": f"BERT inference failed: {exc}",
            }
