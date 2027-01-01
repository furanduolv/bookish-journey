#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Optional OpenAI-compatible LLM client and recommendation prompt."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class LLMError(RuntimeError):
    pass


class LLMClient:
    """OpenAI-compatible Chat Completions client.

    Environment variables:
      LLM_BASE_URL  e.g. https://api.deepseek.com/v1
      LLM_API_KEY   API key
      LLM_MODEL     e.g. deepseek-chat / gpt-4o-mini / qwen-plus
      LLM_TIMEOUT   optional, default 30 seconds
    """

    def __init__(self) -> None:
        self.base_url = (os.getenv("LLM_BASE_URL") or "").rstrip("/")
        self.api_key = os.getenv("LLM_API_KEY") or ""
        self.model = os.getenv("LLM_MODEL") or "deepseek-chat"
        self.timeout = int(os.getenv("LLM_TIMEOUT") or "30")

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.api_key)

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def chat(self, messages: list[dict], temperature: float = 0.4, max_tokens: int = 400) -> str:
        if not self.available:
            raise LLMError("未配置 LLM_BASE_URL / LLM_API_KEY")
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        req = urllib.request.Request(
            self._endpoint(),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"LLM HTTP {exc.code}: {detail}")
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"LLM 请求失败: {exc}")
        try:
            obj = json.loads(body)
            return obj["choices"][0]["message"]["content"].strip()
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"LLM 响应解析失败: {exc}; body={body[:300]}")


def enhance_recommendation(
    query: str,
    result: dict[str, Any],
    llm: LLMClient | None,
    max_candidates: int = 5,
) -> tuple[str, bool, str]:
    """Return (answer, llm_used, error).  Falls back silently to the template."""
    if llm is None or not llm.available:
        return "", False, ""
    lines = []
    for i, r in enumerate(result.get("results", [])[:max_candidates], 1):
        tags = "、".join(r.get("tags", [])[:6])
        desc = (r.get("description") or "").replace("\n", " ")[:180]
        lines.append(
            f"{i}. 《{r.get('title')}》（{r.get('author')}，{r.get('genre')}，标签：{tags}）简介：{desc}"
        )
    messages = [
        {
            "role": "system",
            "content": (
                "你是小说推荐助手。只能根据给出的候选书单说明推荐理由，不要编造书名、作者或情节。"
                "请用一段自然的中文口语回答：先复述用户需求并列出提取的关键词，再逐本说明推荐理由"
                "（至少解释前 3 本），最后给出优先推荐。只输出一段连续的话，不要分点、编号、列表或 Markdown。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"用户需求：{query}\n"
                f"识别类型：{result.get('genre') or '未指定'}\n"
                f"关键词：{'、'.join(result.get('keywords', [])) or '无'}\n"
                "候选书单：\n" + "\n".join(lines) + "\n\n"
                "请先用一句话复述需求并列出提取的关键词，再按候选顺序逐本说明推荐理由，"
                "最后给出优先推荐；只输出一段连续的话。"
            ),
        },
    ]
    try:
        answer = llm.chat(messages, temperature=0.5, max_tokens=500)
        return " ".join(answer.split()), True, ""
    except Exception as exc:  # noqa: BLE001
        return "", False, str(exc)
