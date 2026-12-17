# -*- coding: utf-8 -*-
"""
自定义数据 API：手工补充高质量对话样本（脱敏后入库）
"""
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.domain.ecom import config as domain_config
from app.models.chat import CustomConversation
from app.models.database import get_db
from app.models.user import User
from app.services.pipeline import mask as mask_svc
from app.services.training_data import system_prompt_for

router = APIRouter(prefix="/api/custom", tags=["custom"])


class Turn(BaseModel):
    role: str = Field(..., description="user | agent")
    content: str


class CustomPayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    scenario: str = "product_consult"
    quality: str = "high"
    system_prompt: Optional[str] = None
    tags: Optional[List[str]] = None
    conversation_json: List[Turn]


@router.get("/list")
def list_custom(
    scenario: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
):
    query = db.query(CustomConversation)
    if scenario:
        query = query.filter(CustomConversation.scenario == scenario)
    total = query.count()
    rows = (
        query.order_by(CustomConversation.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": row.id,
                "title": row.title,
                "description": row.description,
                "scenario": row.scenario,
                "scenario_label": domain_config.label_of(row.scenario),
                "quality": row.quality,
                "tags": row.tags or [],
                "is_active": row.is_active,
                "conversation_json": row.conversation_json,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
    }


def _sanitize_turns(turns: List[Turn]) -> list[dict[str, Any]]:
    sanitized = []
    for turn in turns:
        masked = mask_svc.mask_text(turn.content)
        sanitized.append({"role": turn.role, "content": masked.masked_text})
    return sanitized


@router.post("")
def create_custom(
    payload: CustomPayload,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.scenario not in domain_config.scenario_codes():
        raise HTTPException(status_code=400, detail=f"未知场景: {payload.scenario}")
    if not payload.conversation_json:
        raise HTTPException(status_code=400, detail="对话内容不能为空")

    row = CustomConversation(
        title=payload.title,
        description=payload.description,
        scenario=payload.scenario,
        quality=payload.quality,
        system_prompt=payload.system_prompt or system_prompt_for(payload.scenario),
        tags=payload.tags or [],
        conversation_json=_sanitize_turns(payload.conversation_json),
        created_by=current_user.username,
        source="manual",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id}


@router.put("/{custom_id}")
def update_custom(
    custom_id: int,
    payload: CustomPayload,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(CustomConversation).filter(CustomConversation.id == custom_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="样本不存在")
    row.title = payload.title
    row.description = payload.description
    row.scenario = payload.scenario
    row.quality = payload.quality
    row.system_prompt = payload.system_prompt or system_prompt_for(payload.scenario)
    row.tags = payload.tags or []
    row.conversation_json = _sanitize_turns(payload.conversation_json)
    db.commit()
    return {"id": row.id}


@router.post("/{custom_id}/toggle")
def toggle_custom(
    custom_id: int,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(CustomConversation).filter(CustomConversation.id == custom_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="样本不存在")
    row.is_active = not row.is_active
    db.commit()
    return {"id": row.id, "is_active": row.is_active}


@router.delete("/{custom_id}")
def delete_custom(
    custom_id: int,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = db.query(CustomConversation).filter(CustomConversation.id == custom_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="样本不存在")
    db.delete(row)
    db.commit()
    return {"deleted": custom_id}


@router.get("/stats")
def custom_stats(db: DBSession = Depends(get_db)):
    by_scenario = dict(
        db.query(CustomConversation.scenario, func.count(CustomConversation.id))
        .group_by(CustomConversation.scenario)
        .all()
    )
    return {
        "total": db.query(func.count(CustomConversation.id)).scalar() or 0,
        "active": db.query(func.count(CustomConversation.id))
        .filter(CustomConversation.is_active.is_(True))
        .scalar()
        or 0,
        "by_scenario": by_scenario,
    }
