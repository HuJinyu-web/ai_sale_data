# -*- coding: utf-8 -*-
"""
审核中心 API

队列 → 审核动作（通过 / 拒绝 / 修改）→ 金标落库 → 审计事件。
人工定稿的标签不会被重跑覆盖（human_lock）。
"""
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.domain.ecom import config as domain_config
from app.models.chat import LabelStatus, LabeledSegment, ReviewEvent, Segment
from app.models.database import get_db
from app.models.user import User
from app.services.pipeline import orchestrator

router = APIRouter(prefix="/api/labeling", tags=["review"])

BATCH_LIMIT = 50


# ==================== 请求模型 ====================

class ReviewRequest(BaseModel):
    scenario: Optional[str] = Field(None, description="人工确认的场景")
    quality: Optional[str] = Field(None, description="high/medium/low")
    notes: Optional[str] = None
    modified_masked_text: Optional[str] = Field(None, description="人工修订后的脱敏文本")


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=2)


class BatchRequest(BaseModel):
    ids: List[int]
    action: str = Field(..., description="approve / reject")
    scenario: Optional[str] = None
    quality: Optional[str] = None
    reason: Optional[str] = None
    force: bool = Field(False, description="是否允许批量通过低置信度样本")


# ==================== 队列 ====================

def _segment_payload(seg: Segment) -> dict[str, Any]:
    return {
        "id": seg.id,
        "thread_id": seg.thread_id,
        "channel": seg.channel,
        "marketplace": seg.marketplace,
        "language": seg.language,
        "order_ids": seg.order_ids or [],
        "pii_count": seg.pii_count or 0,
        "masked_text": seg.masked_text,
        "turn_count": seg.turn_count,
        "auto_scenario": seg.auto_scenario,
        "auto_scenario_label": domain_config.label_of(seg.auto_scenario),
        "auto_secondary_scenarios": seg.auto_secondary_scenarios or [],
        "auto_sentiment": seg.auto_sentiment,
        "auto_urgency": seg.auto_urgency,
        "auto_resolution_status": seg.auto_resolution_status,
        "auto_quality_score": seg.auto_quality_score,
        "auto_flags": seg.auto_flags or [],
        "auto_summary": seg.auto_summary,
        "auto_suggested_answer": seg.auto_suggested_answer,
        "confidence": seg.confidence,
        "label_source": seg.label_source,
        "priority": seg.priority,
        "status": seg.status,
        "human_scenario": seg.human_scenario,
        "human_scenario_label": domain_config.label_of(seg.human_scenario) if seg.human_scenario else None,
        "human_quality": seg.human_quality,
        "human_notes": seg.human_notes,
        "reviewed_by": seg.reviewed_by,
        "reviewed_at": seg.reviewed_at.isoformat() if seg.reviewed_at else None,
        "start_time": seg.start_time,
        "end_time": seg.end_time,
    }


