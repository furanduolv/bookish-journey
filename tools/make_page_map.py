#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read the rendered report PDF and write docs/page_map.json.

Run after build_report.py + DOCX->PDF conversion.  The mapping uses the
heading numbers and titles from build_report.TOC_ENTRIES.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_report  # noqa: E402
from pypdf import PdfReader  # noqa: E402

PDF = ROOT / "docs" / "基于文本分类与检索增强生成的小说推荐助手_实验报告.pdf"
OUT = ROOT / "docs" / "page_map.json"
TOTAL = ROOT / "docs" / "total_pages.txt"


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def main() -> int:
    if not PDF.exists():
        print("missing PDF:", PDF)
        return 1
    reader = PdfReader(str(PDF))
    pages = [norm(page.extract_text() or "") for page in reader.pages]
    body_start = None
    for i, text in enumerate(pages):
        if "小组成员：" in text or "任务分配如下" in text:
            body_start = i
            break
    if body_start is None:
        body_start = 3
    page_map = {}
    for level, num, title in build_report.TOC_ENTRIES:
        key = f"{num} {title}".strip()
        page_no = 0
        if title == "参考文献":
            for i in range(body_start, len(pages)):
                if "参考文献" in pages[i] and ("SALTON" in pages[i] or "[1]" in pages[i]):
                    page_no = i + 1
                    break
        elif title == "附录 部分代码":
            for i in range(body_start, len(pages)):
                if "附录" in pages[i] and "A.1" in pages[i]:
                    page_no = i + 1
                    break
        else:
            target = norm(f"{num}{title}") if num else norm(title)
            for i in range(body_start, len(pages)):
                if target and target in pages[i]:
                    page_no = i + 1
                    break
        page_map[key] = page_no
        if not page_no:
            print("not found:", key)
    OUT.write_text(json.dumps(page_map, ensure_ascii=False, indent=2), encoding="utf-8")
    TOTAL.write_text(str(len(pages)), encoding="utf-8")
    print("total pages:", len(pages))
    for key, page in page_map.items():
        print(f"{page:>3}  {key}")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
