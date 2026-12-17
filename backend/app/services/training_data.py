# -*- coding: utf-8 -*-
"""
训练数据集构建（ShareGPT / Alpaca / OpenAI Chat / JSONL）

约束：
- 只使用 masked_text
- 导出前做零 PII 复扫（二次脱敏 + 违规统计）
- 附带 manifest（筛选条件、条数、场景分布、labeler 版本、sha256）
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from sqlalchemy.orm import Session as DBSession

from app.domain.ecom import config as domain_config
from app.models.chat import LabelStatus, LabeledSegment
from app.services.pipeline import mask as mask_svc

FORMATS = ["sharegpt", "alpaca", "openai", "jsonl"]

SYSTEM_PROMPTS: dict[str, str] = {
    "product_consult": (
        "You are a senior product specialist for HomeLoom Home Textiles on Amazon US. "
        "Answer material, sizing and care questions precisely, using listing facts only."
    ),
    "order_tracking": (
        "You are an Amazon seller support agent for HomeLoom. Help buyers with delivery, tracking "
        "and carrier issues; never invent tracking status."
    ),
    "return_refund": (
        "You are an Amazon seller support agent for HomeLoom. Handle returns and refunds strictly "
        "within Amazon policy and the 30-day window; never promise unauthorized refunds."
    ),
    "quality_issue": (
        "You are an Amazon seller support agent for HomeLoom. Handle defects with empathy, offer "
        "replacement or refund per policy, and log the batch for QC."
    ),
    "pricing_promo": (
        "You are an Amazon seller support agent for HomeLoom. Explain promotions and price protection "
        "accurately; never invent discounts or stack coupons."
    ),
    "order_change": (
        "You are an Amazon seller support agent for HomeLoom. Handle cancellations and address changes "
        "according to fulfillment status."
    ),
    "payment_tax": (
        "You are an Amazon seller support agent for HomeLoom. Explain charges, tax and invoices "
        "accurately without exposing payment data."
    ),
    "stock_availability": (
        "You are an Amazon seller support agent for HomeLoom. Give honest restock guidance without "
        "promising exact dates you cannot verify."
    ),
    "complaint_review": (
        "You are a senior CX escalation specialist for HomeLoom. De-escalate complaints, acknowledge "
        "impact, and offer a concrete resolution path."
    ),
    "compliance_cert": (
        "You are a compliance specialist for HomeLoom Home Textiles. Answer certification questions "
        "(OEKO-TEX, 16 CFR 1632/1633, Prop 65) with evidence-based statements only."
    ),
}

DEFAULT_SYSTEM_PROMPT = (
    "You are an Amazon seller support agent for HomeLoom Home Textiles. Reply helpfully, concisely "
    "and within Amazon policy."
)


def system_prompt_for(scenario: str | None) -> str:
    return SYSTEM_PROMPTS.get(scenario or "", DEFAULT_SYSTEM_PROMPT)


def _turns(segment: LabeledSegment) -> list[dict[str, Any]]:
    data = segment.conversation_json or []
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return []
    return [t for t in data if isinstance(t, dict)] if isinstance(data, list) else []


def _sanitize(text: str) -> tuple[str, int]:
    """导出前复扫：命中即再脱敏一层，并统计违规。"""
    result = mask_svc.mask_text(text or "")
    return result.masked_text, len(result.hits)


def to_sharegpt(segment: LabeledSegment) -> dict[str, Any]:
    turns = _turns(segment)
    conversations = [{"from": "system", "value": system_prompt_for(segment.scenario)}]
    for turn in turns:
        role = "gpt" if turn.get("role") == "agent" else "human"
        content, _ = _sanitize(turn.get("content") or "")
        conversations.append({"from": role, "value": content})
    return {
        "id": f"seg-{segment.id}",
        "conversations": conversations,
        "scenario": segment.scenario,
        "quality": segment.quality,
        "language": segment.language,
        "marketplace": segment.marketplace,
        "source_thread": segment.thread_id,
    }


def to_alpaca(segment: LabeledSegment) -> list[dict[str, Any]]:
    turns = _turns(segment)
    items: list[dict[str, Any]] = []
    for idx in range(len(turns) - 1):
        buyer, agent = turns[idx], turns[idx + 1]
        if buyer.get("role") != "user" or agent.get("role") != "agent":
            continue
        question, _ = _sanitize(buyer.get("content") or "")
        answer, _ = _sanitize(agent.get("content") or "")
        items.append(
            {
                "instruction": system_prompt_for(segment.scenario),
                "input": question,
                "output": answer,
                "scenario": segment.scenario,
                "quality": segment.quality,
            }
        )
    return items


def to_openai(segment: LabeledSegment) -> dict[str, Any]:
    turns = _turns(segment)
    messages = [{"role": "system", "content": system_prompt_for(segment.scenario)}]
    for turn in turns:
        content, _ = _sanitize(turn.get("content") or "")
        messages.append(
            {"role": "assistant" if turn.get("role") == "agent" else "user", "content": content}
        )
    return {
        "messages": messages,
        "scenario": segment.scenario,
        "quality": segment.quality,
        "metadata": {"segment_id": segment.id, "thread_id": segment.thread_id},
    }


def to_jsonl_record(segment: LabeledSegment) -> dict[str, Any]:
    return {
        "id": segment.id,
        "thread_id": segment.thread_id,
        "scenario": segment.scenario,
        "quality": segment.quality,
        "language": segment.language,
        "marketplace": segment.marketplace,
        "turns": [{"role": t.get("role"), "content": _sanitize(t.get("content") or "")[0]} for t in _turns(segment)],
    }


def query_segments(
    db: DBSession,
    *,
    scenarios: Iterable[str] | None = None,
    qualities: Iterable[str] | None = None,
    language: str | None = None,
    limit: int | None = None,
) -> list[LabeledSegment]:
    query = db.query(LabeledSegment).filter(LabeledSegment.status == LabelStatus.APPROVED.value)
    scenario_list = list(scenarios) if scenarios else []
    if scenario_list:
        query = query.filter(LabeledSegment.scenario.in_(scenario_list))
    quality_list = list(qualities) if qualities else []
    if quality_list:
        query = query.filter(LabeledSegment.quality.in_(quality_list))
    if language:
        query = query.filter(LabeledSegment.language == language)
    query = query.order_by(LabeledSegment.id)
    if limit:
        query = query.limit(limit)
    return query.all()


def build_dataset(
    db: DBSession,
    *,
    format: str = "sharegpt",
    scenarios: Iterable[str] | None = None,
    qualities: Iterable[str] | None = None,
    language: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    if format not in FORMATS:
        raise ValueError(f"不支持的导出格式: {format}")

    segments = query_segments(
        db, scenarios=scenarios, qualities=qualities, language=language, limit=limit
    )

    records: list[dict[str, Any]] = []
    pii_violations = 0
    if format == "sharegpt":
        for segment in segments:
            record = to_sharegpt(segment)
            pii_violations += sum(
                1 for turn in record["conversations"] if mask_svc.detect(turn["value"])
            )
            records.append(record)
    elif format == "alpaca":
        for segment in segments:
            for item in to_alpaca(segment):
                pii_violations += int(bool(mask_svc.detect(item["input"] + item["output"])))
                records.append(item)
    elif format == "openai":
        for segment in segments:
            record = to_openai(segment)
            pii_violations += sum(
                1 for msg in record["messages"] if mask_svc.detect(msg["content"])
            )
            records.append(record)
    else:  # jsonl
        for segment in segments:
            record = to_jsonl_record(segment)
            pii_violations += sum(
                1 for turn in record["turns"] if mask_svc.detect(turn["content"])
            )
            records.append(record)

    scenario_dist: dict[str, int] = {}
    quality_dist: dict[str, int] = {}
    for segment in segments:
        scenario_dist[segment.scenario or "unknown"] = scenario_dist.get(segment.scenario or "unknown", 0) + 1
        quality_dist[segment.quality or "unknown"] = quality_dist.get(segment.quality or "unknown", 0) + 1

    body = json.dumps(records, ensure_ascii=False, indent=2)
    manifest = {
        "format": format,
        "records": len(records),
        "segments": len(segments),
        "scenario_distribution": scenario_dist,
        "quality_distribution": quality_dist,
        "language": language,
        "filters": {"scenarios": list(scenarios or []), "qualities": list(qualities or [])},
        "pii_violations": pii_violations,
        "zero_pii_assertion": pii_violations == 0,
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "scenario_labels": domain_config.scenario_labels(),
    }
    return {"manifest": manifest, "records": records, "body": body}
