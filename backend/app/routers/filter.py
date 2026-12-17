# -*- coding: utf-8 -*-
"""
清洗 / 脱敏预演 API（给运营与审核同学一个「放进流水线会长什么样」的即时预览）
"""
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.domain.ecom import config as domain_config
from app.services.pipeline import classify as classify_svc
from app.services.pipeline import clean as clean_svc
from app.services.pipeline import mask as mask_svc

router = APIRouter(prefix="/api/filter", tags=["filter"])


class PreviewRequest(BaseModel):
    text: str
    content_type: str = "text"


class TurnIn(BaseModel):
    sender_type: str = "customer"
    content: str
    timestamp: Optional[int] = None


class SegmentPreviewRequest(BaseModel):
    messages: List[TurnIn] = Field(default_factory=list)


@router.get("/taxonomy")
def get_taxonomy():
    return {
        "scenarios": [
            {
                "code": code,
                "label": domain_config.label_of(code),
                "description": item.get("description"),
            }
            for code, item in domain_config.taxonomy().items()
        ],
        "flags": domain_config.flag_codes(),
    }


@router.get("/pii-patterns")
def get_pii_patterns():
    return [
        {"code": item["code"], "label": item.get("label_zh"), "strategy": item.get("strategy")}
        for item in domain_config.pii_patterns()
    ]


@router.post("/preview")
def preview(req: PreviewRequest):
    cleaned = clean_svc.clean_body(req.text, req.content_type)
    masked = mask_svc.mask_text(cleaned.text)
    return {
        "cleaned": cleaned.text,
        "dropped": cleaned.dropped,
        "drop_reason": cleaned.drop_reason,
        "is_system": cleaned.is_system,
        "masked": masked.masked_text,
        "pii_types": masked.pii_types,
        "hits": [hit.as_dict() for hit in masked.hits],
        "order_refs": clean_svc.extract_refs(cleaned.text).order_ids,
    }


@router.post("/segment-preview")
def segment_preview(req: SegmentPreviewRequest):
    turns: list[dict] = []
    dropped: list[dict] = []
    for idx, msg in enumerate(req.messages):
        cleaned = clean_svc.clean_body(msg.content, "text")
        if cleaned.dropped:
            dropped.append({"index": idx, "reason": cleaned.drop_reason})
            continue
        masked = mask_svc.mask_text(cleaned.text)
        role = "agent" if msg.sender_type in ("agent", "bot") else "user"
        turns.append({"role": role, "content": masked.masked_text, "msg_id": idx, "timestamp": msg.timestamp})

    merged = clean_svc.merge_same_role(turns)
    label = classify_svc.classify_turns(
        [{"role": t["role"], "content": t["content"]} for t in merged]
    )
    return {
        "turns": merged,
        "dropped": dropped,
        "scenario": label.scenario,
        "scenario_label": domain_config.label_of(label.scenario),
        "candidates": sorted(label.scores.items(), key=lambda kv: kv[1], reverse=True)[:3],
        "sentiment": label.sentiment,
        "urgency": label.urgency,
        "resolution_status": label.resolution_status,
        "quality_score": label.quality_score,
        "confidence": label.confidence,
        "flags": label.flags,
    }
