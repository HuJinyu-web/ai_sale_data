# -*- coding: utf-8 -*-
"""
知识提炼 API（SOP / 回复模板）
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.models.chat import KnowledgeArticle
from app.models.database import get_db
from app.models.user import User
from app.services import extractor as extractor_svc

router = APIRouter(prefix="/api/extractor", tags=["extractor"])


class BuildRequest(BaseModel):
    min_quality: str = Field("medium")
    limit: int = Field(20, ge=1, le=200)
    use_llm: Optional[bool] = None


class ArticleUpdate(BaseModel):
    recommended_response: Optional[str] = None
    customer_says: Optional[str] = None
    key_points: Optional[list[str]] = None
    is_verified: Optional[bool] = None


@router.post("/build")
def build(
    req: BuildRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return extractor_svc.build_articles(
        db, min_quality=req.min_quality, limit=req.limit, use_llm=req.use_llm
    )


@router.get("/articles")
def list_articles(
    scenario: Optional[str] = None,
    verified: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=200),
    db: DBSession = Depends(get_db),
):
    items = extractor_svc.list_articles(db, scenario=scenario, verified=verified, limit=limit)
    return {"items": items, "total": len(items)}


@router.post("/articles/{article_id}")
def update_article(
    article_id: int,
    req: ArticleUpdate,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    article = db.query(KnowledgeArticle).filter(KnowledgeArticle.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    if req.recommended_response is not None:
        article.recommended_response = req.recommended_response
    if req.customer_says is not None:
        article.customer_says = req.customer_says
    if req.key_points is not None:
        article.key_points = req.key_points
    if req.is_verified is not None:
        article.is_verified = req.is_verified
    db.commit()
    return {"id": article.id, "is_verified": article.is_verified}


@router.delete("/articles/{article_id}")
def delete_article(
    article_id: int,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    article = db.query(KnowledgeArticle).filter(KnowledgeArticle.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    db.delete(article)
    db.commit()
    return {"deleted": article_id}
