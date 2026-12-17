# -*- coding: utf-8 -*-
"""
清洗（Clean）

职责：
1. 渠道结构剥离：Amazon 平台模板页脚、邮件引用链、签名档
2. 文本归一化：Unicode NFKC、去零宽字符、压缩空白、HTML 实体反转义
3. 噪声判定：自动回复 / 纯确认 / 纯表情 / 纯附件占位（原文保留，只是不进入训练数据）
4. 订单号 / 物流单号抽取（必须在脱敏之前，用于关联与 token 化）
5. 线程切段：按空闲间隔 + 最大轮次切成对话块（Segment）
"""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.config import get_settings
from app.domain.ecom import config as domain_config

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)
_ORDER_ID_RE = re.compile(r"(?<!\d)(\d{3}-\d{7}-\d{7})(?!\d)")
_TRACKING_RE = re.compile(r"(?<![A-Za-z0-9])(1Z[0-9A-Z]{16}|TBA\d{10,14}|\d{20,22})(?![A-Za-z0-9])")


@dataclass
class CleanResult:
    text: str
    dropped: bool = False
    drop_reason: str | None = None
    is_system: bool = False


@dataclass
class RefExtract:
    order_ids: list[str] = field(default_factory=list)
    tracking_nos: list[str] = field(default_factory=list)


def _compiled(patterns: Iterable[str]) -> list[re.Pattern]:
    out: list[re.Pattern] = []
    for p in patterns or []:
        try:
            out.append(re.compile(p, re.IGNORECASE))
        except re.error:
            continue
    return out


def normalize(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def strip_structure(text: str) -> str:
    """剥离引用链、签名档、平台页脚。"""
    cfg = domain_config.noise_patterns()
    quote_prefixes = tuple(cfg.get("quote_line_prefixes") or ())
    cut_markers = _compiled(
        list(cfg.get("quote_block_markers") or [])
        + list(cfg.get("signature_markers") or [])
        + list(cfg.get("platform_footers") or [])
    )

    kept: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if any(regex.match(stripped) for regex in cut_markers):
            break  # 命中原引用/签名/页脚起始 → 其后全部丢弃
        if quote_prefixes and stripped.startswith(quote_prefixes):
            continue
        kept.append(stripped)
    return "\n".join(kept).strip()


def is_auto_reply(text: str) -> bool:
    cfg = domain_config.noise_patterns()
    lowered = (text or "").lower()
    return any(marker in lowered for marker in (cfg.get("auto_reply_markers") or []))


def clean_body(content: str, content_type: str = "text") -> CleanResult:
    """清洗单条消息正文。"""
    if content_type in ("system", "review") and content_type == "system":
        return CleanResult(text=normalize(content), dropped=True, drop_reason="system_message", is_system=True)

    text = strip_structure(normalize(content))

    if not text:
        return CleanResult(text="", dropped=True, drop_reason="empty_after_strip")

    if is_auto_reply(text):
        return CleanResult(text=text, dropped=True, drop_reason="auto_reply", is_system=True)

    cfg = domain_config.noise_patterns()
    min_length = int(cfg.get("min_length") or 12)
    drop_patterns = _compiled(cfg.get("drop_patterns") or [])
    if any(regex.match(text) for regex in drop_patterns):
        return CleanResult(text=text, dropped=True, drop_reason="noise_pattern")
    if len(text) < min_length and not _ORDER_ID_RE.search(text):
        return CleanResult(text=text, dropped=True, drop_reason="too_short")

    return CleanResult(text=text)


def extract_refs(text: str) -> RefExtract:
    order_ids = list(dict.fromkeys(_ORDER_ID_RE.findall(text or "")))
    tracking = list(dict.fromkeys(_TRACKING_RE.findall(text or "")))
    return RefExtract(order_ids=order_ids, tracking_nos=tracking)


def detect_language(text: str) -> str:
    """单站点英文场景，仅做轻量兜底（防止混入其他语言时整体判错）。"""
    default = get_settings().ecom_default_language
    if not text:
        return default
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    cyrillic = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    if cjk > max(4, len(text) * 0.15):
        return "zh"
    if cyrillic > max(4, len(text) * 0.15):
        return "ru"
    return default


@dataclass
class MessageView:
    id: int
    sender_type: str
    content: str
    timestamp: int
    content_type: str = "text"


def build_segments(
    messages: list[MessageView],
    *,
    idle_gap_seconds: int | None = None,
    max_turns: int | None = None,
) -> list[list[MessageView]]:
    """
    按空闲间隔 + 最大轮次切段，并合并同角色连续消息（由调用方按返回顺序处理）。

    返回：对话块列表，每块是按时间升序的消息列表。
    """
    settings = get_settings()
    gap = idle_gap_seconds if idle_gap_seconds is not None else settings.pipeline_idle_gap_seconds
    limit = max_turns if max_turns is not None else settings.pipeline_max_turns

    blocks: list[list[MessageView]] = []
    current: list[MessageView] = []
    last_ts: int | None = None

    for msg in sorted(messages, key=lambda m: (m.timestamp, m.id)):
        if current and last_ts is not None and (msg.timestamp - last_ts) > gap:
            blocks.append(current)
            current = []
        current.append(msg)
        last_ts = msg.timestamp
        if len(current) >= limit * 2:  # 每轮约 2 条消息
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def merge_same_role(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """合并同一角色连续发言。"""
    merged: list[dict[str, Any]] = []
    for turn in turns:
        content = (turn.get("content") or "").strip()
        if not content:
            continue
        if merged and merged[-1]["role"] == turn["role"]:
            merged[-1]["content"] = f"{merged[-1]['content']}\n{content}"
            merged[-1]["msg_ids"].append(turn.get("msg_id"))
        else:
            merged.append(
                {
                    "role": turn["role"],
                    "content": content,
                    "msg_ids": [turn.get("msg_id")],
                    "timestamp": turn.get("timestamp"),
                }
            )
    return merged
