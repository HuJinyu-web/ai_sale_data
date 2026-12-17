# -*- coding: utf-8 -*-
"""
RAG 问答（客服 / 运营 Copilot）

检索：knowledge_chunks（脱敏文本，向量 + 关键词混合）
回答：强制带引用 [S1]..[Sn]，无依据时明确说明
"""
from __future__ import annotations

import json
from typing import Any

from app.config import get_settings
from app.core import llm
from app.domain.ecom import config as domain_config
from app.services.knowledge import search

PROMPT_VERSION = "rag_answer_v1"


def _build_context(chunks: list[dict[str, Any]]) -> str:
    settings = get_settings()
    budget = settings.rag_context_max_chars
    lines: list[str] = []
    used = 0
    for idx, chunk in enumerate(chunks, start=1):
        snippet = (chunk.get("content") or "").strip()
        if not snippet:
            continue
        block = (
            f"[S{idx}] scenario={chunk.get('scenario')} lang={chunk.get('language')} "
            f"thread={chunk.get('thread_id')}\n{snippet[:1500]}"
        )
        if used + len(block) > budget:
            break
        lines.append(block)
        used += len(block)
    return "\n\n".join(lines)


def build_citations(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "ref": f"S{idx}",
            "segment_id": chunk.get("segment_id"),
            "thread_id": chunk.get("thread_id"),
            "scenario": chunk.get("scenario"),
            "snippet": (chunk.get("content") or "")[:300],
        }
        for idx, chunk in enumerate(chunks, start=1)
    ]


def answer(
    db,
    question: str,
    *,
    scenario: str | None = None,
    language: str | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    chunks = search(db, question, top_k=top_k, scenario=scenario, language=language)
    if not chunks:
        return {
            "answer": "知识库还没有可用证据：请先在审核中心通过一批样本，再重建知识库。",
            "citations": [],
            "chunks": [],
            "used_llm": False,
        }

    context = _build_context(chunks)
    settings = get_settings()
    system = domain_config.load_prompt("rag_answer")

    if not llm.has_llm():
        return {
            "answer": "（未配置 LLM Key）以下是检索到的相关证据，请人工阅读：\n\n" + context,
            "citations": build_citations(chunks),
            "chunks": chunks,
            "used_llm": False,
        }

    user = json.dumps({"question": question, "evidence": context}, ensure_ascii=False)
    try:
        text = llm.chat_text(None, system=system, user=user, max_tokens=settings.rag_llm_max_tokens)
    except llm.LLMError as exc:
        return {
            "answer": f"LLM 调用失败（{exc}）。以下是检索到的证据：\n\n{context}",
            "citations": build_citations(chunks),
            "chunks": chunks,
            "used_llm": False,
        }

    return {
        "answer": text.strip(),
        "citations": build_citations(chunks),
        "chunks": chunks,
        "used_llm": True,
        "prompt_version": PROMPT_VERSION,
    }
