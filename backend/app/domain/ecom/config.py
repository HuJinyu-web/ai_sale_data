# -*- coding: utf-8 -*-
"""领域配置加载器（跨境电商）。"""

from __future__ import annotations

from pathlib import Path

import yaml

from app.config import get_settings

_DOMAIN_DIR = Path(__file__).resolve().parent

_PROMPT_VERSIONS = {
    "classify": "classify_v1",
    "suggest": "suggest_v1",
    "ops_quiz_generate": "ops_quiz_generate_v1",
    "ops_quiz_grade": "ops_quiz_grade_v1",
}


def _read_yaml(name: str) -> dict:
    path = _DOMAIN_DIR / name
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def taxonomy() -> dict[str, dict[str, str]]:
    data = _read_yaml("taxonomy.yml")
    return data.get("scenarios", {})


def scenario_codes() -> list[str]:
    return list(taxonomy().keys())


def label_of(code: str | None) -> str | None:
    if not code:
        return None
    return taxonomy().get(code, {}).get("label_zh", code)


def scenario_labels() -> list[dict[str, str]]:
    return [{"code": code, "label": label_of(code)} for code in scenario_codes()]


def pii_policy() -> dict:
    return _read_yaml("pii_policy.yml")


def pii_patterns() -> list[dict]:
    return pii_policy().get("patterns", [])


def scenario_keywords() -> dict[str, list[str]]:
    data = taxonomy()
    return {code: item.get("keywords", []) or [] for code, item in data.items()}


def noise_patterns() -> dict:
    return _read_yaml("noise_patterns.yml")


def ops_knowledge() -> dict:
    return _read_yaml("ops_knowledge.yml")


def ops_domain_label(domain: str) -> str:
    domains = ops_knowledge().get("domains", [])
    for item in domains:
        if item.get("code") == domain:
            return item.get("label_zh", domain)
    return domain


def prompt_version(name: str) -> str:
    return _PROMPT_VERSIONS.get(name, "v1")


def load_prompt(name: str) -> str:
    path = _DOMAIN_DIR / "prompts" / f"{name}.md"
    return path.read_text(encoding="utf-8")


def flag_codes() -> list[str]:
    return [
        "order_related",
        "has_pii",
        "complaint_risk",
        "legal_risk",
        "prompt_injection",
        "escalate",
    ]
