#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fine-tune a lightweight Chinese RoBERTa for 13-class genre classification.

The checkpoint is saved to models/bert-genre (seed 42) for the web app.
Metrics are averaged over three seeds; the test split is never used for
checkpoint selection (the validation split is used for early stopping).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from torch.utils.data import Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    EarlyStoppingCallback,
    Trainer,
    TrainingArguments,
    default_data_collator,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novel.config import DATA_DIR, GENRES, MODEL_DIR, RANDOM_SEED  # noqa: E402


class GenreDataset(Dataset):
    def __init__(self, encodings: dict, labels: np.ndarray):
        self.input_ids = encodings["input_ids"]
        self.attention_mask = encodings["attention_mask"]
        self.labels = torch.tensor(labels, dtype=torch.long)

    def __len__(self) -> int:
        return int(self.labels.shape[0])

    def __getitem__(self, idx: int) -> dict:
        return {
            "input_ids": self.input_ids[idx],
            "attention_mask": self.attention_mask[idx],
            "labels": self.labels[idx],
        }


def encode(tokenizer, texts, labels, max_length: int = 256) -> GenreDataset:
    enc = tokenizer(
        list(texts),
        padding="max_length",
        truncation=True,
        max_length=max_length,
        return_tensors="pt",
        return_token_type_ids=False,
    )
    return GenreDataset(enc, labels)


def compute_metrics(eval_pred) -> dict:
    logits, labels = eval_pred
    preds = np.argmax(logits, axis=-1)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "macro_f1": float(f1_score(labels, preds, average="macro")),
    }


def train_one_seed(
    seed: int,
    model_name: str,
    max_length: int,
    epochs: int,
    learning_rate: float = 5e-5,
    batch_size: int = 16,
    use_fp16: bool = False,
) -> dict:
    df = pd.read_csv(DATA_DIR / "books.csv", encoding="utf-8-sig")
    df["book_id"] = df["book_id"].astype(str)
    train = df[df["split"] == "train"].copy()
    val = df[df["split"] == "val"].copy()
    test = df[df["split"] == "test"].copy()
    label2id = {g: i for i, g in enumerate(GENRES)}
    id2label = {i: g for i, g in enumerate(GENRES)}

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=len(GENRES),
        id2label=id2label,
        label2id=label2id,
    )
    train_ds = encode(tokenizer, train["text"], train["label_id"].to_numpy(), max_length)
    val_ds = encode(tokenizer, val["text"], val["label_id"].to_numpy(), max_length)
    test_ds = encode(tokenizer, test["text"], test["label_id"].to_numpy(), max_length)

    out_dir = MODEL_DIR / f"bert-genre-seed{seed}"
    args = TrainingArguments(
        output_dir=str(out_dir),
        eval_strategy="epoch",
        save_strategy="epoch",
        learning_rate=learning_rate,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=32,
        num_train_epochs=epochs,
        weight_decay=0.01,
        warmup_ratio=0.1,
        logging_steps=10,
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        save_total_limit=2,
        fp16=bool(use_fp16 and torch.cuda.is_available()),
        seed=seed,
        data_seed=seed,
        report_to="none",
        dataloader_pin_memory=False,
        remove_unused_columns=False,
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        compute_metrics=compute_metrics,
        data_collator=default_data_collator,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )
    t0 = time.perf_counter()
    trainer.train()
    train_sec = time.perf_counter() - t0
    pred_output = trainer.predict(test_ds)
    logits = pred_output.predictions
    labels = pred_output.label_ids
    preds = np.argmax(logits, axis=-1)
    probs = torch.softmax(torch.tensor(logits), dim=-1).numpy()
    test_acc = float(accuracy_score(labels, preds))
    test_macro = float(f1_score(labels, preds, average="macro"))
    test_weighted = float(f1_score(labels, preds, average="weighted"))
    print(
        f"[seed {seed}] test acc={test_acc:.4f} macro-F1={test_macro:.4f} weighted-F1={test_weighted:.4f} "
        f"train_sec={train_sec:.1f}",
        flush=True,
    )

    if seed == RANDOM_SEED:
        trainable = sum(p.numel() for p in trainer.model.parameters())
        trainer.save_model(str(MODEL_DIR / "bert-genre"))
        tokenizer.save_pretrained(str(MODEL_DIR / "bert-genre"))
        report = classification_report(
            labels, preds, labels=list(range(len(GENRES))), target_names=GENRES,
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
        per_class.to_csv(DATA_DIR / "bert_per_class_f1.csv", index=False, encoding="utf-8-sig")
        cm = confusion_matrix(labels, preds, labels=list(range(len(GENRES))))
        pd.DataFrame(cm, index=GENRES, columns=GENRES).to_csv(
            DATA_DIR / "bert_confusion_matrix.csv", encoding="utf-8-sig"
        )
        test_out = test[["book_id", "title", "genre"]].copy()
        test_out["pred"] = [GENRES[i] for i in preds]
        for i, g in enumerate(GENRES):
            test_out[f"p_{g}"] = np.round(probs[:, i], 6)
        test_out.to_csv(DATA_DIR / "bert_test_predictions.csv", index=False, encoding="utf-8-sig")
        # Measure single-item online inference latency.
        trainer.model.eval()
        sample = test["text"].iloc[:50].tolist()
        t_lat = time.perf_counter()
        with torch.no_grad():
            for text in sample:
                enc = tokenizer(
                    text, return_tensors="pt", truncation=True, max_length=max_length
                )
                enc = {k: v.to(trainer.model.device) for k, v in enc.items()}
                trainer.model(**enc)
        latency = (time.perf_counter() - t_lat) / len(sample) * 1000
        print(f"single-item latency ~ {latency:.2f} ms", flush=True)
        extra = {
            "trainable_parameters": int(trainable),
            "inference_ms_per_item": round(float(latency), 3),
            "best_checkpoint": trainer.state.best_model_checkpoint,
            "best_metric": float(trainer.state.best_metric) if trainer.state.best_metric else None,
        }
    else:
        extra = {}
    return {
        "seed": seed,
        "test_accuracy": round(test_acc, 4),
        "test_macro_f1": round(test_macro, 4),
        "test_weighted_f1": round(test_weighted, 4),
        "train_sec": round(float(train_sec), 1),
        **extra,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="uer/chinese_roberta_L-8_H-512")
    parser.add_argument("--max-length", type=int, default=256)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--seeds", default="42,43,44")
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--fp16", type=int, default=0, help="1=use fp16 when CUDA is available, 0=disable")
    args = parser.parse_args()
    seeds = [int(x) for x in args.seeds.split(",") if x.strip()]
    print("torch", torch.__version__, "cuda", torch.cuda.is_available(), flush=True)
    if torch.cuda.is_available():
        print("device", torch.cuda.get_device_name(0), flush=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for seed in seeds:
        results.append(
            train_one_seed(
                seed,
                args.model,
                args.max_length,
                args.epochs,
                learning_rate=args.learning_rate,
                batch_size=args.batch_size,
                use_fp16=bool(args.fp16),
            )
        )
        torch.cuda.empty_cache()
    df = pd.DataFrame(results)
    mean_acc = float(df["test_accuracy"].mean())
    std_acc = float(df["test_accuracy"].std(ddof=1)) if len(df) > 1 else 0.0
    mean_f1 = float(df["test_macro_f1"].mean())
    std_f1 = float(df["test_macro_f1"].std(ddof=1)) if len(df) > 1 else 0.0
    mean_wf1 = float(df["test_weighted_f1"].mean())
    std_wf1 = float(df["test_weighted_f1"].std(ddof=1)) if len(df) > 1 else 0.0
    metrics = {
        "model": args.model,
        "max_length": args.max_length,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.learning_rate,
        "use_fp16": bool(args.fp16),
        "seeds": seeds,
        "test_accuracy_mean": round(mean_acc, 4),
        "test_accuracy_std": round(std_acc, 4),
        "test_macro_f1_mean": round(mean_f1, 4),
        "test_macro_f1_std": round(std_f1, 4),
        "test_weighted_f1_mean": round(mean_wf1, 4),
        "test_weighted_f1_std": round(std_wf1, 4),
        "per_seed": results,
        "inference_ms_per_item": results[0].get("inference_ms_per_item") if results else None,
        "trainable_parameters": results[0].get("trainable_parameters") if results else None,
        "note": "Test split used only for final evaluation; validation used for early stopping.",
    }
    (DATA_DIR / "bert_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
