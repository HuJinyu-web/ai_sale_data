# -*- coding: utf-8 -*-
"""
评测（Evaluate）

对 mock 数据自带的 ground truth 计算：
- 场景分类：accuracy / precision / recall / f1（macro）+ 混淆矩阵
- 脱敏：各 PII 类型召回率
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

from app.models.chat import LabelStatus, PipelineRun, RawMessage, Segment

METRICS = ("accuracy", "precision", "recall", "f1")


def compute_metrics(pairs: list[tuple[str, str]]) -> dict[str, float]:
    n = len(pairs)
    if n == 0:
        return {m: 0.0 for m in METRICS}
    accuracy = sum(1 for t, p in pairs if t == p) / n
    labels = sorted({t for t, _ in pairs} | {p for _, p in pairs})
    precs: list[float] = []
    recs: list[float] = []
    f1s: list[float] = []
    for lab in labels:
        tp = sum(1 for t, p in pairs if t == lab and p == lab)
        fp = sum(1 for t, p in pairs if t != lab and p == lab)
        fn = sum(1 for t, p in pairs if t == lab and p != lab)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        precs.append(prec)
        recs.append(rec)
        f1s.append(f1)
    return {
        "accuracy": round(accuracy, 6),
        "precision": round(sum(precs) / len(precs), 6),
        "recall": round(sum(recs) / len(recs), 6),
        "f1": round(sum(f1s) / len(f1s), 6),
    }


def _payload_truth(message: RawMessage) -> dict[str, Any]:
    payload = message.raw_payload
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            return {}
    if not isinstance(payload, dict):
        return {}
    truth = payload.get("_truth")
    return truth if isinstance(truth, dict) else {}


def segment_truth(db, segment: Segment) -> tuple[str, set[str]]:
    """从来源消息的 _truth 推导该段的真实场景与真实 PII 类型集合。"""
    ids = segment.source_message_ids or []
    if not isinstance(ids, list) or not ids:
        return "", set()
    messages = db.query(RawMessage).filter(RawMessage.id.in_(ids)).all()
    scenario_counter: Counter = Counter()
    pii_types: set[str] = set()
    for msg in messages:
        truth = _payload_truth(msg)
        scenario = truth.get("scenario")
        if scenario and (msg.sender_type == "customer"):
            scenario_counter[scenario] += 1
        for pii in truth.get("pii_types") or []:
            pii_types.add(pii)
    scenario = scenario_counter.most_common(1)[0][0] if scenario_counter else ""
    return scenario, pii_types


def evaluate_scenario(db, *, only_auto: bool = True) -> dict[str, Any]:
    query = db.query(Segment)
    if only_auto:
        query = query.filter(Segment.status != LabelStatus.REJECTED.value)
    segments = query.all()

    pairs: list[tuple[str, str]] = []
    confusion: dict[str, Counter] = defaultdict(Counter)
    missing_truth = 0
    for seg in segments:
        truth, _ = segment_truth(db, seg)
        if not truth:
            missing_truth += 1
            continue
        pred = seg.human_scenario or seg.auto_scenario or "other"
        pairs.append((truth, pred))
        confusion[truth][pred] += 1

    metrics = compute_metrics(pairs)
    return {
        "scored": len(pairs),
        "missing_truth": missing_truth,
        "metrics": metrics,
        "confusion": {k: dict(v) for k, v in confusion.items()},
    }


def evaluate_pii(db) -> dict[str, Any]:
    segments = db.query(Segment).all()
    truth_counter: Counter = Counter()
    hit_counter: Counter = Counter()
    scored = 0
    for seg in segments:
        _, truth_types = segment_truth(db, seg)
        if not truth_types:
            continue
        scored += 1
        detected = {span.get("pii_type") for span in (seg.pii_spans or []) if isinstance(span, dict)}
        for pii_type in truth_types:
            truth_counter[pii_type] += 1
            if pii_type in detected:
                hit_counter[pii_type] += 1

    per_type = {}
    for pii_type, total in truth_counter.items():
        hit = hit_counter.get(pii_type, 0)
        per_type[pii_type] = {
            "truth": total,
            "detected": hit,
            "recall": round(hit / total, 4) if total else 0.0,
        }
    overall_total = sum(truth_counter.values())
    overall_hit = sum(hit_counter.values())
    return {
        "scored_segments": scored,
        "overall_recall": round(overall_hit / overall_total, 4) if overall_total else 0.0,
        "by_type": per_type,
    }


def run_evaluation(db, *, stage: str = "eval") -> dict[str, Any]:
    scenario = evaluate_scenario(db)
    pii = evaluate_pii(db)
    report = {"scenario": scenario, "pii": pii}
    run = PipelineRun(
        stage=stage,
        status="success",
        params_json={"only_auto": True},
        stats_json=report,
    )
    db.add(run)
    db.commit()
    return report
