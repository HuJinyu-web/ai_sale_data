# -*- coding: utf-8 -*-
"""
AI 运营考核服务

题库域：利润核算 / 亚马逊广告 / Listing 运营 / 库存供应链 / 合规 / 实战诊断
题型：choice（选择）、calc（计算，自动判分）、case（案例，AI 评分）
"""
from __future__ import annotations

import json
import random
import re
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, Field

from app.core import llm
from app.domain.ecom import config as domain_config
from app.models.chat import AdDaily, Order, Product, Quiz, QuizAttempt

QUESTION_TYPES = ("choice", "calc", "case")
SCORE_PER_QUESTION = 10.0


# ==================== 出题上下文 ====================

def build_context(db) -> dict[str, Any]:
    """用真实 mock 数字构造出题上下文（保证计算题可复算）。"""
    products = db.query(Product).all()
    product_rows = [
        {
            "sku": p.sku,
            "title": p.title,
            "price": p.price,
            "cost": p.cost,
            "referral_rate": p.referral_rate,
            "fba_fee": p.fba_fee,
            "return_rate": p.return_rate,
            "gross_margin": p.gross_margin,
        }
        for p in products
    ]

    ad_rows = db.query(AdDaily).all()
    campaign_totals: dict[str, dict[str, float]] = {}
    for row in ad_rows:
        bucket = campaign_totals.setdefault(
            row.campaign,
            {"impressions": 0.0, "clicks": 0.0, "spend": 0.0, "ad_sales": 0.0, "ad_orders": 0.0},
        )
        bucket["impressions"] += row.impressions or 0
        bucket["clicks"] += row.clicks or 0
        bucket["spend"] += row.spend or 0
        bucket["ad_sales"] += row.ad_sales or 0
        bucket["ad_orders"] += row.ad_orders or 0

    orders = db.query(Order).all()
    total_sales = sum(o.amount_usd or 0 for o in orders if not o.is_return)
    refunds = sum(o.refund_amount or 0 for o in orders if o.is_return)
    spend = sum(r["spend"] for r in campaign_totals.values())
    ad_sales = sum(r["ad_sales"] for r in campaign_totals.values())

    return {
        "brand": "HomeLoom Home Textiles",
        "marketplace": "Amazon US",
        "products": product_rows,
        "campaigns": [
            {
                "campaign": name,
                "impressions": int(values["impressions"]),
                "clicks": int(values["clicks"]),
                "spend": round(values["spend"], 2),
                "ad_sales": round(values["ad_sales"], 2),
                "ad_orders": int(values["ad_orders"]),
            }
            for name, values in sorted(campaign_totals.items())
        ],
        "store_totals": {
            "total_sales": round(total_sales, 2),
            "refunds": round(refunds, 2),
            "net_revenue": round(total_sales - refunds, 2),
            "ad_spend": round(spend, 2),
            "ad_sales": round(ad_sales, 2),
            "order_count": len(orders),
            "return_count": sum(1 for o in orders if o.is_return),
        },
    }


# ==================== 计算题（离线可复算） ====================

_ALLOWED_EXPR = re.compile(r"^[0-9a-zA-Z_+\-*/%().,\[\] \t]+$")


def eval_expression(expression: str, variables: dict[str, float]) -> Any:
    """安全求值（仅允许数字与已声明的变量）。"""
    if not _ALLOWED_EXPR.match(expression or ""):
        raise ValueError(f"非法表达式: {expression}")
    allowed = {k: v for k, v in variables.items() if isinstance(v, (int, float))}
    return eval(expression, {"__builtins__": {}}, allowed)  # noqa: S307 - 表达式来自受控配置


