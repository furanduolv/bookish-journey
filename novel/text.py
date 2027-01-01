#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Text helpers shared by training scripts and the web application."""

from __future__ import annotations

import re
import unicodedata


def clean_text(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_for_tfidf(value: object) -> str:
    """Keep Chinese characters, Latin letters and digits; drop punctuation."""
    text = clean_text(value)
    text = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", text)
    return text


def classification_text(title: object, description: object) -> str:
    title = clean_text(title)
    description = clean_text(description)
    if title and description:
        return f"{title}。{description}"
    return title or description


def rec_text(title: object, tags: object, description: object) -> str:
    title = clean_text(title)
    description = clean_text(description)
    if isinstance(tags, list):
        tag_text = " ".join(clean_text(t) for t in tags if clean_text(t))
    else:
        tag_text = clean_text(tags).replace("|", " ")
    return " ".join(x for x in [title, tag_text, description] if x)
