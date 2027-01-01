#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate classification / recommendation figures from result files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, FIGURE_DIR, GENRES  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
FIGURE_DIR.mkdir(parents=True, exist_ok=True)

BLUE = "#C77D1A"
TEAL = "#7A4E12"
AMBER = "#E0A12F"
GRAY = "#A18A6A"
PALETTE = ["#C77D1A", "#7A4E12", "#E0A12F", "#B23A0A"]


def load_json(name: str) -> dict:
    path = DATA_DIR / name
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save(fig, name: str) -> None:
    fig.savefig(FIGURE_DIR / name, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def genre_distribution(summary: dict) -> None:
    split = summary.get("split_counts", {})
    labels = summary.get("genres", GENRES)
    train = [split.get("train", {}).get(g, 0) for g in labels]
    val = [split.get("val", {}).get(g, 0) for g in labels]
    test = [split.get("test", {}).get(g, 0) for g in labels]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.bar(x, train, label="训练", color=BLUE, width=0.72)
    ax.bar(x, val, bottom=train, label="验证", color=TEAL, width=0.72)
    ax.bar(x, test, bottom=np.array(train) + np.array(val), label="测试", color=AMBER, width=0.72)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    ax.set_ylabel("样本数")
    ax.set_title("各类型训练 / 验证 / 测试样本数量", fontsize=14)
    ax.legend(frameon=False, ncol=3, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    save(fig, "genre_distribution.png")


def description_length(summary: dict) -> None:
    values = summary.get("avg_description_chars_by_genre", {})
    labels = summary.get("genres", GENRES)
    pairs = [(g, float(values.get(g, 0))) for g in labels]
    pairs.sort(key=lambda x: x[1])
    labels_sorted = [p[0] for p in pairs]
    vals = [p[1] for p in pairs]
    fig, ax = plt.subplots(figsize=(8.8, 6.2))
    ax.barh(labels_sorted, vals, color=TEAL, height=0.65)
    for y, v in enumerate(vals):
        ax.text(v + 1, y, f"{v:.0f}", va="center", fontsize=9, color="#5A3D1B")
    ax.set_xlabel("平均简介长度（字符）")
    ax.set_title("各类型简介平均长度", fontsize=14)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", alpha=0.2)
    save(fig, "description_length.png")


def classification_metrics(base: dict, bert: dict) -> None:
    metrics = ["准确率", "宏平均 F1", "加权 F1"]
    bvals = [base.get("test_accuracy", 0), base.get("test_macro_f1", 0), base.get("test_weighted_f1", 0)]
    rvals = [
        bert.get("test_accuracy_mean", 0),
        bert.get("test_macro_f1_mean", 0),
        bert.get("test_weighted_f1_mean", 0),
    ]
    x = np.arange(len(metrics))
    width = 0.34
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    ax.bar(x - width / 2, bvals, width, label="TF-IDF + LR", color=BLUE)
    ax.bar(x + width / 2, rvals, width, label="RoBERTa", color=TEAL)
    for i, v in enumerate(bvals):
        ax.text(i - width / 2, v + 0.012, f"{v * 100:.1f}%", ha="center", fontsize=9)
    for i, v in enumerate(rvals):
        ax.text(i + width / 2, v + 0.012, f"{v * 100:.1f}%", ha="center", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, fontsize=11)
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_ylabel("分数")
    ax.set_title("分类模型评测结果", fontsize=14)
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    save(fig, "classification_metrics.png")


def confusion_matrix() -> None:
    path = DATA_DIR / "bert_confusion_matrix.csv"
    title = "BERT 在测试集上的混淆矩阵"
    if not path.exists():
        path = DATA_DIR / "baseline_confusion_matrix.csv"
        title = "TF-IDF 在测试集上的混淆矩阵"
    if not path.exists():
        return
    df = pd.read_csv(path, index_col=0)
    labels = list(df.index)
    matrix = df.to_numpy()
    fig, ax = plt.subplots(figsize=(10.5, 8.8))
    im = ax.imshow(matrix, interpolation="nearest", cmap="YlOrBr")
    ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel("预测类型")
    ax.set_ylabel("真实类型")
    ax.set_title(title, fontsize=14)
    threshold = matrix.max() / 2 if matrix.size else 0
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            v = int(matrix[i, j])
            if v:
                ax.text(j, i, str(v), ha="center", va="center",
                        color="white" if v > threshold else "#4A2F12", fontsize=7)
    fig.tight_layout()
    save(fig, "confusion_matrix.png")


def per_class_f1() -> None:
    bpath = DATA_DIR / "baseline_per_class_f1.csv"
    rpath = DATA_DIR / "bert_per_class_f1.csv"
    if not bpath.exists() or not rpath.exists():
        return
    b = pd.read_csv(bpath, encoding="utf-8-sig").set_index("genre")
    r = pd.read_csv(rpath, encoding="utf-8-sig").set_index("genre")
    labels = [g for g in GENRES if g in b.index or g in r.index]
    bvals = [float(b.loc[g, "f1"]) if g in b.index else 0.0 for g in labels]
    rvals = [float(r.loc[g, "f1"]) if g in r.index else 0.0 for g in labels]
    y = np.arange(len(labels))
    height = 0.36
    fig, ax = plt.subplots(figsize=(9.2, 7.0))
    ax.barh(y + height / 2, bvals, height, label="TF-IDF + LR", color=BLUE)
    ax.barh(y - height / 2, rvals, height, label="RoBERTa", color=TEAL)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlim(0, 1.0)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_xlabel("F1")
    ax.set_title("各类型 F1 对比", fontsize=14)
    ax.legend(frameon=False, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", alpha=0.2)
    save(fig, "per_class_f1.png")


def recommendation_metrics(summary: dict) -> None:
    modes = {m.get("mode"): m for m in summary.get("modes", []) if isinstance(m, dict)}
    order = ["genre_only", "tfidf_only", "keyword_only", "genre_aware"]
    names = {"genre_only": "仅类型", "tfidf_only": "纯文本", "keyword_only": "关键词", "genre_aware": "类型感知"}
    metrics = [
        ("genre_precision5", "Genre P@5"),
        ("precision5", "Strict P@5"),
        ("mrr", "MRR"),
        ("ndcg5", "NDCG@5"),
    ]
    x = np.arange(len(metrics))
    width = 0.2
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    for i, mode in enumerate(order):
        m = modes.get(mode, {})
        vals = [float(m.get(key, 0)) for key, _ in metrics]
        ax.bar(x + (i - 1.5) * width, vals, width, label=names[mode], color=PALETTE[i])
        for xi, v in zip(x + (i - 1.5) * width, vals):
            ax.text(xi, v + 0.012, f"{v:.2f}", ha="center", fontsize=6.5, rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels([label for _, label in metrics], fontsize=10)
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_ylabel("分数")
    ax.set_title("四种推荐策略的评测结果", fontsize=14)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    save(fig, "recommendation_metrics.png")


def main() -> int:
    summary = load_json("dataset_summary.json")
    base = load_json("baseline_metrics.json")
    bert = load_json("bert_metrics.json")
    rec = load_json("recommend_eval_summary.json")
    genre_distribution(summary)
    description_length(summary)
    classification_metrics(base, bert)
    confusion_matrix()
    per_class_f1()
    recommendation_metrics(rec)
    print("figures generated in", FIGURE_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
