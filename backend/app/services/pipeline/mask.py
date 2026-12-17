# -*- coding: utf-8 -*-
"""
脱敏（Mask）

两阶段：
  detect(text)  -> PiiHit 列表（原文位置 + 脱敏策略 + token）
  render(text)  -> masked 文本

红线：
  - 原文永不修改，masked 结果单独落库
  - 外部 LLM / 向量化 / 导出 只使用 masked 文本
  - 订单号 / 物流号 / 买家 ID 以 token 形式保留可关联性（跨会话一致）
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field

from app.config import get_settings
from app.domain.ecom import config as domain_config

_compiled_cache: list[dict] | None = None


@dataclass
class PiiHit:
    pii_type: str
    start: int
    end: int
    matched: str
    strategy: str
    replacement: str
    token: str | None = None

    def as_dict(self) -> dict:
        return {
            "pii_type": self.pii_type,
            "start_offset": self.start,
            "end_offset": self.end,
            "strategy": self.strategy,
            "token": self.token,
        }


@dataclass
class MaskResult:
    masked_text: str
    hits: list[PiiHit] = field(default_factory=list)

    @property
    def pii_types(self) -> list[str]:
        return sorted({h.pii_type for h in self.hits})


def _patterns() -> list[dict]:
    global _compiled_cache
    if _compiled_cache is not None:
        return _compiled_cache

    compiled: list[dict] = []
    for item in domain_config.pii_patterns():
        try:
            regex = re.compile(item["regex"], re.IGNORECASE)
        except re.error:
            continue
        compiled.append({**item, "_re": regex})
    compiled.sort(key=lambda item: item.get("priority", 999))
    _compiled_cache = compiled
    return compiled


def reset_cache() -> None:
    """配置热更新后清空正则缓存（测试用）。"""
    global _compiled_cache
    _compiled_cache = None


def token_for(pii_type: str, value: str) -> str:
    """稳定 token：同一订单号在任何会话里得到同一个 token。"""
    key = get_settings().pii_hmac_key.encode("utf-8")
    digest = hmac.new(key, f"{pii_type}:{value}".encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:8].upper()


def _luhn_ok(number: str) -> bool:
    digits = [int(ch) for ch in re.sub(r"\D", "", number)]
    if len(digits) < 13:
        return False
    checksum = 0
    for idx, digit in enumerate(reversed(digits)):
        if idx % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _build_replacement(matched: str, spec: dict) -> tuple[str, str | None]:
    strategy = spec.get("strategy", "replace")
    if strategy == "tokenize":
        prefix = spec.get("token_prefix") or spec["code"].upper()
        token = token_for(spec["code"], matched)
        return f"[{prefix}:{token}]", token
    if strategy == "mask_local" and "@" in matched:
        local, domain = matched.split("@", 1)
        return f"{local[:1]}***@{domain}", None
    if strategy == "keep_last4":
        digits = re.sub(r"\D", "", matched)
        tail = digits[-4:] if len(digits) >= 4 else digits
        return f"***{tail}", None
    return spec.get("replacement") or f"[{spec['code'].upper()}]", None


def detect(text: str) -> list[PiiHit]:
    """识别 PII，返回按位置排序、互不重叠的命中列表。"""
    if not text:
        return []

    claimed: list[tuple[int, int]] = []
    hits: list[PiiHit] = []

    def overlaps(start: int, end: int) -> bool:
        return any(start < other_end and end > other_start for other_start, other_end in claimed)

    for spec in _patterns():
        regex: re.Pattern = spec["_re"]
        group = spec.get("group")
        for match in regex.finditer(text):
            if group:
                if match.group(group) is None:
                    continue
                start, end = match.span(group)
            else:
                start, end = match.span()
            if start == end or overlaps(start, end):
                continue
            matched = text[start:end]
            if spec.get("require_luhn") and not _luhn_ok(matched):
                continue
            replacement, token = _build_replacement(matched, spec)
            claimed.append((start, end))
            hits.append(
                PiiHit(
                    pii_type=spec["code"],
                    start=start,
                    end=end,
                    matched=matched,
                    strategy=spec.get("strategy", "replace"),
                    replacement=replacement,
                    token=token,
                )
            )

    hits.sort(key=lambda h: h.start)
    return hits


def render(text: str, hits: list[PiiHit]) -> str:
    if not text or not hits:
        return text or ""
    output = []
    cursor = 0
    for hit in hits:
        output.append(text[cursor:hit.start])
        output.append(hit.replacement)
        cursor = hit.end
    output.append(text[cursor:])
    return "".join(output)


def mask_text(text: str) -> MaskResult:
    """纯函数脱敏（不落库）。"""
    hits = detect(text or "")
    return MaskResult(masked_text=render(text or "", hits), hits=hits)


def persist_tokens(db, hits: list[PiiHit], store_id: str | None = None) -> int:
    """记录 token 映射（加密存储由 KMS/密钥托管承接，这里只保存不可逆哈希 + 加密占位）。"""
    from app.models.chat import PiiToken

    created = 0
    for hit in hits:
        if not hit.token:
            continue
        existing = db.query(PiiToken).filter(PiiToken.token == hit.token).first()
        if existing:
            continue
        db.add(
            PiiToken(
                token=hit.token,
                pii_type=hit.pii_type,
                encrypted_value=token_for(hit.pii_type, hit.matched),  # 仅保存派生值，不回填明文
                store_id=store_id,
            )
        )
        created += 1
    return created


def has_pii(text: str) -> bool:
    return bool(detect(text or ""))
