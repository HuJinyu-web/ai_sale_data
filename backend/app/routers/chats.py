# -*- coding: utf-8 -*-
"""
会话工作台 API（亚马逊买家消息线程 / 消息 / 订单关联）
"""
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session as DBSession

from app.models.chat import (
    Customer,
    LabelStatus,
    LabeledSegment,
    Order,
    RawMessage,
    Scenario,
    Segment,
    Thread,
)
from app.models.database import get_db
from app.services.pipeline import mask as mask_svc

router = APIRouter(prefix="/api/chats", tags=["chats"])


# ==================== 响应模型 ====================

class ThreadResponse(BaseModel):
    id: int
    thread_id: str
    channel: str
    marketplace: str
    language: str
    subject: Optional[str] = None
    buyer_hash: Optional[str] = None
    display_name: Optional[str] = None
    related_order_id: Optional[str] = None
    order_status: Optional[str] = None
    last_message: Optional[str] = None
    last_time: Optional[int] = None
    message_count: int = 0
    status: Optional[str] = None
    scenario: Optional[str] = None
    scenario_label: Optional[str] = None
    review_status: Optional[str] = None

    class Config:
        from_attributes = True


class MessageResponse(BaseModel):
    id: int
    external_id: Optional[str] = None
    thread_id: str
    sender_type: str
    sender_name: Optional[str] = None
    content: Optional[str] = None          # 脱敏后文本（默认返回）
    raw_content: Optional[str] = None      # 原文（仅 include_raw=true）
    content_type: str
    timestamp: int
    subject: Optional[str] = None
    pii_types: List[str] = []
    order_ids: List[str] = []


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    page: int
    page_size: int
    has_more: bool


# ==================== 线程列表 ====================

@router.get("/threads", response_model=PaginatedResponse)
def list_threads(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    search: Optional[str] = None,
    channel: Optional[str] = None,
    scenario: Optional[str] = None,
    review_status: Optional[str] = None,
    has_order: Optional[bool] = None,
    db: DBSession = Depends(get_db),
):
    """会话列表：支持渠道 / 场景 / 审核状态 / 订单关联筛选。"""
    query = db.query(Thread)

    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Thread.subject.ilike(like),
                Thread.display_name.ilike(like),
                Thread.thread_id.ilike(like),
                Thread.related_order_id.ilike(like),
            )
        )
    if channel:
        query = query.filter(Thread.channel == channel)
    if has_order is not None:
        query = query.filter(Thread.related_order_id.isnot(None) if has_order else Thread.related_order_id.is_(None))

    total = query.count()
    threads = (
        query.order_by(desc(Thread.last_time))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    thread_ids = [t.thread_id for t in threads]
    segment_map: dict[str, Segment] = {}
    if thread_ids:
        segments = (
            db.query(Segment)
            .filter(Segment.thread_id.in_(thread_ids))
            .order_by(Segment.start_time)
            .all()
        )
        for seg in segments:
            segment_map.setdefault(seg.thread_id, seg)
        for seg in segments:
            if seg.priority and seg.priority >= 100:
                segment_map[seg.thread_id] = seg

    from app.domain.ecom import config as domain_config

    items = []
    for thread in threads:
        seg = segment_map.get(thread.thread_id)
        scenario_code = None
        review_status = None
        if seg:
            scenario_code = seg.human_scenario or seg.auto_scenario
            review_status = seg.status
        if scenario and (scenario_code != scenario):
            continue
        if review_status and (seg is None or seg.status != review_status):
            continue
        data = ThreadResponse.model_validate(thread)
        data.scenario = scenario_code
        data.scenario_label = domain_config.label_of(scenario_code)
        data.review_status = review_status
        items.append(data)

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(page * page_size) < total,
    )


@router.get("/threads/{thread_id}", response_model=ThreadResponse)
def get_thread(thread_id: str, db: DBSession = Depends(get_db)):
    thread = db.query(Thread).filter(Thread.thread_id == thread_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="会话不存在")
    seg = (
        db.query(Segment)
        .filter(Segment.thread_id == thread_id)
        .order_by(Segment.start_time)
        .first()
    )
    from app.domain.ecom import config as domain_config

    data = ThreadResponse.model_validate(thread)
    if seg:
        data.scenario = seg.human_scenario or seg.auto_scenario
        data.scenario_label = domain_config.label_of(data.scenario)
        data.review_status = seg.status
    return data


# ==================== 消息 ====================