@router.get("/queue")
def get_queue(
    status: str = Query(LabelStatus.PENDING.value),
    scenario: Optional[str] = None,
    min_confidence: Optional[float] = Query(None, ge=0, le=1),
    max_confidence: Optional[float] = Query(None, ge=0, le=1),
    priority: Optional[int] = None,
    with_pii: Optional[bool] = None,
    label_source: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
):
    """审核队列（默认待审核，按优先级 + 置信度升序）。"""
    query = db.query(Segment)
    if status and status != "all":
        query = query.filter(Segment.status == status)
    if scenario:
        query = query.filter(func.coalesce(Segment.human_scenario, Segment.auto_scenario) == scenario)
    if min_confidence is not None:
        query = query.filter(Segment.confidence >= min_confidence)
    if max_confidence is not None:
        query = query.filter(Segment.confidence <= max_confidence)
    if priority is not None:
        query = query.filter(Segment.priority == priority)
    if with_pii:
        query = query.filter(Segment.pii_count > 0)
    if label_source:
        query = query.filter(Segment.label_source == label_source)

    total = query.count()
    items = (
        query.order_by(Segment.priority.desc(), Segment.confidence.asc(), Segment.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [_segment_payload(s) for s in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_more": page * page_size < total,
        "scenario_options": [
            {"code": code, "label": domain_config.label_of(code)}
            for code in domain_config.scenario_codes()
        ],
    }


@router.get("/segments/{segment_id}")
def get_segment_detail(segment_id: int, db: DBSession = Depends(get_db)):
    seg = db.query(Segment).filter(Segment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="样本不存在")
    payload = _segment_payload(seg)
    payload["original_text"] = seg.original_text
    payload["conversation_json"] = seg.conversation_json
    payload["pii_spans"] = seg.pii_spans or []
    payload["modified_masked_text"] = seg.modified_masked_text
    return payload


# ==================== 审核动作 ====================

@router.post("/segments/{segment_id}/approve")
def approve(
    segment_id: int,
    req: ReviewRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    seg = db.query(Segment).filter(Segment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="样本不存在")
    if req.scenario and req.scenario not in domain_config.scenario_codes():
        raise HTTPException(status_code=400, detail=f"未知场景: {req.scenario}")

    if req.scenario:
        seg.human_scenario = req.scenario
    if req.quality:
        seg.human_quality = req.quality
    if req.notes:
        seg.human_notes = req.notes
    if req.modified_masked_text:
        seg.modified_masked_text = req.modified_masked_text
    if req.scenario or req.quality or req.modified_masked_text:
        seg.label_source = "human"

    labeled = orchestrator.approve_segment(db, seg, reviewer_id=current_user.username)
    return {
        "segment_id": seg.id,
        "labeled_id": labeled.id,
        "status": seg.status,
        "scenario": labeled.scenario,
        "quality": labeled.quality,
    }


@router.post("/segments/{segment_id}/reject")
def reject(
    segment_id: int,
    req: RejectRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    seg = db.query(Segment).filter(Segment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="样本不存在")
    orchestrator.reject_segment(db, seg, reviewer_id=current_user.username, reason=req.reason)
    return {"segment_id": seg.id, "status": seg.status, "reason": req.reason}


@router.post("/batch")
def batch_review(
    req: BatchRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量审核（带护栏：单次上限 + 低置信度必须 force）。"""
    if req.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="action 只能是 approve / reject")
    if len(req.ids) > BATCH_LIMIT:
        raise HTTPException(status_code=400, detail=f"单次批量最多 {BATCH_LIMIT} 条")

    from app.config import get_settings

    threshold = get_settings().pipeline_confident_threshold
    done = 0
    blocked: list[int] = []
    for segment_id in req.ids:
        seg = db.query(Segment).filter(Segment.id == segment_id).first()
        if not seg:
            continue
        if req.action == "approve":
            if (seg.confidence or 0) < threshold and not req.force:
                blocked.append(segment_id)
                continue
            if req.scenario and req.scenario in domain_config.scenario_codes():
                seg.human_scenario = req.scenario
                seg.label_source = "human"
            if req.quality:
                seg.human_quality = req.quality
            orchestrator.approve_segment(db, seg, reviewer_id=current_user.username, reason="batch_approve")
        else:
            orchestrator.reject_segment(
                db, seg, reviewer_id=current_user.username, reason=req.reason or "batch_reject"
            )
        done += 1

    return {
        "processed": done,
        "blocked": blocked,
        "blocked_reason": "置信度低于阈值，需逐条确认或勾选 force",
        "action": req.action,
    }


# ==================== 统计与审计 ====================

@router.get("/stats")
def get_stats(db: DBSession = Depends(get_db)):
    from app.config import get_settings

    threshold = get_settings().pipeline_confident_threshold
    total = db.query(func.count(Segment.id)).scalar() or 0
    by_status = dict(db.query(Segment.status, func.count(Segment.id)).group_by(Segment.status).all())
    by_scenario = dict(
        db.query(
            func.coalesce(Segment.human_scenario, Segment.auto_scenario), func.count(Segment.id)
        )
        .group_by(func.coalesce(Segment.human_scenario, Segment.auto_scenario))
        .all()
    )
    by_source = dict(db.query(Segment.label_source, func.count(Segment.id)).group_by(Segment.label_source).all())
    high_conf = db.query(func.count(Segment.id)).filter(Segment.confidence >= threshold).scalar() or 0
    low_conf = db.query(func.count(Segment.id)).filter(Segment.confidence < threshold).scalar() or 0
    pii_total = db.query(func.sum(Segment.pii_count)).scalar() or 0

    # 人机一致率：人工改过的样本里与机器判断一致的比例
    reviewed = (
        db.query(Segment)
        .filter(Segment.human_scenario.isnot(None), Segment.auto_scenario.isnot(None))
        .all()
    )
    agree = sum(1 for s in reviewed if s.human_scenario == s.auto_scenario)
    agreement = round(agree / len(reviewed), 4) if reviewed else None

    published = (
        db.query(func.count(LabeledSegment.id))
        .filter(LabeledSegment.status == LabelStatus.APPROVED.value)
        .scalar()
        or 0
    )

    return {
        "total": total,
        "by_status": by_status,
        "by_scenario": {k or "unknown": v for k, v in by_scenario.items()},
        "scenario_labels": domain_config.scenario_labels(),
        "by_label_source": by_source,
        "confidence": {"threshold": threshold, "high": high_conf, "low": low_conf},
        "pii_spans_total": int(pii_total),
        "human_agreement": agreement,
        "human_reviewed": len(reviewed),
        "published": published,
    }


@router.get("/events")
def list_events(
    segment_id: Optional[int] = None,
    limit: int = Query(50, ge=1, le=200),
    db: DBSession = Depends(get_db),
):
    query = db.query(ReviewEvent)
    if segment_id:
        query = query.filter(ReviewEvent.segment_id == segment_id)
    events = query.order_by(ReviewEvent.created_at.desc()).limit(limit).all()
    return [
        {
            "id": e.id,
            "segment_id": e.segment_id,
            "action": e.action,
            "reviewer_id": e.reviewer_id,
            "reason": e.reason,
            "after": e.after_json,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events
    ]


@router.get("/published")
def list_published(
    scenario: Optional[str] = None,
    quality: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
):
    query = db.query(LabeledSegment).filter(LabeledSegment.status == LabelStatus.APPROVED.value)
    if scenario:
        query = query.filter(LabeledSegment.scenario == scenario)
    if quality:
        query = query.filter(LabeledSegment.quality == quality)
    total = query.count()
    items = (
        query.order_by(LabeledSegment.approved_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": i.id,
                "thread_id": i.thread_id,
                "scenario": i.scenario,
                "scenario_label": domain_config.label_of(i.scenario),
                "quality": i.quality,
                "language": i.language,
                "pii_flags": i.flags or [],
                "approved_by": i.approved_by,
                "approved_at": i.approved_at.isoformat() if i.approved_at else None,
                "preview": (i.masked_text or "")[:200],
            }
            for i in items
        ],
        "page": page,
        "page_size": page_size,
        "has_more": page * page_size < total,
    }
