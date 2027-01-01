#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Train the TF-IDF + logistic-regression genre classifier.

The final deployed model is refit on train+val after choosing C on the
validation split.  The test split is used only for the final report metrics.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, GENRES, MODEL_DIR, RANDOM_SEED  # noqa: E402
from novel.text import normalize_for_tfidf  # noqa: E402


def make_vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        analyzer="char",
        ngram_range=(1, 3),
        max_features=30000,
        min_df=2,
        sublinear_tf=True,
        preprocessor=normalize_for_tfidf,
        lowercase=False,
    )


def main() -> int:
    df = pd.read_csv(DATA_DIR / "books.csv", encoding="utf-8-sig")
    df["book_id"] = df["book_id"].astype(str)
    train = df[df["split"] == "train"].copy()
    val = df[df["split"] == "val"].copy()
    test = df[df["split"] == "test"].copy()
    trainval = df[df["split"].isin(["train", "val"])].copy()
    print("train/val/test:", len(train), len(val), len(test), flush=True)

    vectorizer_tune = make_vectorizer()
    X_train = vectorizer_tune.fit_transform(train["text"])
    X_val = vectorizer_tune.transform(val["text"])
    y_train = train["label_id"].to_numpy()
    y_val = val["label_id"].to_numpy()

    best = None
    tuning = []
    for c_value in [0.25, 0.5, 1.0, 2.0, 4.0, 8.0]:
        clf = LogisticRegression(
            C=c_value,
            max_iter=3000,
            class_weight="balanced",
            random_state=RANDOM_SEED,
            n_jobs=1,
        )
        clf.fit(X_train, y_train)
        pred = clf.predict(X_val)
        macro = f1_score(y_val, pred, average="macro")
        acc = accuracy_score(y_val, pred)
        tuning.append({"C": c_value, "val_accuracy": round(float(acc), 4), "val_macro_f1": round(float(macro), 4)})
        print(f"C={c_value}: val acc={acc:.4f} macro-F1={macro:.4f}", flush=True)
        if best is None or macro > best[0]:
            best = (macro, c_value, clf)
    best_macro, best_c, _ = best

    # Evaluation model: trained on train only, so the test split is not used
    # for parameter fitting.  A separate deployment model is refit on train+val.
    vec_eval = make_vectorizer()
    X_train_eval = vec_eval.fit_transform(train["text"])
    X_test_eval = vec_eval.transform(test["text"])
    y_test = test["label_id"].to_numpy()
    clf_eval = LogisticRegression(
        C=best_c,
        max_iter=3000,
        class_weight="balanced",
        random_state=RANDOM_SEED,
        n_jobs=1,
    )
    clf_eval.fit(X_train_eval, y_train)
    pred = clf_eval.predict(X_test_eval)
    proba_raw = clf_eval.predict_proba(X_test_eval)
    proba = np.zeros((len(test), len(GENRES)), dtype=float)
    for j, cls in enumerate(clf_eval.classes_):
        proba[:, int(cls)] = proba_raw[:, j]
    test_acc = accuracy_score(y_test, pred)
    test_macro = f1_score(y_test, pred, average="macro")
    test_weighted = f1_score(y_test, pred, average="weighted")
    print(f"test acc={test_acc:.4f} macro-F1={test_macro:.4f} weighted-F1={test_weighted:.4f}", flush=True)

    # Deployment model: refit vectorizer/model on train+val with selected C.
    vectorizer = make_vectorizer()
    X_trainval = vectorizer.fit_transform(trainval["text"])
    y_trainval = trainval["label_id"].to_numpy()
    clf = LogisticRegression(
        C=best_c,
        max_iter=3000,
        class_weight="balanced",
        random_state=RANDOM_SEED,
        n_jobs=1,
    )
    clf.fit(X_trainval, y_trainval)

    # 5-fold grouped CV on train+val to estimate stability.
    cv_rows = []
    sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_SEED)
    for fold, (tr_idx, va_idx) in enumerate(
        sgkf.split(trainval, trainval["label_id"], trainval["group"])
    ):
        vec = make_vectorizer()
        Xtr = vec.fit_transform(trainval.iloc[tr_idx]["text"])
        Xva = vec.transform(trainval.iloc[va_idx]["text"])
        ytr = trainval.iloc[tr_idx]["label_id"].to_numpy()
        yva = trainval.iloc[va_idx]["label_id"].to_numpy()
        m = LogisticRegression(
            C=best_c,
            max_iter=3000,
            class_weight="balanced",
            random_state=RANDOM_SEED,
            n_jobs=1,
        )
        m.fit(Xtr, ytr)
        p = m.predict(Xva)
        cv_rows.append(
            {
                "fold": fold,
                "accuracy": round(float(accuracy_score(yva, p)), 4),
                "macro_f1": round(float(f1_score(yva, p, average="macro")), 4),
            }
        )
    cv_df = pd.DataFrame(cv_rows)
    print(cv_df.to_string(index=False), flush=True)

    report = classification_report(
        y_test, pred, labels=list(range(len(GENRES))), target_names=GENRES,
        output_dict=True, zero_division=0,
    )
    per_class = pd.DataFrame(
        [
            {
                "genre": g,
                "precision": round(float(report[g]["precision"]), 4),
                "recall": round(float(report[g]["recall"]), 4),
                "f1": round(float(report[g]["f1-score"]), 4),
                "support": int(report[g]["support"]),
            }
            for g in GENRES
        ]
    )
    cm = confusion_matrix(y_test, pred, labels=list(range(len(GENRES))))
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(vectorizer, MODEL_DIR / "tfidf_vectorizer.pkl")
    joblib.dump(clf, MODEL_DIR / "logreg.pkl")
    per_class.to_csv(DATA_DIR / "baseline_per_class_f1.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(cm, index=GENRES, columns=GENRES).to_csv(
        DATA_DIR / "baseline_confusion_matrix.csv", encoding="utf-8-sig"
    )
    test_out = test[["book_id", "title", "genre"]].copy()
    test_out["pred"] = [GENRES[i] for i in pred]
    for i, g in enumerate(GENRES):
        test_out[f"p_{g}"] = np.round(proba[:, i], 6)
    test_out.to_csv(DATA_DIR / "baseline_test_predictions.csv", index=False, encoding="utf-8-sig")
    metrics = {
        "model": "TF-IDF(char 1-3) + LogisticRegression",
        "best_C": best_c,
        "best_val_macro_f1": round(float(best_macro), 4),
        "test_accuracy": round(float(test_acc), 4),
        "test_macro_f1": round(float(test_macro), 4),
        "test_weighted_f1": round(float(test_weighted), 4),
        "train_size": int(len(train)),
        "trainval_size": int(len(trainval)),
        "test_size": int(len(test)),
        "test_model_trained_on": "train",
        "deployed_model_trained_on": "train+val",
        "cv_mean_accuracy": round(float(cv_df["accuracy"].mean()), 4),
        "cv_std_accuracy": round(float(cv_df["accuracy"].std(ddof=1)), 4),
        "cv_mean_macro_f1": round(float(cv_df["macro_f1"].mean()), 4),
        "cv_std_macro_f1": round(float(cv_df["macro_f1"].std(ddof=1)), 4),
        "tuning": tuning,
    }
    (DATA_DIR / "baseline_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Measure inference latency on the test split.
    t0 = time.perf_counter()
    for _ in range(20):
        batch = vectorizer.transform(test["text"].iloc[:50])
        clf.predict(batch)
    elapsed = (time.perf_counter() - t0) / (20 * 50) * 1000
    metrics["inference_ms_per_item"] = round(float(elapsed), 4)
    (DATA_DIR / "baseline_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
