# -*- coding: utf-8 -*-
"""
搜索 API（消息 + 会话，返回脱敏后片段）
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session as DBSession

from app.models.chat import Customer, RawMessage, Segment, Thread
from app.models.database import get_db
from app.services.pipeline import mask as mask_svc

router = APIRouter(prefix="/api/search", tags=["search"])


class SearchResultItem(BaseModel):
    id: int
    thread_id: str
    thread_subject: Optional[str] = None
    buyer_hash: Optional[str] = None
    sender_type: str
    sender_name: Optional[str] = None
    content: Optional[str]
    timestamp: int
    highlight: Optional[str]


class SearchResponse(BaseModel):
    items: List[SearchResultItem]
    total: int
    query: str
    page: int
    page_size: int
    has_more: bool


@router.get("/messages", response_model=SearchResponse)
def search_messages(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    thread_id: Optional[str] = None,
    sender_type: Optional[str] = None,
    db: DBSession = Depends(get_db),
):
    query = db.query(RawMessage).filter(
        RawMessage.content.ilike(f"%{q}%")
    )
    if thread_id:
        query = query.filter(RawMessage.thread_id == thread_id)
    if sender_type:
        query = query.filter(RawMessage.sender_type == sender_type)

    total = query.count()
    messages = (
        query.order_by(desc(RawMessage.timestamp))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    thread_ids = {m.thread_id for m in messages}
    subjects: dict[str, str] = {}
    if thread_ids:
        for t in db.query(Thread).filter(Thread.thread_id.in_(thread_ids)).all():
            subjects[t.thread_id] = t.subject

    items = []
    for msg in messages:
        text = msg.content or ""
        lower_text = text.lower()
        pos = lower_text.find(q.lower())
        highlight = None
        if pos >= 0:
            start = max(0, pos - 30)
            end = min(len(text), pos + len(q) + 30)
            highlight = text[start:end]
            if start > 0:
                highlight = "..." + highlight
            if end < len(text):
                highlight = highlight + "..."
        items.append(
            SearchResultItem(
                id=msg.id,
                thread_id=msg.thread_id,
                thread_subject=subjects.get(msg.thread_id),
                sender_type=msg.sender_type or "customer",
                sender_name=msg.sender_name,
                content=mask_svc.mask_text(text).masked_text[:200],
                timestamp=int(msg.timestamp or 0),
                highlight=mask_svc.mask_text(highlight or "").masked_text if highlight else None,
            )
        )

    return SearchResponse(
        items=items,
        total=total,
        query=q,
        page=page,
        page_size=page_size,
        has_more=(page * page_size) < total,
    )


@router.get("/threads", response_model=List[dict])
def search_threads(
    q: str = Query(..., min_length=1),
    limit: int = Query(10, ge=1, le=50),
    db: DBSession = Depends(get_db),
):
    query = db.query(Thread).filter(
        or_(
            Thread.subject.ilike(f"%{q}%"),
            Thread.display_name.ilike(f"%{q}%"),
            Thread.related_order_id.ilike(f"%{q}%"),
        )
    )
    threads = query.order_by(desc(Thread.last_time)).limit(limit).all()
    return [
        {
            "thread_id": t.thread_id,
            "display_name": t.display_name,
            "subject": t.subject,
            "related_order_id": t.related_order_id,
            "channel": t.channel,
            "message_count": t.message_count,
        }
        for t in threads
    ]


@router.get("/contact/{buyer_hash}")
def get_contact(buyer_hash: str, db: DBSession = Depends(get_db)):
    contact = db.query(Customer).filter(Customer.buyer_hash == buyer_hash).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Buyer not found")
    threads = (
        db.query(Thread).filter(Thread.buyer_hash == buyer_hash).limit(10).all()
    )
    return {
        "buyer_hash": contact.buyer_hash,
        "display_name": contact.display_name,
        "marketplace": contact.marketplace,
        "message_count": contact.message_count,
        "threads": [
            {"thread_id": t.thread_id, "subject": t.subject, "last_time": t.last_time}
            for t in threads
        ],
    }


@router.get("/segment/{segment_id}")
def get_segment(segment_id: int, db: DBSession = Depends(get_db)):
    """分段详情（含脱敏文本与机器标注结果），供审核中心加载。"""
    seg = db.query(Segment).filter(Segment.id == segment_id).first()
    if not seg:
        raise HTTPException(status_code=404, detail="Segment not found")
    return {
        "id": seg.id,
        "thread_id": seg.thread_id,
        "channel": seg.channel,
        "marketplace": seg.marketplace,
        "language": seg.language,
        "original_text": seg.original_text,
        "masked_text": seg.masked_text,
        "conversation_json": seg.conversation_json,
        "order_ids": seg.order_ids,
        "pii_spans": seg.pii_spans,
        "pii_count": seg.pii_count,
        "auto_scenario": seg.auto_scenario,
        "auto_sentiment": seg.auto_sentiment,
        "auto_urgency": seg.auto_urgency,
        "auto_quality_score": seg.auto_quality_score,
        "auto_flags": seg.auto_flags,
        "confidence": seg.confidence,
        "label_source": seg.label_source,
        "status": seg.status,
        "human_scenario": seg.human_scenario,
        "human_quality": seg.human_quality,
        "human_notes": seg.human_notes,
        "modified_masked_text": seg.modified_masked_text,
        "reviewed_by": seg.reviewed_by,
        "reviewed_at": seg.reviewed_at.isoformat() if seg.reviewed_at else None,
        "created_at": seg.created_at.isoformat() if seg.created_at else None,
    }