def _masked_view(message: RawMessage, include_raw: bool) -> MessageResponse:
    result = mask_svc.mask_text(message.content or "")
    order_ids = [h.token for h in result.hits if h.pii_type == "order_id" and h.token]
    return MessageResponse(
        id=message.id,
        external_id=message.external_id,
        thread_id=message.thread_id,
        sender_type=message.sender_type or "customer",
        sender_name=message.sender_name,
        content=result.masked_text,
        raw_content=(message.content if include_raw else None),
        content_type=message.content_type or "text",
        timestamp=int(message.timestamp or 0),
        subject=message.subject,
        pii_types=sorted({h.pii_type for h in result.hits}),
        order_ids=order_ids,
    )


@router.get("/messages/{thread_id}", response_model=PaginatedResponse)
def get_messages(
    thread_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    before_time: Optional[int] = None,
    include_raw: bool = Query(False, description="是否返回原文（审核人员用）"),
    db: DBSession = Depends(get_db),
):
    query = db.query(RawMessage).filter(RawMessage.thread_id == thread_id)
    if before_time:
        query = query.filter(RawMessage.timestamp < before_time)

    total = query.count()
    messages = (
        query.order_by(desc(RawMessage.timestamp), desc(RawMessage.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    messages.reverse()

    return PaginatedResponse(
        items=[_masked_view(m, include_raw) for m in messages],
        total=total,
        page=page,
        page_size=page_size,
        has_more=(page * page_size) < total,
    )


@router.get("/context/{message_id}")
def get_message_context(
    message_id: int,
    context_size: int = Query(25, ge=5, le=100),
    include_raw: bool = Query(False),
    db: DBSession = Depends(get_db),
):
    target = db.query(RawMessage).filter(RawMessage.id == message_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="消息不存在")

    before = (
        db.query(RawMessage)
        .filter(
            RawMessage.thread_id == target.thread_id,
            RawMessage.timestamp <= target.timestamp,
            RawMessage.id <= target.id,
        )
        .order_by(desc(RawMessage.timestamp), desc(RawMessage.id))
        .limit(context_size + 1)
        .all()
    )
    after = (
        db.query(RawMessage)
        .filter(
            RawMessage.thread_id == target.thread_id,
            or_(
                RawMessage.timestamp > target.timestamp,
                (RawMessage.timestamp == target.timestamp) & (RawMessage.id > target.id),
            ),
        )
        .order_by(RawMessage.timestamp, RawMessage.id)
        .limit(context_size)
        .all()
    )

    seen = set()
    merged = []
    for msg in list(reversed(before)) + after:
        if msg.id in seen:
            continue
        seen.add(msg.id)
        merged.append(msg)
    merged.sort(key=lambda m: (m.timestamp, m.id))

    return {
        "target_message_id": message_id,
        "thread_id": target.thread_id,
        "items": [_masked_view(m, include_raw) for m in merged],
        "total": len(merged),
    }


# ==================== 关联信息 ====================

@router.get("/orders/{order_id}")
def get_order(order_id: str, db: DBSession = Depends(get_db)):
    """订单卡：消息里出现 [ORDER:xxxx] 时按 token 反查不到明文，这里按关联会话查。"""
    order = db.query(Order).filter(Order.order_id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {
        "order_id": order.order_id,
        "status": order.status,
        "is_return": order.is_return,
        "sku": order.sku,
        "qty": order.qty,
        "amount_usd": order.amount_usd,
        "carrier": order.carrier,
        "ordered_at": order.ordered_at.isoformat() if order.ordered_at else None,
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "refund_amount": order.refund_amount,
        "refund_reason": order.refund_reason,
    }


@router.get("/overview")
def get_overview(db: DBSession = Depends(get_db)):
    """工作台顶部概览。"""
    from app.domain.ecom import config as domain_config

    channel_counts = dict(
        db.query(Thread.channel, func.count(Thread.id)).group_by(Thread.channel).all()
    )
    scenario_counts = dict(
        db.query(Segment.auto_scenario, func.count(Segment.id)).group_by(Segment.auto_scenario).all()
    )
    review_counts = dict(
        db.query(Segment.status, func.count(Segment.id)).group_by(Segment.status).all()
    )
    return {
        "threads": db.query(func.count(Thread.id)).scalar() or 0,
        "messages": db.query(func.count(RawMessage.id)).scalar() or 0,
        "customers": db.query(func.count(Customer.id)).scalar() or 0,
        "published": db.query(func.count(LabeledSegment.id))
        .filter(LabeledSegment.status == LabelStatus.APPROVED.value)
        .scalar()
        or 0,
        "by_channel": channel_counts,
        "by_scenario": {k or "unknown": v for k, v in scenario_counts.items()},
        "by_review_status": review_counts,
        "scenario_labels": domain_config.scenario_labels(),
    }
