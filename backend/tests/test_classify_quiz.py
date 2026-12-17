# -*- coding: utf-8 -*-
"""规则分类与考核判分的单元测试（不依赖 LLM / 数据库）。"""
from datetime import date

import random

from app.services.mock.master import build_master
from app.services.pipeline import classify as classify_svc
from app.services.quiz import build_bank_quiz, build_context, eval_expression, grade_calc, grade_case_offline, grade_choice


def _turns(buyer: str, agent: str = "") -> list[dict]:
    turns = [{"role": "user", "content": buyer}]
    if agent:
        turns.append({"role": "agent", "content": agent})
    return turns


def test_rule_scenario_order_tracking():
    label = classify_svc.classify_turns(
        _turns(
            "Where is my order 112-3456789-1234567? The tracking has not moved in 9 days.",
            "I checked with the carrier and opened a trace.",
        )
    )
    assert label.scenario == "order_tracking"
    assert label.confidence > 0.4


def test_rule_scenario_quality_issue_over_return():
    label = classify_svc.classify_turns(
        _turns(
            "The duvet cover arrived torn along the seam, and after one wash it pilled badly. I want a refund.",
            "I am sorry, I have shipped a replacement.",
        )
    )
    assert label.scenario == "quality_issue"


def test_rule_flags_complaint_risk():
    label = classify_svc.classify_turns(
        _turns("I am contacting my attorney, this is unacceptable and I want a chargeback.")
    )
    assert "complaint_risk" in label.flags
    assert "legal_risk" in label.flags
    assert label.urgency == "high"


def test_rule_quality_score_prefers_good_agent_reply():
    with_agent = classify_svc.classify_turns(
        _turns(
            "Materials question: is the sheet set long staple cotton?",
            "Yes, 100% long staple cotton with 400 thread count, OEKO-TEX certified, machine washable cold.",
        )
    )
    without_agent = classify_svc.classify_turns(_turns("Is the sheet set long staple cotton?"))
    assert with_agent.quality_score > without_agent.quality_score


def test_eval_expression_rejects_unsafe_input():
    assert eval_expression("price * 0.15", {"price": 100}) == 15.0
    try:
        eval_expression("__import__('os').system('ls')", {})
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("unsafe expression should be rejected")


def test_grade_calc_accepts_percentage_and_tolerance():
    question = {"standard_answer": 0.1837, "tolerance": 0.0001}
    assert grade_calc(question, "0.1837")["correct"] is True
    assert grade_calc(question, "18.37%")["correct"] is True
    assert grade_calc(question, "0.20")["correct"] is False


def test_grade_choice_accepts_letter_and_index():
    question = {"standard_answer": 2}
    assert grade_choice(question, "C")["correct"] is True
    assert grade_choice(question, "2")["correct"] is True
    assert grade_choice(question, "A")["correct"] is False


def test_grade_case_offline_uses_rubric():
    question = {
        "rubric": ["转化率下降", "搜索词排查", "竞价调整", "退货率监控"],
        "reference_answer": "转化率下降导致销售额下滑",
    }
    good = grade_case_offline(question, "先看转化率下降，然后做搜索词排查，再竞价调整，最后监控退货率")
    weak = grade_case_offline(question, "提高预算")
    assert good["score"] > weak["score"]


def test_bank_quiz_contains_all_question_types():
    master = build_master(20261217, date(2026, 9, 18), 90)
    context = {
        "brand": "HomeLoom Home Textiles",
        "products": master["products"],
        "campaigns": [
            {"campaign": "SP-Auto-Bedding", "impressions": 180000, "clicks": 2100,
             "spend": 1800.0, "ad_sales": 7200.0, "ad_orders": 96}
        ],
        "store_totals": {"total_sales": 250000.0, "ad_spend": 18000.0, "ad_sales": 72000.0},
    }
    questions = build_bank_quiz(context, seed=42, count=8, domain="mixed")
    types = {q["type"] for q in questions}
    assert types == {"choice", "calc", "case"}

    calc = [q for q in questions if q["type"] == "calc"]
    assert calc, "should generate calc questions"
    for question in calc:
        answer = question["standard_answer"]
        if isinstance(answer, list):
            assert all(value > 0 for value in answer)
        else:
            assert answer > 0


def test_product_margins_are_positive():
    master = build_master(20261217, date(2026, 9, 18), 90)
    for product in master["products"]:
        margin = (product["price"] - product["cost"] - product["price"] * product["referral_rate"] - product["fba_fee"]) / product["price"]
        assert margin > 0.05, product
