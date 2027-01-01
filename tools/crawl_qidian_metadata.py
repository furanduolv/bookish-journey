#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Crawl public Qidian book metadata for a 13-class novel genre dataset.

What it collects:
  - book id / title / author
  - main category and subcategory
  - tags, synopsis, status, latest chapter, dates, cover URL
  - source category page rank

What it does not collect:
  - chapter / full-text content
  - login, paid chapters, CAPTCHA, or anti-bot bypass

The mobile pages are public. robots.txt allows general category/book pages and
disallows /so/, *.css, *.js, /webcommon/, /majax/. This crawler only requests
category and book pages, with a polite delay, and is intended for a course
research project. Do not redistribute full-text novel content.

Usage:
  python tools/crawl_qidian_metadata.py --max-per-genre 3 --subcats 1   # smoke test
  python tools/crawl_qidian_metadata.py --max-per-genre 60 --subcats 2  # full crawl
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 "
    "Mobile/15E148 Safari/604.1"
)

# The 13 male-oriented web-novel genres used by the MultiGenre-ChineseNovel
# taxonomy, mapped to current Qidian mobile category ids.
GENRES = [
    ("玄幻", 21),
    ("奇幻", 1),
    ("武侠", 2),
    ("仙侠", 22),
    ("都市", 4),
    ("现实", 15),
    ("军事", 6),
    ("历史", 5),
    ("游戏", 7),
    ("体育", 8),
    ("科幻", 9),
    ("悬疑灵异", 10),
    ("轻小说", 12),
]

CATEGORY_PAGE = "https://m.qidian.com/category/"
BOOK_PAGE = "https://m.qidian.com/book/{book_id}/"


def fetch(url: str, timeout: int = 25, retries: int = 3) -> str:
    last_err = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": UA,
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return raw.decode("utf-8", "replace")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(2.0 * attempt)
        except Exception as exc:  # pragma: no cover - defensive
            last_err = exc
            if attempt < retries:
                time.sleep(2.0 * attempt)
    raise RuntimeError(f"fetch failed: {url}: {last_err}")


def extract_category_info() -> dict[int, dict]:
    html = fetch(CATEGORY_PAGE)
    idx = html.find('"info":')
    if idx < 0:
        raise RuntimeError("category page missing info JSON")
    arr, _ = json.JSONDecoder().raw_decode(html[idx + 7 :])
    return {int(x["catId"]): x for x in arr}


def category_book_ids(html: str, limit: int = 30) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(r"/book/(\d+)/", html):
        bid = m.group(1)
        if bid not in seen:
            seen.add(bid)
            ids.append(bid)
        if len(ids) >= limit:
            break
    return ids


def parse_book_page(html: str, book_id: str, source_category: str, source_subcategory: str) -> dict:
    ld_objects = []
    for m in re.finditer(
        r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
        html,
        re.S,
    ):
        try:
            obj = json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            continue
        graph = obj.get("@graph", [obj]) if isinstance(obj, dict) else [obj]
        ld_objects.extend(graph)
    book = next(
        (x for x in ld_objects if isinstance(x, dict) and x.get("@type") == "Book"),
        None,
    )
    if not book:
        raise RuntimeError("no Book JSON-LD")
    title = (book.get("name") or "").strip()
    author = ""
    if isinstance(book.get("author"), dict):
        author = (book["author"].get("name") or "").strip()
    description = (book.get("description") or "").strip()
    subgenre = (book.get("genre") or "").strip()

    # Main category link on the mobile detail header, e.g.
    # <a href="//m.qidian.com/category/catid21/" title="玄幻小说" ...>玄幻</a>
    main_genre = ""
    m = re.search(
        r'<a[^>]+href="//m\.qidian\.com/category/catid\d+/"[^>]+title="([^"]+?)小说"[^>]+class="detail__header-detail__category"',
        html,
    )
    if m:
        main_genre = m.group(1).strip()
    if not main_genre:
        # fallback: meta description "作者创作的玄幻小说《..."
        m2 = re.search(r"创作的(.+?)小说《", html)
        if m2:
            main_genre = m2.group(1).strip()
    if not main_genre:
        main_genre = source_category

    tags: list[str] = []
    # Prefer tags inside the summary wrapper; fall back to all tag links.
    start = html.find("detail__summary__wrapper")
    block = html[start : start + 12000] if start >= 0 else html
    for tm in re.finditer(
        r'<a[^>]+href="//m\.qidian\.com/category/tags/[^"]+"[^>]*>([^<]+)</a>',
        block,
        re.S,
    ):
        tag = re.sub(r"\s+", " ", tm.group(1)).strip()
        if tag and tag != "相似标签小说" and tag not in tags:
            tags.append(tag)
    if not tags:
        for tm in re.finditer(
            r'<a[^>]+href="//m\.qidian\.com/category/tags/[^"]+"[^>]*>([^<]+)</a>',
            html,
            re.S,
        ):
            tag = re.sub(r"\s+", " ", tm.group(1)).strip()
            if tag and tag != "相似标签小说" and tag not in tags:
                tags.append(tag)

    status = ""
    latest = ""
    for prop in book.get("additionalProperty", []) or []:
        if isinstance(prop, dict):
            if prop.get("name") == "连载状态":
                status = str(prop.get("value", "")).strip()
            elif prop.get("name") == "最新章节":
                latest = str(prop.get("value", "")).strip()

    return {
        "book_id": str(book_id),
        "title": title,
        "author": author,
        "genre": main_genre,
        "subgenre": subgenre,
        "tags": tags,
        "description": description,
        "status": status,
        "latest_chapter": latest,
        "date_published": book.get("datePublished", ""),
        "date_modified": book.get("dateModified", ""),
        "cover_url": book.get("image", ""),
        "source_category": source_category,
        "source_subcategory": source_subcategory,
        "url": BOOK_PAGE.format(book_id=book_id),
    }


def load_existing(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("book_id"):
                out[str(obj["book_id"])] = obj
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--max-per-genre", type=int, default=60)
    parser.add_argument("--subcats", type=int, default=2, help="number of subcategory pages per genre")
    parser.add_argument("--delay", type=float, default=1.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--genres", type=str, default="", help="comma-separated genre names (debug)")
    args = parser.parse_args()
    random.seed(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    info = extract_category_info()
    selected = GENRES
    if args.genres:
        wanted = {x.strip() for x in args.genres.split(",") if x.strip()}
        selected = [(g, cid) for g, cid in GENRES if g in wanted]
    print("selected genres:", selected, flush=True)

    # 1) collect candidates from main + a few subcategory pages
    candidates: list[dict] = []
    for genre, catid in selected:
        if catid not in info:
            print(f"[warn] category id {catid} not found for {genre}", flush=True)
            continue
        cat = info[catid]
        subcats = cat.get("subCat", [])[: args.subcats]
        pages = [(f"https://m.qidian.com/category/catid{catid}/", genre, "主分类")]
        for sc in subcats:
            pages.append(
                (
                    f"https://m.qidian.com/category/catid{catid}/subcatid{sc['subCatId']}-male/",
                    genre,
                    sc["subCatName"],
                )
            )
        seen_for_genre: set[str] = set()
        for page_url, src_genre, src_sub in pages:
            try:
                html = fetch(page_url)
            except Exception as exc:
                print(f"[warn] category page failed: {page_url}: {exc}", flush=True)
                continue
            ids = category_book_ids(html, limit=30)
            for rank, bid in enumerate(ids, start=1):
                if bid in seen_for_genre:
                    continue
                seen_for_genre.add(bid)
                candidates.append(
                    {
                        "book_id": bid,
                        "source_category": src_genre,
                        "source_subcategory": src_sub,
                        "source_page": page_url,
                        "source_rank": rank,
                    }
                )
            time.sleep(args.delay + random.random() * 0.4)

    # Balance: keep first N unique book ids per source genre.
    by_genre: dict[str, list[dict]] = {}
    for c in candidates:
        by_genre.setdefault(c["source_category"], []).append(c)
    selected_candidates: list[dict] = []
    for genre, _ in selected:
        items = by_genre.get(genre, [])
        # de-duplicate across category pages, keep earliest page/rank
        seen: set[str] = set()
        uniq: list[dict] = []
        for item in items:
            if item["book_id"] in seen:
                continue
            seen.add(item["book_id"])
            uniq.append(item)
        selected_candidates.extend(uniq[: args.max_per_genre])
        print(f"  {genre}: candidates={len(uniq)} selected={min(len(uniq), args.max_per_genre)}", flush=True)

    # 2) crawl book pages, resuming from existing JSONL
    out_path = args.out_dir / "qidian_books.jsonl"
    existing = load_existing(out_path)
    print(f"existing books: {len(existing)}", flush=True)
    new_count = 0
    failed = 0
    with out_path.open("a", encoding="utf-8") as fout:
        for idx, item in enumerate(selected_candidates, start=1):
            bid = str(item["book_id"])
            if bid in existing:
                continue
            try:
                html = fetch(BOOK_PAGE.format(book_id=bid))
                rec = parse_book_page(
                    html,
                    bid,
                    item["source_category"],
                    item["source_subcategory"],
                )
                rec["source_page"] = item["source_page"]
                rec["source_rank"] = item["source_rank"]
                rec["crawled_at"] = dt.datetime.now().isoformat(timespec="seconds")
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fout.flush()
                existing[bid] = rec
                new_count += 1
                if new_count % 10 == 0:
                    print(f"  crawled {new_count} books (total {len(existing)})", flush=True)
            except Exception as exc:
                failed += 1
                print(f"[warn] book failed {bid}: {exc}", flush=True)
            time.sleep(args.delay + random.random() * 0.4)

    # 3) summary
    counts: dict[str, int] = {}
    for rec in existing.values():
        counts[rec.get("genre", "?")] = counts.get(rec.get("genre", "?"), 0) + 1
    summary = {
        "total": len(existing),
        "new_this_run": new_count,
        "failed_this_run": failed,
        "counts_by_genre": counts,
        "max_per_genre": args.max_per_genre,
        "subcats": args.subcats,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    (args.out_dir / "qidian_books_meta.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
