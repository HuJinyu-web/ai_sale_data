# -*- coding: utf-8 -*-
"""
领域数据重置

清空会话 / 标注 / 知识库 / 考核等业务数据，保留账号与素材库。
用于从「微信销售课程」历史数据切换到「亚马逊家纺」数据集。
"""
from __future__ import annotations

from typing import Any

from app.models.chat import (
    AdDaily,
    Customer,
    CustomConversation,
    KnowledgeArticle,
    KnowledgeChunk,
    LabeledSegment,
    Order,
    PiiSpan,
    PiiToken,
    PipelineRun,
    Product,
    Quiz,
    QuizAttempt,
    RawMessage,
    ReviewEvent,
    Segment,
    Thread,
)

# 顺序无所谓（无外键约束），保留 users / materials
RESET_MODELS = [
    PiiSpan,
    PiiToken,
    ReviewEvent,
    PipelineRun,
    KnowledgeChunk,
    KnowledgeArticle,
    QuizAttempt,
    Quiz,
    CustomConversation,
    LabeledSegment,
    Segment,
    RawMessage,
    Thread,
    Customer,
    Order,
    Product,
    AdDaily,
]


def reset_domain_data(db) -> dict[str, int]:
    """清空业务数据，返回各表删除行数。"""
    deleted: dict[str, int] = {}
    for model in RESET_MODELS:
        table = model.__tablename__
        try:
            count = db.query(model).delete(synchronize_session=False)
            deleted[table] = int(count or 0)
        except Exception as exc:  # pragma: no cover - 表不存在时跳过
            db.rollback()
            deleted[table] = -1
            print(f"[WARN] reset {table} failed: {exc}")
    db.commit()
    return deleted


def reset_summary(deleted: dict[str, int]) -> dict[str, Any]:
    return {"deleted": deleted, "total": sum(v for v in deleted.values() if v > 0)}
