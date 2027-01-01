# -*- coding: utf-8 -*-
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novel.classifier import BaselineClassifier, BertClassifier  # noqa: E402
from novel.config import DATA_DIR, INDEX_DIR  # noqa: E402
from novel.recommender import RecommendationIndex, detect_genre, extract_terms  # noqa: E402


class TestNovelAssistant(unittest.TestCase):
    def test_genre_detection(self):
        self.assertEqual(detect_genre("我想看轻松搞笑的玄幻文，最好有御兽和系统")[0], "玄幻")
        self.assertEqual(detect_genre("推荐几本历史架空权谋争霸的小说")[0], "历史")
        self.assertEqual(detect_genre("来点轻松日常的轻小说")[0], "轻小说")
        genre, unsupported = detect_genre("我想看言情小说")
        self.assertIsNone(genre)
        self.assertEqual(unsupported, "言情")

    def test_term_extraction(self):
        terms = extract_terms("我想看轻松搞笑的玄幻文，最好有御兽和系统")
        for word in ["轻松", "搞笑", "御兽", "系统"]:
            self.assertIn(word, terms)
        self.assertNotIn("玄幻", terms)
        self.assertNotIn("玄幻文", terms)
        terms2 = extract_terms("推荐几本历史架空权谋争霸的小说")
        for word in ["架空", "权谋", "争霸"]:
            self.assertIn(word, terms2)
        self.assertNotIn("历史", terms2)

    def test_recommendation_returns_requested_genre(self):
        path = INDEX_DIR / "recommend_index.pkl"
        if not path.exists():
            self.skipTest("recommendation index not built")
        index = RecommendationIndex.load(path)
        result = index.search("我想看轻松搞笑的玄幻文，最好有御兽和系统", top_k=5)
        self.assertEqual(result["genre"], "玄幻")
        self.assertTrue(result["results"])
        self.assertTrue(all(r["genre"] == "玄幻" for r in result["results"]))
        self.assertTrue(
            any(
                "御兽" in r["title"] or "御兽" in " ".join(r.get("tags", []))
                for r in result["results"]
            )
        )

    def test_answer_is_conversational_with_keywords_and_reasons(self):
        path = INDEX_DIR / "recommend_index.pkl"
        if not path.exists():
            self.skipTest("recommendation index not built")
        index = RecommendationIndex.load(path)
        result = index.search("我想看轻松搞笑的玄幻文，最好有御兽和系统", top_k=3)
        answer = result["answer"]
        self.assertIn("关键词", answer)
        self.assertIn("轻松", answer)
        self.assertIn("御兽", answer)
        self.assertIn("标签命中", answer)
        self.assertNotIn("\n", answer)
        for book in result["results"]:
            self.assertIn(book["title"], answer)

    def test_sidebar_toggle_markup(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="sidebarToggle"', html)
        self.assertIn('id="sidebar"', html)
        self.assertIn("card-toggle", html)
        self.assertIn("sidebar-rail", html)
        self.assertEqual(html.count("sidebar-card collapsed"), 4)
        self.assertEqual(html.count('aria-expanded="false"'), 4)
        self.assertIn("sidebar-collapsed", css)
        self.assertIn("rail-btn", css)
        self.assertIn("setSidebarCollapsed", js)

    def test_baseline_classifier(self):
        clf = BaselineClassifier()
        if not clf.available:
            self.skipTest("baseline model not loaded")
        df = pd.read_csv(DATA_DIR / "books.csv", encoding="utf-8-sig")
        row = df[df["split"] == "test"].iloc[0]
        out = clf.predict(str(row["text"]))
        self.assertTrue(out["available"])
        self.assertIn(out["pred"], df["genre"].unique().tolist())
        self.assertGreaterEqual(out["confidence"], 0.0)
        self.assertLessEqual(out["confidence"], 1.0)

    def test_bert_classifier(self):
        clf = BertClassifier()
        if not clf.available:
            self.skipTest("BERT model not trained/loaded")
        df = pd.read_csv(DATA_DIR / "books.csv", encoding="utf-8-sig")
        row = df[df["split"] == "test"].iloc[0]
        out = clf.predict(str(row["text"]))
        self.assertTrue(out["available"])
        self.assertIn(out["pred"], df["genre"].unique().tolist())


if __name__ == "__main__":
    unittest.main()
