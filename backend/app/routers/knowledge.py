# -*- coding: utf-8 -*-
"""
知识库 API（构建 / 检索 / Copilot 问答）
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.models.chat import KnowledgeChunk
from app.models.database import get_db
from app.models.user import User
from app.services import knowledge as knowledge_svc
from app.services import rag as rag_svc

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


class BuildRequest(BaseModel):
    min_quality: str = Field("low", description="low/medium/high")
    limit: Optional[int] = None
    with_embedding: bool = True


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2)
    scenario: Optional[str] = None
    language: Optional[str] = None
    top_k: int = Field(6, ge=1, le=20)


@router.get("/stats")
def get_stats(db: DBSession = Depends(get_db)):
    return knowledge_svc.stats(db)


@router.post("/build")
def build(
    req: BuildRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return knowledge_svc.build_chunks(
        db, min_quality=req.min_quality, limit=req.limit, with_embedding=req.with_embedding
    )


@router.get("/search")
def search_chunks(
    q: str = Query(..., min_length=1),
    scenario: Optional[str] = None,
    language: Optional[str] = None,
    top_k: int = Query(6, ge=1, le=20),
    db: DBSession = Depends(get_db),
):
    items = knowledge_svc.search(db, q, top_k=top_k, scenario=scenario, language=language)
    return {"query": q, "items": items, "total": len(items)}


@router.post("/ask")
def ask(req: AskRequest, db: DBSession = Depends(get_db)):
    return rag_svc.answer(
        db, req.question, scenario=req.scenario, language=req.language, top_k=req.top_k
    )


@router.delete("/chunks")
def clear_chunks(db: DBSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    deleted = db.query(KnowledgeChunk).delete()
    db.commit()
    return {"deleted": deleted}