def _pick_product(context: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    products = context.get("products") or []
    if not products:
        return {"sku": "HL-BED-001", "title": "Duvet Cover Set", "price": 89.99, "cost": 41.0,
                "referral_rate": 0.15, "fba_fee": 11.36, "return_rate": 0.08}
    return products[rng.randrange(len(products))]


def build_calc_questions(
    context: dict[str, Any],
    rng: random.Random,
    count: int,
    domain: str = "mixed",
) -> list[dict[str, Any]]:
    templates = {t["code"]: t for t in (domain_config.ops_knowledge().get("calc_templates") or [])}
    campaigns = context.get("campaigns") or []
    totals = context.get("store_totals") or {}
    questions: list[dict[str, Any]] = []
    all_codes = ["calc_net_profit", "calc_breakeven_acos", "calc_acos", "calc_cpc_ctr", "calc_tacos"]
    if domain == "profit":
        codes_pool = ["calc_net_profit", "calc_breakeven_acos"]
    elif domain == "ads":
        codes_pool = ["calc_acos", "calc_cpc_ctr", "calc_tacos"]
    else:
        codes_pool = all_codes

    attempts = 0
    while len(questions) < count and attempts < count * 6:
        attempts += 1
        code = codes_pool[len(questions) % len(codes_pool)]
        template = templates.get(code)
        if not template:
            break
        product = _pick_product(context, rng)
        units = rng.randint(180, 900)
        ad_spend = round(units * product["price"] * rng.uniform(0.05, 0.12), 2)
        campaign = campaigns[rng.randrange(len(campaigns))] if campaigns else {
            "campaign": "SP-Auto-Bedding", "impressions": 180000, "clicks": 2100,
            "spend": 1800.0, "ad_sales": 7200.0, "ad_orders": 96,
        }
        variables = {
            "sku": product["sku"],
            "title": product["title"],
            "price": product["price"],
            "cost": product["cost"],
            "referral_rate": product["referral_rate"],
            "fba_fee": product["fba_fee"],
            "return_rate": round(product["return_rate"] or 0.05, 4),
            "return_loss": 12.0,
            "units": units,
            "ad_spend": ad_spend,
            "campaign": campaign["campaign"],
            "impressions": campaign["impressions"],
            "clicks": campaign["clicks"],
            "spend": campaign["spend"],
            "ad_sales": campaign["ad_sales"],
            "ad_orders": campaign["ad_orders"],
            "total_sales": totals.get("total_sales") or 250000.0,
        }
        try:
            answer = eval_expression(template["answer_expression"], variables)
        except Exception:
            continue
        if isinstance(answer, list):
            rounded = [round(float(v), 4) for v in answer]
        else:
            rounded = round(float(answer), 4)

        # 计算题必须「有教学意义」：净利为正、ACOS 与盈亏平衡可比较
        if code in ("calc_net_profit", "calc_breakeven_acos") and not isinstance(rounded, list) and rounded <= 0.02:
            continue

        try:
            stem = template["prompt_template"].format(**variables)
        except KeyError:
            stem = template["prompt_template"]

        questions.append(
            {
                "id": f"{code}-{len(questions) + 1}",
                "type": "calc",
                "domain": template["domain"],
                "difficulty": "medium" if code in ("calc_acos", "calc_cpc_ctr") else "hard",
                "stem": stem,
                "unit": template.get("unit", ""),
                "standard_answer": rounded,
                "tolerance": float(template.get("tolerance") or 0.01),
                "explanation": f"按公式 {template['answer_expression']} 代入本题数据计算。",
                "source_ref": {"template": code, "sku": product["sku"], "campaign": campaign["campaign"]},
            }
        )
    return questions


def build_bank_quiz(
    context: dict[str, Any],
    *,
    seed: int = 42,
    count: int = 8,
    domain: str = "mixed",
) -> list[dict[str, Any]]:
    """离线组卷：选择题 + 计算题 + 案例题（确定性）。"""
    rng = random.Random(seed)
    ops = domain_config.ops_knowledge()

    def _filtered(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if domain == "mixed":
            return items
        picked = [item for item in items if item.get("domain") == domain]
        return picked or items

    choices = []
    for idx, item in enumerate(_filtered(ops.get("choice_bank") or [])):
        choices.append(
            {
                "id": f"choice-{idx + 1}",
                "type": "choice",
                "domain": item["domain"],
                "difficulty": item.get("difficulty", "medium"),
                "stem": item["stem"],
                "options": item["options"],
                "standard_answer": int(item["answer_index"]),
                "explanation": item.get("explanation", ""),
            }
        )
    cases = []
    for idx, item in enumerate(_filtered(ops.get("case_bank") or [])):
        cases.append(
            {
                "id": f"case-{idx + 1}",
                "type": "case",
                "domain": item["domain"],
                "difficulty": item.get("difficulty", "hard"),
                "stem": item["stem"],
                "reference_answer": item.get("reference_answer", ""),
                "rubric": item.get("rubric", []),
            }
        )

    n_case = 1 if (count >= 3 and cases) else 0
    n_choice = min(len(choices), max(1, (count - n_case) // 2))
    n_calc = max(1, count - n_choice - n_case)

    picked_choices = rng.sample(choices, n_choice) if choices else []
    calc = build_calc_questions(context, rng, n_calc, domain=domain)
    picked_cases = rng.sample(cases, n_case) if cases else []

    questions = picked_choices + calc + picked_cases
    for idx, q in enumerate(questions, start=1):
        q["seq"] = idx
    return questions


# ==================== LLM 组卷（可选） ====================

class LLMQuestion(BaseModel):
    type: str
    domain: str
    difficulty: str = "medium"
    stem: str
    options: list[str] = Field(default_factory=list)
    standard_answer: Any = None
    tolerance: float = 0.01
    unit: str = ""
    explanation: str = ""
    reference_answer: str = ""
    rubric: list[str] = Field(default_factory=list)


class LLMQuiz(BaseModel):
    title: str = ""
    questions: list[LLMQuestion] = Field(default_factory=list)


def generate_llm_questions(db, context: dict[str, Any], *, domain: str, count: int) -> list[dict[str, Any]]:
    prompt = domain_config.load_prompt("ops_quiz_generate").format(
        domain=domain,
        count=count,
        domains=", ".join(d["code"] for d in domain_config.ops_knowledge().get("domains") or []),
    )
    user = json.dumps(context, ensure_ascii=False)[:9000]
    try:
        result = llm.chat_json(
            None,
            system=prompt,
            user=user,
            schema=LLMQuiz,
            cache_key=f"quiz:{domain}:{count}:{hash(user) & 0xFFFFFFFF}",
            prompt_version=domain_config.prompt_version("ops_quiz_generate"),
        )
    except llm.LLMError:
        return []

    questions: list[dict[str, Any]] = []
    for idx, q in enumerate(result.questions, start=1):
        if q.type not in QUESTION_TYPES:
            continue
        item = q.model_dump()
        item["id"] = item.get("id") or f"{q.type}-{idx}"
        item["seq"] = idx
        questions.append(item)
    return questions


# ==================== 组卷与判分 ====================

def create_quiz(db, *, domain: str = "mixed", count: int = 8, use_llm: bool | None = None) -> Quiz:
    context = build_context(db)
    questions: list[dict[str, Any]] = []
    if use_llm is None:
        from app.config import get_settings

        use_llm = get_settings().ecom_use_llm_labeling and llm.has_llm()
    if use_llm:
        questions = generate_llm_questions(db, context, domain=domain, count=count)
    if not questions:
        questions = build_bank_quiz(context, seed=random.randrange(1, 10**6), count=count, domain=domain)

    domain_label = domain_config.ops_domain_label(domain)
    quiz = Quiz(
        title=f"{context['brand']} · {domain_label}考核",
        domain=domain,
        questions_json=questions,
        question_count=len(questions),
        difficulty_mix={
            "choice": sum(1 for q in questions if q["type"] == "choice"),
            "calc": sum(1 for q in questions if q["type"] == "calc"),
            "case": sum(1 for q in questions if q["type"] == "case"),
        },
        generated_by="llm" if use_llm and questions else "bank",
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    return quiz


_NUMBER_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")


def _parse_numbers(text: str) -> list[float]:
    if text is None:
        return []
    values = []
    for token in _NUMBER_RE.findall(str(text).replace(",", "")):
        try:
            values.append(float(token))
        except ValueError:
            continue
    return values


def grade_calc(question: dict[str, Any], answer_text: str) -> dict[str, Any]:
    standard = question.get("standard_answer")
    tolerance = float(question.get("tolerance") or 0.01)
    expected = standard if isinstance(standard, list) else [standard]
    given = _parse_numbers(answer_text)

    if not given:
        return {"score": 0.0, "correct": False, "detail": "未识别到数值"}

    hits = 0
    details = []
    for idx, target in enumerate(expected):
        try:
            target = float(target)
        except (TypeError, ValueError):
            continue
        if idx >= len(given):
            details.append(f"缺少第 {idx + 1} 个答案")
            continue
        value = given[idx]
        if abs(value - target) <= tolerance:
            hits += 1
            details.append(f"第 {idx + 1} 个答案正确")
        elif abs(value / 100 - target) <= tolerance:  # 允许以百分比形式作答
            hits += 1
            details.append(f"第 {idx + 1} 个答案正确（百分比形式）")
        else:
            details.append(f"第 {idx + 1} 个答案错误：应为 {target}")

    total = max(1, len([e for e in expected if e is not None]))
    score = round(SCORE_PER_QUESTION * hits / total, 2)
    return {"score": score, "correct": hits == total, "detail": "；".join(details)}


def grade_choice(question: dict[str, Any], answer: Any) -> dict[str, Any]:
    standard = question.get("standard_answer")
    given = answer
    if isinstance(given, str):
        stripped = given.strip().upper()
        if stripped in ("A", "B", "C", "D", "E", "F"):
            given = ord(stripped) - ord("A")
        else:
            given = _parse_numbers(stripped)
            given = int(given[0]) if given else None
    try:
        correct = int(given) == int(standard)
    except (TypeError, ValueError):
        correct = False
    return {
        "score": SCORE_PER_QUESTION if correct else 0.0,
        "correct": correct,
        "detail": "选择正确" if correct else f"正确答案是 {standard}",
    }


def grade_case_offline(question: dict[str, Any], answer_text: str) -> dict[str, Any]:
    """无 LLM 时的案例题兜底评分：按 rubric 关键词覆盖度。"""
    rubric = question.get("rubric") or []
    answer = (answer_text or "").lower()
    if not rubric:
        return {"score": 0.0, "detail": "无评分细则"}
    hit = 0
    hits = []
    for item in rubric:
        keywords = [w for w in re.split(r"[、，,/\s]+", str(item)) if len(w) >= 2]
        if any(w.lower() in answer for w in keywords):
            hit += 1
            hits.append(item)
    score = round(SCORE_PER_QUESTION * hit / len(rubric), 2)
    return {"score": score, "detail": f"命中评分要点 {hit}/{len(rubric)}：{'；'.join(hits)}"}


class CaseJudgement(BaseModel):
    score: float = 0.0
    feedback: str = ""
    hit_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)


def grade_case_llm(question: dict[str, Any], answer_text: str) -> dict[str, Any]:
    system = domain_config.load_prompt("ops_quiz_grade").format(score_per_question=SCORE_PER_QUESTION)
    user = json.dumps(
        {
            "question": question.get("stem"),
            "reference_answer": question.get("reference_answer"),
            "rubric": question.get("rubric"),
            "candidate_answer": answer_text,
        },
        ensure_ascii=False,
    )
    try:
        result = llm.chat_json(
            None,
            system=system,
            user=user,
            schema=CaseJudgement,
            cache_key=f"grade:{hash(user) & 0xFFFFFFFF}",
            prompt_version=domain_config.prompt_version("ops_quiz_grade"),
        )
    except llm.LLMError:
        return grade_case_offline(question, answer_text)
    return {
        "score": round(float(result.score), 2),
        "detail": result.feedback,
        "hit_points": result.hit_points,
        "missing_points": result.missing_points,
    }


def grade_attempt(db, quiz: Quiz, answers: dict[str, Any], *, use_llm: bool | None = None) -> QuizAttempt:
    questions = quiz.questions_json or []
    results = []
    objective_scores: list[float] = []
    case_scores: list[float] = []

    if use_llm is None:
        from app.config import get_settings

        use_llm = get_settings().ecom_use_llm_labeling and llm.has_llm()

    for question in questions:
        qid = str(question.get("id"))
        answer = answers.get(qid, answers.get(question.get("seq"), ""))
        if question["type"] == "choice":
            outcome = grade_choice(question, answer)
            objective_scores.append(outcome["score"])
        elif question["type"] == "calc":
            outcome = grade_calc(question, answer)
            objective_scores.append(outcome["score"])
        else:
            outcome = grade_case_llm(question, answer) if use_llm else grade_case_offline(question, answer)
            case_scores.append(outcome["score"])
        results.append(
            {
                "id": qid,
                "seq": question.get("seq"),
                "type": question["type"],
                "domain": question.get("domain"),
                "score": outcome["score"],
                "detail": outcome.get("detail"),
                "answer": answer,
                "standard_answer": question.get("standard_answer"),
                "reference_answer": question.get("reference_answer"),
                "explanation": question.get("explanation"),
            }
        )

    def _avg(values: list[float]) -> float:
        return round(sum(values) / len(values), 2) if values else 0.0

    auto_score = _avg(objective_scores)
    all_scores = objective_scores + case_scores
    total = _avg(all_scores)

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_answers_json={"answers": answers, "results": results},
        ai_evaluation_json={
            "results": results,
            "objective_scores": objective_scores,
            "case_scores": case_scores,
            "summary": {
                "objective_avg": auto_score,
                "case_avg": _avg(case_scores),
                "total_avg": total,
                "question_count": len(questions),
            },
        },
        auto_score=auto_score,
        ai_total_score=total,
        status="graded",
    )
    from datetime import datetime

    attempt.submitted_at = datetime.utcnow()
    attempt.graded_at = datetime.utcnow()
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt
