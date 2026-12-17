# -*- coding: utf-8 -*-
"""
AI 运营考核 API（利润核算 / 亚马逊广告 / Listing / 库存 / 合规 / 实战诊断）
"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.domain.ecom import config as domain_config
from app.models.chat import Quiz, QuizAttempt
from app.models.database import get_db
from app.models.user import User
from app.services import quiz as quiz_svc

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


class GenerateRequest(BaseModel):
    domain: str = Field("mixed", description="profit|ads|listing_ops|inventory|compliance|case_diagnosis|mixed")
    count: int = Field(8, ge=3, le=20)
    use_llm: Optional[bool] = None


class SubmitRequest(BaseModel):
    answers: Dict[str, Any] = Field(default_factory=dict)
    use_llm: Optional[bool] = None


class ReviewRequest(BaseModel):
    human_score: float = Field(..., ge=0, le=100)
    human_feedback: Optional[str] = None


def _quiz_payload(quiz: Quiz) -> dict[str, Any]:
    return {
        "id": quiz.id,
        "title": quiz.title,
        "domain": quiz.domain,
        "domain_label": domain_config.ops_domain_label(quiz.domain),
        "question_count": quiz.question_count,
        "difficulty_mix": quiz.difficulty_mix,
        "generated_by": quiz.generated_by,
        "status": quiz.status,
        "created_at": quiz.created_at.isoformat() if quiz.created_at else None,
    }


@router.get("/domains")
def list_domains():
    domains = domain_config.ops_knowledge().get("domains") or []
    return [
        {"code": d["code"], "label": d.get("label_zh"), "description": d.get("description")}
        for d in domains
    ] + [{"code": "mixed", "label": "综合", "description": "跨域混合出题"}]


@router.post("/generate")
def generate(
    req: GenerateRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    valid = {d["code"] for d in domain_config.ops_knowledge().get("domains") or []} | {"mixed"}
    if req.domain not in valid:
        raise HTTPException(status_code=400, detail=f"未知考核域: {req.domain}")
    quiz = quiz_svc.create_quiz(db, domain=req.domain, count=req.count, use_llm=req.use_llm)
    return _quiz_payload(quiz)


@router.get("/list")
def list_quizzes(
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
):
    quizzes = db.query(Quiz).order_by(Quiz.created_at.desc()).limit(limit).all()
    return {"items": [_quiz_payload(q) for q in quizzes]}


@router.get("/attempts")
def list_attempts(
    quiz_id: Optional[int] = None,
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
):
    query = db.query(QuizAttempt)
    if quiz_id:
        query = query.filter(QuizAttempt.quiz_id == quiz_id)
    attempts = query.order_by(QuizAttempt.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": a.id,
                "quiz_id": a.quiz_id,
                "auto_score": a.auto_score,
                "ai_total_score": a.ai_total_score,
                "human_score": a.human_score,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in attempts
        ]
    }


@router.get("/stats")
def get_stats(db: DBSession = Depends(get_db)):
    quizzes = db.query(func.count(Quiz.id)).scalar() or 0
    attempts = db.query(func.count(QuizAttempt.id)).scalar() or 0
    avg_total = db.query(func.avg(QuizAttempt.ai_total_score)).scalar()
    avg_objective = db.query(func.avg(QuizAttempt.auto_score)).scalar()
    return {
        "quizzes": quizzes,
        "attempts": attempts,
        "avg_total_score": round(float(avg_total), 2) if avg_total else None,
        "avg_objective_score": round(float(avg_objective), 2) if avg_objective else None,
    }


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int, db: DBSession = Depends(get_db)):
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    return {
        "id": attempt.id,
        "quiz_id": attempt.quiz_id,
        "auto_score": attempt.auto_score,
        "ai_total_score": attempt.ai_total_score,
        "human_score": attempt.human_score,
        "human_feedback": attempt.human_feedback,
        "status": attempt.status,
        "answers": attempt.user_answers_json,
        "evaluation": attempt.ai_evaluation_json,
        "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
    }


@router.get("/{quiz_id}")
def get_quiz(quiz_id: int, db: DBSession = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")
    payload = _quiz_payload(quiz)
    payload["questions"] = quiz.questions_json or []
    return payload


@router.post("/{quiz_id}/submit")
def submit_quiz(
    quiz_id: int,
    req: SubmitRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")
    attempt = quiz_svc.grade_attempt(db, quiz, req.answers, use_llm=req.use_llm)
    return {
        "attempt_id": attempt.id,
        "auto_score": attempt.auto_score,
        "ai_total_score": attempt.ai_total_score,
        "evaluation": attempt.ai_evaluation_json,
    }


@router.post("/attempts/{attempt_id}/review")
def review_attempt(
    attempt_id: int,
    req: ReviewRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    attempt.human_score = req.human_score
    attempt.human_feedback = req.human_feedback
    attempt.status = "reviewed"
    db.commit()
    return {"attempt_id": attempt.id, "human_score": attempt.human_score, "status": attempt.status}
