# -*- coding: utf-8 -*-
"""
知识提炼：从已发布金标中提炼可复用 SOP（knowledge_articles）

有 LLM 时按提示词提炼；无 LLM 时退化为「买家问题 → 客服回复 → 关键词要点」的结构化抽取。
"""
from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DBSession

from app.core import llm
from app.domain.ecom import config as domain_config
from app.models.chat import KnowledgeArticle, LabelStatus, LabeledSegment

PROMPT_NAME = "extract"
QUALITY_RANK = {"low": 1, "medium": 2, "high": 3}


class ExtractedArticle(BaseModel):
    customer_says: str = ""
    recommended_response: str = ""
    key_points: list[str] = Field(default_factory=list)
    confidence: float = 0.0


def _turns(segment: LabeledSegment) -> list[dict[str, Any]]:
    data = segment.conversation_json or []
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return []
    return data if isinstance(data, list) else []


def _offline_extract(segment: LabeledSegment) -> ExtractedArticle:
    turns = _turns(segment)
    buyer = [t for t in turns if t.get("role") == "user"]
    agent = [t for t in turns if t.get("role") == "agent"]
    customer_says = (buyer[0].get("content") if buyer else "") or ""
    recommended = "\n".join((t.get("content") or "") for t in agent)[:800]
    points = [
        f"场景：{domain_config.label_of(segment.scenario)}",
        "口径：按亚马逊退货/退款政策与店铺 SLA 处理",
        "红线：不承诺无授权的折扣、不虚构物流状态、不泄露买家信息",
    ]
    return ExtractedArticle(
        customer_says=customer_says[:400],
        recommended_response=recommended,
        key_points=points,
        confidence=0.5,
    )


def _llm_extract(segment: LabeledSegment) -> ExtractedArticle | None:
    system = domain_config.load_prompt(PROMPT_NAME)
    user = json.dumps(
        {
            "scenario": segment.scenario,
            "scenario_label": domain_config.label_of(segment.scenario),
            "marketplace": segment.marketplace,
            "masked_text": (segment.masked_text or "")[:4000],
        },
        ensure_ascii=False,
    )
    try:
        return llm.chat_json(
            None,
            system=system,
            user=user,
            schema=ExtractedArticle,
            cache_key=f"extract:{segment.id}",
            prompt_version=domain_config.prompt_version(PROMPT_NAME),
        )
    except llm.LLMError:
        return None


def build_articles(
    db: DBSession,
    *,
    min_quality: str = "medium",
    limit: int = 20,
    use_llm: bool | None = None,
) -> dict[str, Any]:
    min_rank = QUALITY_RANK.get(min_quality, 2)
    if use_llm is None:
        use_llm = llm.has_llm()

    existing_ids = {
        row[0]
        for row in db.query(KnowledgeArticle.source_segment_id)
        .filter(KnowledgeArticle.source_segment_id.isnot(None))
        .all()
    }

    segments = (
        db.query(LabeledSegment)
        .filter(LabeledSegment.status == LabelStatus.APPROVED.value)
        .order_by(LabeledSegment.id)
        .all()
    )
    created = 0
    skipped = 0
    for segment in segments:
        if created >= limit:
            break
        if segment.id in existing_ids:
            skipped += 1
            continue
        if QUALITY_RANK.get(segment.quality or "medium", 2) < min_rank:
            skipped += 1
            continue

        extracted = (_llm_extract(segment) if use_llm else None) or _offline_extract(segment)
        article = KnowledgeArticle(
            scene=domain_config.label_of(segment.scenario) or "其他",
            scenario=segment.scenario,
            language=segment.language or "en",
            marketplace=segment.marketplace or "US",
            customer_says=extracted.customer_says,
            recommended_response=extracted.recommended_response,
            key_points=extracted.key_points,
            source_segment_id=segment.id,
            source_thread_id=segment.thread_id,
            source_type="chat",
            confidence=extracted.confidence,
            is_verified=False,
        )
        db.add(article)
        created += 1

    db.commit()
    return {"created": created, "skipped": skipped, "used_llm": bool(use_llm)}


def list_articles(
    db: DBSession,
    *,
    scenario: str | None = None,
    verified: bool | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    query = db.query(KnowledgeArticle)
    if scenario:
        query = query.filter(KnowledgeArticle.scenario == scenario)
    if verified is not None:
        query = query.filter(KnowledgeArticle.is_verified == verified)
    rows = query.order_by(KnowledgeArticle.created_at.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "scene": row.scene,
            "scenario": row.scenario,
            "scenario_label": domain_config.label_of(row.scenario),
            "language": row.language,
            "marketplace": row.marketplace,
            "customer_says": row.customer_says,
            "recommended_response": row.recommended_response,
            "key_points": row.key_points or [],
            "confidence": row.confidence,
            "is_verified": row.is_verified,
            "source_segment_id": row.source_segment_id,
            "source_thread_id": row.source_thread_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
