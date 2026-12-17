# -*- coding: utf-8 -*-
"""
流水线编排：清洗 + 脱敏 + 切段 → 机器标注 → 审核发布

每个阶段都写 `pipeline_runs`，可按 thread 断点重跑。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import func

from app.config import get_settings
from app.models.chat import (
    Channel,
    LabelStatus,
    LabeledSegment,
    PipelineRun,
    RawMessage,
    ReviewEvent,
    Segment,
    Thread,
)
from app.services.pipeline import classify as classify_svc
from app.services.pipeline import clean as clean_svc
from app.services.pipeline import mask as mask_svc


def _role_of(sender_type: str) -> str:
    return "agent" if sender_type in ("agent", "bot") else "user"


def _start_run(db, stage: str, params: dict[str, Any] | None = None) -> PipelineRun:
    run = PipelineRun(stage=stage, status="running", params_json=params or {})
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def _finish_run(db, run: PipelineRun, stats: dict[str, Any], error: str | None = None) -> None:
    run.status = "failed" if error else "success"
    run.stats_json = stats
    run.error = error
    run.finished_at = datetime.utcnow()
    db.commit()


def build_segments_for_thread(db, thread_id: str) -> int:
    """对单个线程执行清洗 + 脱敏 + 切段，返回新建的 Segment 数。"""
    messages = (
        db.query(RawMessage)
        .filter(RawMessage.thread_id == thread_id)
        .order_by(RawMessage.timestamp, RawMessage.id)
        .all()
    )
    if not messages:
        return 0

    cleaned: list[clean_svc.MessageView] = []
    cleaned_by_id: dict[int, clean_svc.CleanResult] = {}
    for msg in messages:
        result = clean_svc.clean_body(msg.content or "", msg.content_type or "text")
        cleaned_by_id[msg.id] = result
        if result.dropped:
            msg.status = "rejected"
            msg.auto_category = msg.auto_category or ("system" if result.is_system else "spam")
            msg.auto_flags = {"reason": result.drop_reason or "noise"}
            continue
        msg.status = "cleaned"
        msg.clean_content = result.text
        cleaned.append(
            clean_svc.MessageView(
                id=msg.id,
                sender_type=msg.sender_type or "customer",
                content=result.text,
                timestamp=int(msg.timestamp or 0),
                content_type=msg.content_type or "text",
            )
        )

    if not cleaned:
        db.commit()
        return 0

    blocks = clean_svc.build_segments(cleaned)
    settings = get_settings()
    thread = db.query(Thread).filter(Thread.thread_id == thread_id).first()
    created = 0

    for block in blocks:
        turns: list[dict[str, Any]] = []
        original_parts: list[str] = []
        masked_parts: list[str] = []
        spans: list[dict[str, Any]] = []
        order_tokens: list[str] = []
        pii_types: set[str] = set()

        for view in block:
            result = cleaned_by_id.get(view.id)
            body = result.text if result else view.content

            # 脱敏前先抽订单/物流号（用于关联分析）
            refs = clean_svc.extract_refs(body)

            masked = mask_svc.mask_text(body)
            for hit in masked.hits:
                spans.append({**hit.as_dict(), "message_id": view.id})
                pii_types.add(hit.pii_type)
                if hit.pii_type == "order_id" and hit.token:
                    order_tokens.append(hit.token)

            text = masked.masked_text.strip()
            if not text:
                continue
            role = _role_of(view.sender_type)
            turns.append({"role": role, "content": text, "msg_id": view.id, "timestamp": view.timestamp})
            masked_parts.append(f"{'BUYER' if role == 'user' else 'AGENT'}: {text}")
            original_parts.append(f"{'BUYER' if role == 'user' else 'AGENT'}: {body}")
            _ = refs  # refs 仅用于显式标注抽取时机

        merged = clean_svc.merge_same_role(turns)
        if not merged:
            continue
        masked_text = "\n".join(f"{'BUYER' if t['role'] == 'user' else 'AGENT'}: {t['content']}" for t in merged)
        if len(masked_text) < settings.pipeline_min_content_length:
            continue

        start_time = min(t["timestamp"] for t in merged if t.get("timestamp"))
        end_time = max(t["timestamp"] for t in merged if t.get("timestamp"))
        if start_time is None or end_time is None:
            continue

        existing = (
            db.query(Segment)
            .filter(
                Segment.thread_id == thread_id,
                Segment.start_time == start_time,
                Segment.end_time == end_time,
            )
            .first()
        )
        if existing:
            continue

        segment = Segment(
            original_text="\n".join(original_parts),
            masked_text=masked_text,
            conversation_json=merged,
            thread_id=thread_id,
            channel=(thread.channel if thread else Channel.AMAZON_MESSAGE),
            marketplace=(thread.marketplace if thread else "US"),
            language=(thread.language if thread else "en"),
            order_ids=sorted(set(order_tokens)),
            source_message_ids=[t["msg_id"] for t in turns if t.get("msg_id")],
            start_time=start_time,
            end_time=end_time,
            turn_count=len(merged),
            pii_spans=spans,
            pii_count=len(spans),
            status=LabelStatus.PENDING.value,
            label_source="rule",
        )
        db.add(segment)
        db.flush()
        mask_svc.persist_tokens(db, masked.hits)
        created += 1

    db.commit()
    return created


def run_clean_and_mask(db, *, thread_id: str | None = None, limit: int | None = None) -> dict[str, Any]:
    """批量清洗 + 脱敏 + 切段。"""
    run = _start_run(db, "clean", {"thread_id": thread_id, "limit": limit})
    try:
        query = db.query(Thread.thread_id)
        if thread_id:
            query = query.filter(Thread.thread_id == thread_id)
        thread_ids = [row[0] for row in query.all()]
        if limit:
            thread_ids = thread_ids[:limit]

        created = 0
        processed = 0
        for tid in thread_ids:
            created += build_segments_for_thread(db, tid)
            processed += 1

        stats = {"threads": processed, "segments_created": created}
        _finish_run(db, run, stats)
        return stats
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, {}, error=str(exc))
        raise


def run_classify(db, *, use_llm: bool | None = None, limit: int | None = None) -> dict[str, Any]:
    run = _start_run(db, "classify", {"use_llm": use_llm, "limit": limit})
    try:
        stats = classify_svc.classify_all(db, use_llm=use_llm, limit=limit)
        _finish_run(db, run, stats)
        return stats
    except Exception as exc:
        db.rollback()
        _finish_run(db, run, {}, error=str(exc))
        raise


def run_full_pipeline(db, *, use_llm: bool | None = None) -> dict[str, Any]:
    clean_stats = run_clean_and_mask(db)
    classify_stats = run_classify(db, use_llm=use_llm)
    return {"clean": clean_stats, "classify": classify_stats}


def approve_segment(
    db,
    segment: Segment,
    *,
    reviewer_id: str | None = None,
    reason: str | None = None,
) -> LabeledSegment:
    """通过审核 → 写入金标（幂等：同 source_segment_id 只保留一条）。"""
    scenario = segment.human_scenario or segment.auto_scenario or "other"
    quality = segment.human_quality or ("high" if (segment.auto_quality_score or 0) >= 7 else "medium")
    masked_text = segment.modified_masked_text or segment.masked_text or segment.original_text
    status = LabelStatus.MODIFIED.value if segment.modified_masked_text else LabelStatus.APPROVED.value

    labeled = (
        db.query(LabeledSegment)
        .filter(LabeledSegment.source_segment_id == segment.id)
        .first()
    )
    now = datetime.utcnow()
    if labeled is None:
        labeled = LabeledSegment(source_segment_id=segment.id)
        db.add(labeled)

    labeled.masked_text = masked_text
    labeled.conversation_json = segment.conversation_json
    labeled.thread_id = segment.thread_id
    labeled.channel = segment.channel
    labeled.marketplace = segment.marketplace
    labeled.language = segment.language
    labeled.order_ids = segment.order_ids
    labeled.source_message_ids = segment.source_message_ids
    labeled.start_time = segment.start_time
    labeled.end_time = segment.end_time
    labeled.scenario = scenario
    labeled.secondary_scenarios = segment.auto_secondary_scenarios or []
    labeled.sentiment = segment.auto_sentiment
    labeled.urgency = segment.auto_urgency
    labeled.resolution_status = segment.auto_resolution_status
    labeled.auto_quality_score = segment.auto_quality_score
    labeled.quality = quality
    labeled.flags = segment.auto_flags or []
    labeled.scenario_source = "human" if segment.human_scenario else (segment.label_source or "auto")
    labeled.confidence = segment.confidence
    labeled.labeler_version = segment.labeler_version
    labeled.status = LabelStatus.APPROVED.value
    labeled.approved_by = reviewer_id
    labeled.approved_at = now

    before = {
        "status": segment.status,
        "auto_scenario": segment.auto_scenario,
        "human_scenario": segment.human_scenario,
    }
    segment.status = status
    segment.reviewed_by = reviewer_id
    segment.reviewed_at = now

    db.add(
        ReviewEvent(
            segment_id=segment.id,
            labeled_segment_id=labeled.id,
            action=reason or ("modify" if segment.modified_masked_text else "approve"),
            reviewer_id=reviewer_id,
            before_json=before,
            after_json={"status": status, "scenario": scenario, "quality": quality},
            reason=reason,
        )
    )
    db.commit()
    db.refresh(labeled)
    return labeled


def reject_segment(db, segment: Segment, *, reviewer_id: str | None = None, reason: str = "") -> Segment:
    before = {"status": segment.status}
    segment.status = LabelStatus.REJECTED.value
    segment.reviewed_by = reviewer_id
    segment.reviewed_at = datetime.utcnow()
    db.add(
        ReviewEvent(
            segment_id=segment.id,
            action="reject",
            reviewer_id=reviewer_id,
            before_json=before,
            after_json={"status": segment.status},
            reason=reason,
        )
    )
    db.commit()
    return segment


def funnel_stats(db) -> dict[str, Any]:
    settings = get_settings()
    total_messages = db.query(func.count(RawMessage.id)).scalar() or 0
    cleaned_messages = (
        db.query(func.count(RawMessage.id)).filter(RawMessage.status.in_(["cleaned", "segmented"])).scalar() or 0
    )
    segments = db.query(func.count(Segment.id)).scalar() or 0
    labeled = db.query(func.count(Segment.id)).filter(Segment.auto_scenario.isnot(None)).scalar() or 0
    pending = (
        db.query(func.count(Segment.id)).filter(Segment.status == LabelStatus.PENDING.value).scalar() or 0
    )
    approved = (
        db.query(func.count(Segment.id))
        .filter(Segment.status.in_([LabelStatus.APPROVED.value, LabelStatus.MODIFIED.value]))
        .scalar()
        or 0
    )
    rejected = db.query(func.count(Segment.id)).filter(Segment.status == LabelStatus.REJECTED.value).scalar() or 0
    published = (
        db.query(func.count(LabeledSegment.id))
        .filter(LabeledSegment.status == LabelStatus.APPROVED.value)
        .scalar()
        or 0
    )
    avg_conf = db.query(func.avg(Segment.confidence)).scalar()
    pii_total = db.query(func.sum(Segment.pii_count)).scalar() or 0

    return {
        "messages_total": total_messages,
        "messages_kept": cleaned_messages,
        "drop_rate": round(1 - cleaned_messages / total_messages, 4) if total_messages else 0,
        "segments": segments,
        "auto_labeled": labeled,
        "pending": pending,
        "approved": approved,
        "rejected": rejected,
        "published": published,
        "avg_confidence": round(float(avg_conf), 4) if avg_conf else 0,
        "pii_spans_total": int(pii_total),
        "confident_threshold": settings.pipeline_confident_threshold,
    }
