# -*- coding: utf-8 -*-
"""
数据库表结构兼容修复（针对已有 volume 的增量补列）

新库由 Base.metadata.create_all 建表；此处仅处理「旧 volume 缺少新列」的情况。
"""
from collections.abc import Iterable

from sqlalchemy import inspect, text

# materials：素材库历史字段
MATERIAL_COLUMNS: list[tuple[str, str]] = [
    ('remark', 'VARCHAR(500)'),
    ('source_material_id', 'INTEGER'),
    ('is_pre_masked', 'BOOLEAN DEFAULT FALSE'),
    ('folder_id', 'INTEGER'),
]

# sessions（Thread）
THREAD_COLUMNS: list[tuple[str, str]] = [
    ('channel', 'VARCHAR(40) DEFAULT \'amazon_message\''),
    ('store_id', 'VARCHAR(64)'),
    ('marketplace', 'VARCHAR(50) DEFAULT \'US\''),
    ('language', 'VARCHAR(10) DEFAULT \'en\''),
    ('subject', 'VARCHAR(300)'),
    ('buyer_hash', 'VARCHAR(100)'),
    ('display_name', 'VARCHAR(200)'),
    ('related_order_id', 'VARCHAR(40)'),
    ('order_status', 'VARCHAR(40)'),
    ('message_count', 'INTEGER DEFAULT 0'),
    ('status', 'VARCHAR(20) DEFAULT \'open\''),
]

# raw_chats（RawMessage）
RAW_MESSAGE_COLUMNS: list[tuple[str, str]] = [
    ('external_id', 'VARCHAR(120)'),
    ('channel', 'VARCHAR(40) DEFAULT \'amazon_message\''),
    ('thread_id', 'VARCHAR(100)'),
    ('sender_type', 'VARCHAR(20) DEFAULT \'customer\''),
    ('content_type', 'VARCHAR(20) DEFAULT \'text\''),
    ('language', 'VARCHAR(10) DEFAULT \'en\''),
    ('marketplace', 'VARCHAR(50) DEFAULT \'US\''),
    ('subject', 'VARCHAR(300)'),
    ('raw_payload', 'JSONB'),
    ('ingested_at', 'TIMESTAMP'),
]

# staging_conversations（Segment）
SEGMENT_COLUMNS: list[tuple[str, str]] = [
    ('masked_text', 'TEXT'),
    ('thread_id', 'VARCHAR(100)'),
    ('channel', 'VARCHAR(40) DEFAULT \'amazon_message\''),
    ('marketplace', 'VARCHAR(50) DEFAULT \'US\''),
    ('language', 'VARCHAR(10) DEFAULT \'en\''),
    ('order_ids', 'JSONB'),
    ('turn_count', 'INTEGER DEFAULT 0'),
    ('pii_spans', 'JSONB'),
    ('pii_count', 'INTEGER DEFAULT 0'),
    ('auto_scenario', 'VARCHAR(50)'),
    ('auto_secondary_scenarios', 'JSONB'),
    ('auto_sentiment', 'VARCHAR(20)'),
    ('auto_urgency', 'VARCHAR(20)'),
    ('auto_resolution_status', 'VARCHAR(20)'),
    ('auto_summary', 'TEXT'),
    ('auto_suggested_answer', 'TEXT'),
    ('confidence', 'DOUBLE PRECISION DEFAULT 0'),
    ('label_source', 'VARCHAR(20) DEFAULT \'rule\''),
    ('labeler_version', 'VARCHAR(40)'),
    ('human_scenario', 'VARCHAR(50)'),
    ('human_quality', 'VARCHAR(20)'),
    ('priority', 'INTEGER DEFAULT 0'),
    ('reviewer_id', 'VARCHAR(100)'),
    ('reviewer_locked_at', 'TIMESTAMP'),
]

# labeled_conversations（LabeledSegment）
LABELED_COLUMNS: list[tuple[str, str]] = [
    ('masked_text', 'TEXT'),
    ('thread_id', 'VARCHAR(100)'),
    ('channel', 'VARCHAR(40) DEFAULT \'amazon_message\''),
    ('marketplace', 'VARCHAR(50) DEFAULT \'US\''),
    ('language', 'VARCHAR(10) DEFAULT \'en\''),
    ('order_ids', 'JSONB'),
    ('scenario', 'VARCHAR(50)'),
    ('secondary_scenarios', 'JSONB'),
    ('sentiment', 'VARCHAR(20)'),
    ('urgency', 'VARCHAR(20)'),
    ('resolution_status', 'VARCHAR(20)'),
    ('quality', 'VARCHAR(20) DEFAULT \'medium\''),
    ('flags', 'JSONB'),
    ('scenario_source', 'VARCHAR(20) DEFAULT \'auto\''),
    ('confidence', 'DOUBLE PRECISION'),
    ('labeler_version', 'VARCHAR(40)'),
    ('source_segment_id', 'INTEGER'),
    ('approved_by', 'VARCHAR(100)'),
    ('approved_at', 'TIMESTAMP'),
]


def get_missing_columns(existing_columns: Iterable[str], required: list[tuple[str, str]]) -> list[tuple[str, str]]:
    existing = set(existing_columns)
    return [(name, col_type) for name, col_type in required if name not in existing]


def _ensure_columns(engine, table: str, required: list[tuple[str, str]]) -> list[str]:
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return []
    existing = [col['name'] for col in inspector.get_columns(table)]
    missing = get_missing_columns(existing, required)
    if not missing:
        return []
    added: list[str] = []
    with engine.connect() as conn:
        for column_name, column_type in missing:
            conn.execute(text(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "{column_name}" {column_type}'))
            added.append(column_name)
        conn.commit()
    return added


def ensure_legacy_material_schema(engine) -> list[str]:
    """为旧版 materials 表补齐素材字段。"""
    return _ensure_columns(engine, "materials", MATERIAL_COLUMNS)


def ensure_domain_schema(engine) -> dict[str, list[str]]:
    """为旧 volume 补齐领域新字段（sessions / raw_chats / staging / labeled）。"""
    return {
        "sessions": _ensure_columns(engine, "sessions", THREAD_COLUMNS),
        "raw_chats": _ensure_columns(engine, "raw_chats", RAW_MESSAGE_COLUMNS),
        "staging_conversations": _ensure_columns(engine, "staging_conversations", SEGMENT_COLUMNS),
        "labeled_conversations": _ensure_columns(engine, "labeled_conversations", LABELED_COLUMNS),
    }
