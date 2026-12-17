# -*- coding: utf-8 -*-
"""
数据集导出 API

导出内容全部为脱敏文本，附带零 PII 复扫断言与 manifest。
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DBSession

from app.deps import get_current_user
from app.domain.ecom import config as domain_config
from app.models.chat import CustomConversation, PipelineRun
from app.models.database import get_db
from app.models.user import User
from app.services import training_data as training_svc

router = APIRouter(prefix="/api/export", tags=["export"])


class ExportRequest(BaseModel):
    format: str = Field("sharegpt", description="sharegpt|alpaca|openai|jsonl")
    scenarios: Optional[List[str]] = None
    qualities: Optional[List[str]] = None
    language: Optional[str] = None
    limit: Optional[int] = None


@router.get("/formats")
def list_formats():
    return {
        "formats": [
            {"code": "sharegpt", "label": "ShareGPT（LLaMA-Factory / FastChat）"},
            {"code": "alpaca", "label": "Alpaca（Stanford 指令微调）"},
            {"code": "openai", "label": "OpenAI Chat（Fine-tuning API）"},
            {"code": "jsonl", "label": "JSONL（自定义训练管线）"},
        ],
        "scenarios": domain_config.scenario_labels(),
        "qualities": [
            {"code": "high", "label": "高质量"},
            {"code": "medium", "label": "中质量"},
            {"code": "low", "label": "低质量"},
        ],
    }


@router.post("/preview")
def preview(req: ExportRequest, db: DBSession = Depends(get_db)):
    try:
        result = training_svc.build_dataset(
            db,
            format=req.format,
            scenarios=req.scenarios,
            qualities=req.qualities,
            language=req.language,
            limit=req.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "manifest": result["manifest"],
        "sample": result["records"][:3],
    }


@router.post("/dataset")
def dataset(
    req: ExportRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        result = training_svc.build_dataset(
            db,
            format=req.format,
            scenarios=req.scenarios,
            qualities=req.qualities,
            language=req.language,
            limit=req.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.add(
        PipelineRun(
            stage="export",
            status="success",
            params_json=req.model_dump(),
            stats_json=result["manifest"],
        )
    )
    db.commit()
    return {"manifest": result["manifest"], "records": result["records"]}


@router.post("/download")
def download(
    req: ExportRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        result = training_svc.build_dataset(
            db,
            format=req.format,
            scenarios=req.scenarios,
            qualities=req.qualities,
            language=req.language,
            limit=req.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    filename = f"homeloom_{req.format}_{result['manifest']['sha256'][:8]}.json"
    return Response(
        content=result["body"],
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Pii-Violations": str(result["manifest"]["pii_violations"]),
        },
    )


@router.get("/custom")
def export_custom(
    limit: int = Query(200, ge=1, le=2000),
    db: DBSession = Depends(get_db),
):
    """导出人工补充的高质量样本。"""
    rows = (
        db.query(CustomConversation)
        .filter(CustomConversation.is_active.is_(True))
        .order_by(CustomConversation.id)
        .limit(limit)
        .all()
    )
    records = []
    for row in rows:
        turns = row.conversation_json or []
        conversations = [{"from": "system", "value": row.system_prompt or training_svc.system_prompt_for(row.scenario)}]
        for turn in turns:
            if not isinstance(turn, dict):
                continue
            role = "gpt" if turn.get("role") in ("agent", "assistant") else "human"
            conversations.append({"from": role, "value": turn.get("content") or ""})
        records.append(
            {
                "id": f"custom-{row.id}",
                "conversations": conversations,
                "scenario": row.scenario,
                "quality": row.quality,
            }
        )
    return {"records": records, "total": len(records)}
