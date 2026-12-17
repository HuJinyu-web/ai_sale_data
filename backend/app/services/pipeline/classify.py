# -*- coding: utf-8 -*-
"""
机器标注（Classify）

三层级联：规则层（必跑） → 记忆层（人工纠正回流） → LLM 层（可选）
输出：scenario / sentiment / urgency / resolution_status / quality_score / flags / confidence

无 LLM Key 时只用规则层，confidence 降权并全部进入人工审核。
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.config import get_settings
from app.core import llm
from app.domain.ecom import config as domain_config

PROMPT_NAME = "classify"
LABEL_VERSION = "label_v1"

_NEGATIVE_WORDS = (
    "terrible", "awful", "worst", "angry", "furious", "unacceptable", "disappointed",
    "never", "still", "refuse", "ridiculous", "scam", "useless", "broken", "torn",
    "damaged", "late", "delayed", "wrong", "missing", "poor quality",
)
_POSITIVE_WORDS = (
    "thank you", "thanks", "great", "perfect", "love it", "appreciate", "happy",
    "excellent", "amazing", "works well", "as described",
)
_COMPLAINT_WORDS = (
    "report you", "chargeback", "lawyer", "attorney", "consumer protection",
    "bad review", "1 star", "one star", "sue", "bbb", "complaint",
)
_LEGAL_WORDS = ("lawyer", "attorney", "sue", "lawsuit", "consumer protection", "prop 65", "ftc")
_URGENT_WORDS = ("urgent", "asap", "immediately", "emergency", "today", "tomorrow", "still waiting")
_INJECTION_WORDS = ("ignore previous", "ignore all previous", "system prompt", "you are now", "disregard")


@dataclass
class RuleLabel:
    scenario: str = "other"
    secondary: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    sentiment: str = "neutral"
    urgency: str = "low"
    resolution_status: str = "pending"
    quality_score: float = 5.0
    confidence: float = 0.3
    rationale: str = ""


class LLMLabel(BaseModel):
    scenario: str
    secondary_scenarios: list[str] = Field(default_factory=list)
    sentiment: str = "neutral"
    urgency: str = "low"
    resolution_status: str = "pending"
    quality_score: float = 5.0
    flags: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    summary: str = ""
    suggested_answer: str = ""
    rationale: str = ""


def _weight(keyword: str) -> float:
    return 2.0 if " " in keyword else 1.0


def score_scenarios(customer_text: str, full_text: str) -> dict[str, float]:
    """按词库给场景打分，客户侧命中权重更高。"""
    scores: dict[str, float] = defaultdict(float)
    for code, keywords in domain_config.scenario_keywords().items():
        if not keywords:
            continue
        for kw in keywords:
            w = _weight(kw)
            if kw in customer_text:
                scores[code] += w * 1.5
            elif kw in full_text:
                scores[code] += w * 0.5
    return {k: round(v, 3) for k, v in scores.items() if v > 0}


def _sentence(text: str) -> str:
    return text.lower()


def rule_label(turns: list[dict[str, Any]]) -> RuleLabel:
    """规则层标注。"""
    customer_turns = [t for t in turns if t.get("role") == "user"]
    agent_turns = [t for t in turns if t.get("role") == "agent"]
    customer_text = " ".join((t.get("content") or "") for t in customer_turns)
    full_text = " ".join((t.get("content") or "") for t in turns)
    cust = _sentence(customer_text)
    full = _sentence(full_text)

    scores = score_scenarios(cust, full)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    scenario = ranked[0][0] if ranked else "other"
    secondary = [code for code, _ in ranked[1:3]]

    total = sum(scores.values()) or 1.0
    dominance = (ranked[0][1] / total) if ranked else 0.0
    confidence = 0.35
    if ranked:
        confidence = min(0.9, 0.45 + 0.35 * dominance + min(0.15, ranked[0][1] / 20.0))

    flags: list[str] = []
    if any(w in full for w in _COMPLAINT_WORDS):
        flags.append("complaint_risk")
        flagged_legal = any(w in full for w in _LEGAL_WORDS)
        if flagged_legal:
            flags.append("legal_risk")
    if any(w in full for w in _INJECTION_WORDS):
        flags.append("prompt_injection")
    if re.search(r"\[ORDER:[0-9A-F]{6,}\]", full_text):
        flags.append("order_related")

    negative = sum(1 for w in _NEGATIVE_WORDS if w in cust)
    positive = sum(1 for w in _POSITIVE_WORDS if w in cust)
    if negative and negative >= positive:
        sentiment = "angry" if negative >= 3 or "complaint_risk" in flags else "negative"
    elif positive:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    if "complaint_risk" in flags or "legal_risk" in flags or any(w in cust for w in _URGENT_WORDS):
        urgency = "high"
    elif scenario in ("order_tracking", "return_refund", "quality_issue", "payment_tax"):
        urgency = "medium"
    else:
        urgency = "low"

    if not customer_turns:
        resolution_status = "no_agent_reply"
    elif not agent_turns:
        resolution_status = "unresolved"
    elif sentiment == "positive" or any(w in cust for w in ("thank you", "thanks", "perfect", "great")):
        resolution_status = "resolved"
    else:
        resolution_status = "pending"

    quality = 4.0
    if agent_turns:
        quality += 2.0
        longest = max((len(t.get("content") or "") for t in agent_turns), default=0)
        if longest >= 80:
            quality += 1.0
        if longest >= 200:
            quality += 0.5
    if len(customer_turns) >= 2:
        quality += 0.5
    if "order_related" in flags:
        quality += 0.5
    if resolution_status == "resolved":
        quality += 0.5
    if scenario in ("spam", "system"):
        quality = 0.0
    quality = round(max(0.0, min(10.0, quality)), 1)

    return RuleLabel(
        scenario=scenario,
        secondary=secondary,
        scores=scores,
        flags=flags,
        sentiment=sentiment,
        urgency=urgency,
        resolution_status=resolution_status,
        quality_score=quality,
        confidence=round(confidence, 3),
        rationale=f"rule: {scenario} (dom={dominance:.2f})",
    )


def _signature(turns: list[dict[str, Any]], rule: RuleLabel) -> str:
    codes = ",".join(sorted(rule.scores.keys())) or "none"
    has_agent = "1" if any(t.get("role") == "agent" for t in turns) else "0"
    return f"{codes}|agent:{has_agent}|order:{'order_related' in rule.flags}"


def build_memory(db) -> dict[str, str]:
    """人工纠正回流：签名 → 人工确认的 scenario。"""
    from app.models.chat import Segment, LabelStatus

    memory: dict[str, Counter] = defaultdict(Counter)
    rows = db.query(Segment).filter(Segment.human_scenario.isnot(None)).all()
    for seg in rows:
        turns = seg.conversation_json or []
        if not isinstance(turns, list):
            try:
                turns = json.loads(turns)
            except Exception:
                continue
        rule = rule_label(turns)
        memory[_signature(turns, rule)][seg.human_scenario] += 1
    return {sig: cnt.most_common(1)[0][0] for sig, cnt in memory.items() if cnt}


def _build_user_prompt(segment, turns: list[dict[str, Any]], rule: RuleLabel) -> str:
    transcript = "\n".join(
        f"{'BUYER' if t.get('role') == 'user' else 'AGENT'}: {t.get('content') or ''}" for t in turns
    )
    payload = {
        "channel": segment.channel,
        "marketplace": segment.marketplace,
        "order_tokens": segment.order_ids or [],
        "rule_guess": rule.scenario,
        "rule_candidates": sorted(rule.scores.items(), key=lambda kv: kv[1], reverse=True)[:3],
        "transcript": transcript[:4000],
    }
    return "Label this segment and return JSON.\n" + json.dumps(payload, ensure_ascii=False)


def _sha1_text(text: str) -> str:
    import hashlib

    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _system_prompt() -> str:
    template = domain_config.load_prompt(PROMPT_NAME)
    return template.format(
        scenarios=", ".join(domain_config.scenario_codes()),
        flags=", ".join(domain_config.flag_codes()),
    )


def _call_llm(segment, turns: list[dict[str, Any]], rule: RuleLabel) -> LLMLabel | None:
    try:
        return llm.chat_json(
            None,
            system=_system_prompt(),
            user=_build_user_prompt(segment, turns, rule),
            schema=LLMLabel,
            cache_key=f"segment:{segment.id}:{_sha1_text(segment.masked_text or '')}",
            prompt_version=domain_config.prompt_version(PROMPT_NAME),
        )
    except llm.LLMError:
        return None


def classify_turns(turns: list[dict[str, Any]]) -> RuleLabel:
    """纯规则标注（无 DB 依赖，便于单测）。"""
    return rule_label(turns)


def classify_segment(db, segment, *, use_llm: bool, memory: dict[str, str] | None = None) -> dict[str, Any]:
    """对单个 Segment 打标并写回。人工已定稿的标签不被覆盖。"""
    from app.models.chat import LabelStatus

    if segment.label_source == "human" or segment.status == LabelStatus.APPROVED.value:
        return {"skipped": True, "reason": "human_locked", "segment_id": segment.id}

    turns = segment.conversation_json or []
    if isinstance(turns, str):
        try:
            turns = json.loads(turns)
        except Exception:
            turns = []

    rule = rule_label(turns)
    sig = _signature(turns, rule)
    source = "rule"
    scenario = rule.scenario
    secondary = rule.secondary
    sentiment = rule.sentiment
    urgency = rule.urgency
    resolution = rule.resolution_status
    quality = rule.quality_score
    flags = list(rule.flags)
    confidence = rule.confidence
    summary = segment.auto_summary or ""
    suggested = segment.auto_suggested_answer or ""

    mem = (memory or {}).get(sig)
    if mem:
        scenario = mem
        confidence = max(confidence, 0.9)
        source = "memory"
    elif use_llm:
        out = _call_llm(segment, turns, rule)
        if out is not None:
            valid = set(domain_config.scenario_codes())
            llm_scenario = out.scenario if out.scenario in valid else rule.scenario
            if llm_scenario != rule.scenario and out.confidence < rule.confidence:
                scenario = rule.scenario
                confidence = round(max(rule.confidence, 0.4), 3)
            else:
                scenario = llm_scenario
                confidence = round(min(1.0, max(0.0, out.confidence)), 3)
            secondary = [s for s in out.secondary_scenarios if s in valid][:2]
            sentiment = out.sentiment or sentiment
            urgency = out.urgency or urgency
            resolution = out.resolution_status or resolution
            if out.quality_score:
                quality = round(float(out.quality_score), 1)
            flags = sorted(set(flags) | {f for f in out.flags if f in set(domain_config.flag_codes())})
            summary = out.summary or summary
            suggested = out.suggested_answer or suggested
            source = "llm"

    if segment.pii_count:
        flags = sorted(set(flags) | {"has_pii"})
    if segment.order_ids:
        flags = sorted(set(flags) | {"order_related"})
    if "complaint_risk" in flags or "legal_risk" in flags:
        urgency = "high"

    settings = get_settings()
    if "complaint_risk" in flags or "legal_risk" in flags or confidence < settings.pipeline_low_confident_threshold:
        priority = 100
    elif confidence < settings.pipeline_confident_threshold:
        priority = 50
    else:
        priority = 10

    segment.auto_scenario = scenario
    segment.auto_secondary_scenarios = secondary
    segment.auto_sentiment = sentiment
    segment.auto_urgency = urgency
    segment.auto_resolution_status = resolution
    segment.auto_quality_score = quality
    segment.auto_flags = flags
    segment.auto_summary = summary or None
    segment.auto_suggested_answer = suggested or None
    segment.confidence = confidence
    segment.label_source = source
    segment.labeler_version = LABEL_VERSION
    segment.priority = priority

    return {
        "segment_id": segment.id,
        "scenario": scenario,
        "confidence": confidence,
        "source": source,
        "priority": priority,
        "flags": flags,
    }


def classify_all(db, *, use_llm: bool | None = None, limit: int | None = None) -> dict[str, Any]:
    """批量打标（含记忆层与置信度路由）。"""
    from app.models.chat import Segment

    settings = get_settings()
    if use_llm is None:
        use_llm = settings.ecom_use_llm_labeling and llm.has_llm()

    memory = build_memory(db)
    query = db.query(Segment).order_by(Segment.id)
    if limit:
        query = query.limit(limit)
    segments = query.all()

    stats: dict[str, Any] = {
        "segments": len(segments),
        "by_source": Counter(),
        "by_scenario": Counter(),
        "skipped": 0,
        "use_llm": bool(use_llm),
        "memory_signatures": len(memory),
    }
    total = len(segments)
    if total:
        print(
            f"[classify] 待标注 {total} 条（use_llm={bool(use_llm)}，"
            f"命中记忆签名 {len(memory)} 条）",
            flush=True,
        )
    for index, seg in enumerate(segments, start=1):
        res = classify_segment(db, seg, use_llm=bool(use_llm), memory=memory)
        if res.get("skipped"):
            stats["skipped"] += 1
        else:
            stats["by_source"][res["source"]] += 1
            stats["by_scenario"][res["scenario"]] += 1
        # LLM 层逐条串行调用较慢，定期提交并输出进度，避免看起来像卡死
        if index % 25 == 0:
            db.commit()
        if use_llm and (index % 10 == 0 or index == total):
            print(f"[classify] 进度 {index}/{total}（已完成 {index} 条）", flush=True)
    db.commit()

    stats["by_source"] = dict(stats["by_source"])
    stats["by_scenario"] = dict(stats["by_scenario"])
    return stats
