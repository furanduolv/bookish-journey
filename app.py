#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""书海识类 Web 服务：小说类型分类 + 个性化推荐（标准库 http.server）。"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import threading
import time
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd

from novel.classifier import BaselineClassifier, BertClassifier
from novel.config import DATA_DIR, FIGURE_DIR, INDEX_DIR, ROOT
from novel.llm import LLMClient, enhance_recommendation
from novel.recommender import RecommendationIndex

WEB_DIR = ROOT / "web"
DB_PATH = DATA_DIR / "history.db"
LOCK = threading.Lock()

EXAMPLES = [
    "我想看轻松搞笑的玄幻文，最好有御兽和系统",
    "有没有节奏快、热血一点的都市异能小说",
    "推荐几本历史架空、权谋争霸的小说",
    "想看星际、末世、机甲类的科幻文",
    "来点轻松日常的轻小说，最好带点恋爱元素",
]


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                query TEXT NOT NULL,
                answer TEXT,
                genre TEXT,
                mode TEXT,
                top_k INTEGER,
                latency_ms REAL,
                llm_used INTEGER DEFAULT 0,
                result_json TEXT,
                created_at TEXT,
                rating INTEGER
            )
            """
        )
        conn.commit()


def save_history(
    kind: str,
    query: str,
    answer: str,
    genre: str = "",
    mode: str = "",
    top_k: int = 5,
    latency_ms: float = 0.0,
    llm_used: bool = False,
    result: dict | None = None,
) -> int:
    with LOCK:
        with sqlite3.connect(DB_PATH) as conn:
            cur = conn.execute(
                """
                INSERT INTO history
                (kind, query, answer, genre, mode, top_k, latency_ms, llm_used, result_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    kind,
                    query,
                    answer,
                    genre,
                    mode,
                    int(top_k),
                    float(latency_ms),
                    1 if llm_used else 0,
                    json.dumps(result, ensure_ascii=False) if result is not None else None,
                    now_str(),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)


def get_history(limit: int = 30) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, kind, query, answer, genre, mode, top_k, latency_ms,
                   llm_used, created_at, rating
            FROM history ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def set_feedback(row_id: int, rating: int) -> None:
    with LOCK:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("UPDATE history SET rating = ? WHERE id = ?", (int(rating), int(row_id)))
            conn.commit()


def load_json(path: Path, default=None):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def build_stats(index: RecommendationIndex, baseline: BaselineClassifier, bert: BertClassifier, llm: LLMClient) -> dict:
    summary = load_json(DATA_DIR / "dataset_summary.json", {}) or {}
    baseline_metrics = load_json(DATA_DIR / "baseline_metrics.json", {}) or {}
    bert_metrics = load_json(DATA_DIR / "bert_metrics.json", {}) or {}
    rec_summary = load_json(DATA_DIR / "recommend_eval_summary.json", {}) or {}
    labels = load_json(DATA_DIR / "label_map.json", {}) or {}
    genres = labels.get("labels", [])
    rec_modes = {m.get("mode"): m for m in rec_summary.get("modes", []) if isinstance(m, dict)}
    return {
        "num_books": int(summary.get("total") or len(index.books)),
        "num_genres": len({b.get("genre") for b in index.books}),
        "genres": genres,
        "avg_description_chars": summary.get("avg_description_chars"),
        "split_method": summary.get("split_method", ""),
        "split_sizes": summary.get("split_sizes", {}),
        "counts_by_genre": summary.get("counts_by_genre", {}),
        "baseline": baseline_metrics,
        "bert": bert_metrics,
        "recommend": {
            "modes": rec_summary.get("modes", []),
            "genre_aware": rec_modes.get("genre_aware", {}),
            "num_queries": rec_summary.get("num_queries", 0),
        },
        "llm_available": bool(llm.available),
        "llm_model": llm.model if llm.available else "",
        "model_status": {
            "tfidf": bool(baseline.available),
            "bert": bool(bert.available),
        },
        "classifier_models": {
            "tfidf": baseline.model_name,
            "bert": bert.model_name,
        },
        "index": index.stats(),
    }


def build_classify_samples() -> list[dict]:
    path = DATA_DIR / "books.jsonl"
    if not path.exists():
        return []
    try:
        df = pd.read_json(path, lines=True, dtype={"book_id": str})
    except Exception:
        return []
    test = df[df["split"] == "test"]
    if test.empty:
        test = df
    samples = []
    wanted = ["玄幻", "都市", "历史"]
    used = set()
    for genre in wanted:
        part = test[test["genre"] == genre].head(1)
        if part.empty:
            continue
        row = part.iloc[0]
        text = f"{row['title']}。{row['description']}"
        samples.append({"label": f"示例：{genre}", "true_genre": genre, "text": str(text)[:1200]})
        used.add(genre)
    if len(samples) < 3:
        for _, row in test.iterrows():
            if row["genre"] in used:
                continue
            samples.append(
                {
                    "label": f"示例：{row['genre']}",
                    "true_genre": str(row["genre"]),
                    "text": f"{row['title']}。{row['description']}"[:1200],
                }
            )
            used.add(row["genre"])
            if len(samples) >= 3:
                break
    return samples


