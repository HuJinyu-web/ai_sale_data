# -*- coding: utf-8 -*-
"""
后台管理 API：数据同步 / 流水线控制 / 漏斗统计 / 评测
"""
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session as DBSession

from app.connectors.base import get_connector
from app.deps import get_current_user
from app.models.chat import AdDaily, Order, PipelineRun, Product, RawMessage, Segment, Thread
from app.models.database import get_db
from app.models.user import User
from app.services.amazon_import import import_from_connector
from app.services.pipeline import evaluate as eval_svc
from app.services.pipeline import orchestrator
from app.services.reset import reset_domain_data

router = APIRouter(prefix="/api/admin", tags=["admin"])


class SyncRequest(BaseModel):
    reset: bool = Field(False, description="同步前是否清空业务数据")
    source_dir: Optional[str] = Field(None, description="mock 数据目录，默认取配置")


class PipelineRequest(BaseModel):
    thread_id: Optional[str] = None
    limit: Optional[int] = Field(None, ge=1, le=2000)
    use_llm: Optional[bool] = None


class ResetRequest(BaseModel):
    confirm: str = Field(..., description="必须输入 RESET 才执行")


# ==================== 数据同步 ====================

@router.post("/sync")
def sync_from_amazon(
    req: SyncRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """从亚马逊接口（mock）拉取会话与经营数据。"""
    try:
        connector = get_connector("mock", source_dir=req.source_dir) if req.source_dir else get_connector()
        stats = import_from_connector(db, connector, reset=req.reset)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"同步失败: {exc}")
    return {"connector": getattr(connector, "name", "mock"), "stats": stats}


# ==================== 流水线 ====================

@router.post("/pipeline/clean")
def run_clean(
    req: PipelineRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """清洗 + 脱敏 + 切段。"""
    return orchestrator.run_clean_and_mask(db, thread_id=req.thread_id, limit=req.limit)


@router.post("/pipeline/classify")
def run_classify(
    req: PipelineRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """机器标注（规则 + 记忆 + LLM）。"""
    return orchestrator.run_classify(db, use_llm=req.use_llm, limit=req.limit)


@router.post("/pipeline/run")
def run_all(
    req: PipelineRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """完整流水线：清洗脱敏 → 机器标注。"""
    return orchestrator.run_full_pipeline(db, use_llm=req.use_llm)


@router.get("/runs")
def list_runs(limit: int = Query(20, ge=1, le=100), db: DBSession = Depends(get_db)):
    runs = db.query(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "stage": r.stage,
            "status": r.status,
            "params": r.params_json,
            "stats": r.stats_json,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "error": r.error,
        }
        for r in runs
    ]


# ==================== 统计 ====================

@router.get("/funnel")
def get_funnel(db: DBSession = Depends(get_db)):
    """流水线漏斗：原始消息 → 分段 → 机器标注 → 人工审核 → 金标。"""
    funnel = orchestrator.funnel_stats(db)
    funnel["threads"] = db.query(func.count(Thread.id)).scalar() or 0
    funnel["channels"] = dict(
        db.query(Thread.channel, func.count(Thread.id)).group_by(Thread.channel).all()
    )
    last_run = (
        db.query(PipelineRun).order_by(PipelineRun.started_at.desc()).first()
    )
    funnel["last_run"] = (
        {
            "stage": last_run.stage,
            "status": last_run.status,
            "stats": last_run.stats_json,
            "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
        }
        if last_run
        else None
    )
    return funnel


@router.get("/business")
def get_business_overview(db: DBSession = Depends(get_db)):
    """经营数据概览（mock）：商品 / 订单 / 广告。"""
    order_rows = db.query(Order).all()
    ad_rows = db.query(AdDaily).all()
    total_sales = sum(o.amount_usd or 0 for o in order_rows if not o.is_return)
    total_refund = sum(o.refund_amount or 0 for o in order_rows if o.is_return)
    spend = sum(a.spend or 0 for a in ad_rows)
    ad_sales = sum(a.ad_sales or 0 for a in ad_rows)
    return {
        "products": db.query(func.count(Product.id)).scalar() or 0,
        "orders": len(order_rows),
        "returns": sum(1 for o in order_rows if o.is_return),
        "gmv": round(total_sales, 2),
        "refunds": round(total_refund, 2),
        "net_revenue": round(total_sales - total_refund, 2),
        "ad_spend": round(spend, 2),
        "ad_sales": round(ad_sales, 2),
        "acos": round(spend / ad_sales, 4) if ad_sales else 0,
        "tacos": round(spend / (total_sales - total_refund), 4) if (total_sales - total_refund) else 0,
        "return_rate": round(sum(1 for o in order_rows if o.is_return) / len(order_rows), 4)
        if order_rows
        else 0,
    }


# ==================== 评测 ====================

@router.post("/evaluate")
def run_eval(db: DBSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    """对 mock ground truth 计算分类 / 脱敏指标。"""
    return eval_svc.run_evaluation(db)


@router.get("/evaluate/last")
def last_eval(db: DBSession = Depends(get_db)):
    run = (
        db.query(PipelineRun)
        .filter(PipelineRun.stage == "eval")
        .order_by(PipelineRun.started_at.desc())
        .first()
    )
    if not run:
        return {"report": None}
    return {
        "report": run.stats_json,
        "created_at": run.started_at.isoformat() if run.started_at else None,
    }


# ==================== 危险操作 ====================

@router.post("/reset")
def reset_all(
    req: ResetRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """清空业务数据（保留账号与素材库）。"""
    if req.confirm != "RESET":
        raise HTTPException(status_code=400, detail="请输入 RESET 确认")
    deleted = reset_domain_data(db)
    return {"deleted": deleted}
