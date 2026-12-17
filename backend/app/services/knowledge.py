# -*- coding: utf-8 -*-
"""
知识库构建与检索（仅使用脱敏文本）

- build_chunks: 已审核通过的 LabeledSegment → knowledge_chunks（含向量）
- search: 向量 + 关键词混合检索，按场景 / 语言 / 站点过滤
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session as DBSession

from app.config import get_settings
from app.models.chat import KnowledgeChunk, LabelStatus, LabeledSegment
from app.services.embedding import get_embedding_service

QUALITY_RANK = {"low": 1, "medium": 2, "high": 3}


def _keyword_tokens(text: str, limit: int = 12) -> list[str]:
    words = re.findall(r"[A-Za-z]{4,}", (text or "").lower())
    stop = {
        "this", "that", "with", "have", "your", "from", "will", "would", "there", "their",
        "about", "thanks", "thank", "please", "order", "hello", "could", "should", "still",
    }
    seen: list[str] = []
    for word in words:
        if word in stop or word in seen:
            continue
        seen.append(word)
        if len(seen) >= limit:
            break
    return seen


def build_chunks(
    db: DBSession,
    *,
    min_quality: str = "low",
    limit: int | None = None,
    with_embedding: bool = True,
) -> dict[str, Any]:
    """从已发布金标构建知识块（幂等：同 segment 覆盖更新）。"""
    min_rank = QUALITY_RANK.get(min_quality, 1)
    rows = (
        db.query(LabeledSegment)
        .filter(LabeledSegment.status == LabelStatus.APPROVED.value)
        .order_by(LabeledSegment.id)
        .all()
    )
    if limit:
        rows = rows[:limit]

    service = get_embedding_service() if with_embedding else None
    created = 0
    updated = 0
    skipped = 0
    errors: list[str] = []

    for segment in rows:
        if QUALITY_RANK.get(segment.quality or "medium", 2) < min_rank:
            skipped += 1
            continue
        if not (segment.masked_text or "").strip():
            skipped += 1
            continue

        chunk = (
            db.query(KnowledgeChunk)
            .filter(KnowledgeChunk.segment_id == segment.id)
            .first()
        )
        if chunk is None:
            chunk = KnowledgeChunk(segment_id=segment.id, content_block=segment.masked_text)
            db.add(chunk)
            created += 1
        else:
            updated += 1
        chunk.content_block = segment.masked_text
        chunk.topic_summary = segment.masked_text.split("\n")[0][:200]
        chunk.source_ids = segment.source_message_ids or []
        chunk.thread_id = segment.thread_id
        chunk.scenario = segment.scenario
        chunk.language = segment.language or "en"
        chunk.marketplace = segment.marketplace or "US"
        chunk.start_time = segment.start_time
        chunk.end_time = segment.end_time
        chunk.keywords = _keyword_tokens(segment.masked_text)
        chunk.chunk_type = "conversation"
        chunk.is_dirty = False

        if service is not None:
            try:
                chunk.embedding = service.embed_text(segment.masked_text[:4000])
            except Exception as exc:  # 向量服务不可用时保留关键词检索能力
                errors.append(str(exc)[:200])

    db.commit()
    return {
        "source_segments": len(rows),
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "embedding_errors": len(errors),
        "first_error": errors[0] if errors else None,
    }


def search(
    db: DBSession,
    query: str,
    *,
    top_k: int = 6,
    scenario: str | None = None,
    language: str | None = None,
    marketplace: str | None = None,
) -> list[dict[str, Any]]:
    """混合检索：有向量走向量，无向量退化为关键词。"""
    base = db.query(KnowledgeChunk).filter(KnowledgeChunk.content_block.isnot(None))
    if scenario:
        base = base.filter(KnowledgeChunk.scenario == scenario)
    if language:
        base = base.filter(KnowledgeChunk.language == language)
    if marketplace:
        base = base.filter(KnowledgeChunk.marketplace == marketplace)

    settings = get_settings()
    results: list[dict[str, Any]] = []

    embedded = base.filter(KnowledgeChunk.embedding.isnot(None)).limit(1).count()
    if query and embedded:
        try:
            vector = get_embedding_service().embed_text(query)
            rows = (
                base.filter(KnowledgeChunk.embedding.isnot(None))
                .order_by(KnowledgeChunk.embedding.cosine_distance(vector))
                .limit(top_k)
                .all()
            )
            for row in rows:
                results.append(_chunk_payload(row, source="vector"))
            if results:
                return results
        except Exception as exc:
            print(f"[WARN] vector search failed, fallback to keyword: {exc}")

    like = f"%{query}%"
    tokens = _keyword_tokens(query or "")[:6]
    conditions = [KnowledgeChunk.content_block.ilike(like)]
    for token in tokens:
        conditions.append(KnowledgeChunk.content_block.ilike(f"%{token}%"))
    rows = base.filter(or_(*conditions)).limit(top_k).all()
    for row in rows:
        results.append(_chunk_payload(row, source="keyword"))

    if not results:
        rows = base.order_by(KnowledgeChunk.id.desc()).limit(min(top_k, 3)).all()
        for row in rows:
            results.append(_chunk_payload(row, source="recent"))

    _ = settings
    return results


def _chunk_payload(row: KnowledgeChunk, *, source: str) -> dict[str, Any]:
    return {
        "id": row.id,
        "content": row.content_block,
        "scenario": row.scenario,
        "language": row.language,
        "marketplace": row.marketplace,
        "thread_id": row.thread_id,
        "segment_id": row.segment_id,
        "keywords": row.keywords or [],
        "retrieval": source,
    }


def stats(db: DBSession) -> dict[str, Any]:
    total = db.query(func.count(KnowledgeChunk.id)).scalar() or 0
    with_vector = (
        db.query(func.count(KnowledgeChunk.id)).filter(KnowledgeChunk.embedding.isnot(None)).scalar() or 0
    )
    by_scenario = dict(
        db.query(KnowledgeChunk.scenario, func.count(KnowledgeChunk.id))
        .group_by(KnowledgeChunk.scenario)
        .all()
    )
    return {
        "chunks": total,
        "with_embedding": with_vector,
        "by_scenario": {k or "unknown": v for k, v in by_scenario.items()},
    }