class Handler(SimpleHTTPRequestHandler):
    server_version = "NovelGenreAssistant/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send_json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.is_file():
            self._send_json({"error": "not found"}, 404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path in ("/", "/index.html"):
            return self._send_file(WEB_DIR / "index.html", "text/html; charset=utf-8")
        if path == "/style.css":
            return self._send_file(WEB_DIR / "style.css", "text/css; charset=utf-8")
        if path == "/app.js":
            return self._send_file(WEB_DIR / "app.js", "application/javascript; charset=utf-8")
        if path.startswith("/charts/"):
            return self._send_file(FIGURE_DIR / os.path.basename(path), "image/png")
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self._send_json({"error": "not found"}, 404)

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            try:
                if path == "/api/stats":
                    return self._send_json(STATS)
                if path == "/api/examples":
                    return self._send_json({"examples": EXAMPLES})
                if path == "/api/classify_samples":
                    return self._send_json({"samples": CLASSIFY_SAMPLES})
                if path == "/api/history":
                    return self._send_json({"history": get_history()})
                if path == "/api/health":
                    return self._send_json({"ok": True, "time": now_str()})
                return self._send_json({"error": "not found"}, 404)
            except Exception as exc:  # noqa: BLE001
                return self._send_json({"error": str(exc)}, 500)
        self._serve_static()

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return self._send_json({"error": "invalid json"}, 400)
        try:
            if parsed.path == "/api/recommend":
                return self._handle_recommend(data)
            if parsed.path == "/api/classify":
                return self._handle_classify(data)
            if parsed.path == "/api/feedback":
                set_feedback(data.get("id"), data.get("rating"))
                return self._send_json({"ok": True})
            return self._send_json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._send_json({"error": str(exc)}, 500)

    def _handle_recommend(self, data: dict):
        query = (data.get("query") or "").strip()
        if not query:
            return self._send_json({"error": "query is required"}, 400)
        try:
            top_k = int(data.get("top_k") or 5)
        except Exception:
            top_k = 5
        top_k = max(1, min(top_k, 8))
        mode = data.get("mode") or "genre_aware"
        if mode not in {"genre_aware", "keyword_only"}:
            mode = "genre_aware"
        result = INDEX.search(query, top_k=top_k, mode=mode)
        result["top_k"] = top_k
        result["llm_used"] = False
        result["llm_error"] = ""
        if bool(data.get("use_llm", False)) and LLM.available:
            llm_answer, used, err = enhance_recommendation(query, result, LLM)
            if used:
                result["answer"] = llm_answer
                result["llm_used"] = True
            elif err:
                result["llm_error"] = err
        result["id"] = save_history(
            "recommend",
            query=query,
            answer=result.get("answer", ""),
            genre=result.get("genre", ""),
            mode=result.get("method", mode),
            top_k=top_k,
            latency_ms=result.get("latency_ms", 0.0),
            llm_used=result.get("llm_used", False),
            result=result,
        )
        return self._send_json(result)

    def _handle_classify(self, data: dict):
        text = (data.get("text") or "").strip()
        if not text:
            return self._send_json({"error": "text is required"}, 400)
        t0 = time.perf_counter()
        tfidf = BASELINE.predict(text)
        bert = BERT.predict(text)
        total_latency = (time.perf_counter() - t0) * 1000
        if not tfidf.get("available") and not bert.get("available"):
            return self._send_json({"error": "分类模型均未加载，请先运行训练脚本"}, 500)
        primary = bert if bert.get("available") else tfidf
        answer_parts = []
        if tfidf.get("available"):
            answer_parts.append(f"TF-IDF：{tfidf.get('pred')} ({tfidf.get('confidence')})")
        if bert.get("available"):
            answer_parts.append(f"BERT：{bert.get('pred')} ({bert.get('confidence')})")
        answer = "；".join(answer_parts)
        mode = "tfidf+bert" if tfidf.get("available") and bert.get("available") else (
            "tfidf" if tfidf.get("available") else "bert"
        )
        result = {
            "text": text,
            "models": {"tfidf": tfidf, "bert": bert},
            "latency_ms": round(float(total_latency), 2),
        }
        result["id"] = save_history(
            "classify",
            query=text,
            answer=answer,
            genre=primary.get("pred", ""),
            mode=mode,
            top_k=3,
            latency_ms=result["latency_ms"],
            llm_used=False,
            result=result,
        )
        return self._send_json(result)


def main() -> None:
    global INDEX, BASELINE, BERT, LLM, STATS, CLASSIFY_SAMPLES
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    init_db()
    INDEX = RecommendationIndex.load(INDEX_DIR / "recommend_index.pkl")
    BASELINE = BaselineClassifier()
    BERT = BertClassifier()
    LLM = LLMClient()
    STATS = build_stats(INDEX, BASELINE, BERT, LLM)
    CLASSIFY_SAMPLES = build_classify_samples()
    print(f"书海识类已启动： http://{args.host}:{args.port}")
    print(f"小说数：{STATS['num_books']}，类型数：{STATS['num_genres']}")
    print(
        "模型状态：TF-IDF="
        + ("可用" if BASELINE.available else "不可用")
        + "，BERT="
        + ("可用" if BERT.available else "不可用")
        + "，LLM="
        + ("已配置" if LLM.available else "未配置")
    )
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
