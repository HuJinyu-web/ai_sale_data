# -*- coding: utf-8 -*-
"""
领域数据模型 - 跨境电商家纺数据中台

表名沿用既有 schema（sessions / raw_chats / contacts / staging_conversations /
labeled_conversations），字段语义已切换为亚马逊多渠道会话语义。
"""
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    BigInteger,
    JSON,
    String,
    Text,
    UniqueConstraint,
)

from .database import Base

try:  # PostgreSQL 优先
    from sqlalchemy.dialects.postgresql import JSONB
    from pgvector.sqlalchemy import Vector

    HAS_PGVECTOR = True
except ImportError:  # SQLite 兜底
    JSONB = JSON
    Vector = None
    HAS_PGVECTOR = False

JSONType = JSONB if HAS_PGVECTOR else JSON


class LabelStatus(str, Enum):
    """审核状态"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    MODIFIED = "modified"


class Channel:
    """会话渠道"""
    AMAZON_MESSAGE = "amazon_message"
    AMAZON_REVIEW = "amazon_review"
    RETURN_REQUEST = "return_request"
    SYSTEM = "system"


class SenderType:
    """发送方"""
    CUSTOMER = "customer"
    AGENT = "agent"
    SYSTEM = "system"
    BOT = "bot"


class ContentType:
    """消息内容类型"""
    TEXT = "text"
    IMAGE = "image"
    REVIEW = "review"
    SYSTEM = "system"
    FILE = "file"


class Scenario:
    """
    场景分类常量（以 domain/ecom/taxonomy.yml 为准，此处仅提供代码侧常量）。
    """
    PRODUCT_CONSULT = "product_consult"
    ORDER_TRACKING = "order_tracking"
    RETURN_REFUND = "return_refund"
    QUALITY_ISSUE = "quality_issue"
    PRICING_PROMO = "pricing_promo"
    ORDER_CHANGE = "order_change"
    PAYMENT_TAX = "payment_tax"
    STOCK_AVAILABILITY = "stock_availability"
    COMPLAINT_REVIEW = "complaint_review"
    COMPLIANCE_CERT = "compliance_cert"
    OTHER = "other"
    SPAM = "spam"
    SYSTEM = "system"

    ALL = (
        PRODUCT_CONSULT, ORDER_TRACKING, RETURN_REFUND, QUALITY_ISSUE, PRICING_PROMO,
        ORDER_CHANGE, PAYMENT_TAX, STOCK_AVAILABILITY, COMPLAINT_REVIEW, COMPLIANCE_CERT,
        OTHER, SPAM, SYSTEM,
    )


class Customer(Base):
    """买家（脱敏身份，对应原 contacts 表）"""
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    buyer_hash = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(200))                 # 例如 "Buyer A1B2"（已脱敏）
    buyer_name_masked = Column(String(200))
    marketplace = Column(String(50), default="US")
    country = Column(String(10))
    locale = Column(String(20), default="en_US")
    store_id = Column(String(64), index=True)
    message_count = Column(Integer, default=0)
    first_seen_at = Column(DateTime)
    last_seen_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Thread(Base):
    """会话线程（对应原 sessions 表）"""
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    thread_id = Column(String(100), unique=True, nullable=False, index=True)
    channel = Column(String(40), default=Channel.AMAZON_MESSAGE, index=True)
    store_id = Column(String(64), index=True)
    marketplace = Column(String(50), default="US", index=True)
    language = Column(String(10), default="en")
    subject = Column(String(300))
    buyer_hash = Column(String(100), index=True)
    display_name = Column(String(200))
    related_order_id = Column(String(40), index=True)
    order_status = Column(String(40))
    last_message = Column(Text)
    last_time = Column(BigInteger)
    message_count = Column(Integer, default=0)
    status = Column(String(20), default="open", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('idx_thread_last_time', 'last_time'),
        Index('idx_thread_channel_marketplace', 'channel', 'marketplace'),
    )


class RawMessage(Base):
    """原始消息（不可变，对应原 raw_chats 表）"""
    __tablename__ = "raw_chats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    external_id = Column(String(120), index=True)          # 渠道内消息 ID
    channel = Column(String(40), default=Channel.AMAZON_MESSAGE, index=True)
    thread_id = Column(String(100), nullable=False, index=True)
    sender_type = Column(String(20), default=SenderType.CUSTOMER, index=True)
    sender_name = Column(String(200))
    content = Column(Text)                                  # 原文，不可修改
    content_type = Column(String(20), default=ContentType.TEXT)
    language = Column(String(10), default="en")
    marketplace = Column(String(50), default="US")
    subject = Column(String(300))
    timestamp = Column(BigInteger, nullable=False, index=True)   # UTC 秒
    raw_payload = Column(JSONType)
    ingested_at = Column(DateTime, default=datetime.utcnow)

    # 处理状态（保留原有审核字段语义）
    status = Column(String(20), default='pending', index=True)
    clean_content = Column(Text)
    auto_category = Column(String(50))                      # 预标注场景
    auto_flags = Column(JSONType)
    reviewed_by = Column(String(100))
    reviewed_at = Column(DateTime)

    __table_args__ = (
        UniqueConstraint('channel', 'external_id', name='uq_raw_message_external'),
        Index('idx_message_thread_timestamp', 'thread_id', 'timestamp'),
        Index('idx_message_status_thread', 'status', 'thread_id'),
    )


class Segment(Base):
    """
    清洗切段后的审核单元（对应原 staging_conversations 表）
    """
    __tablename__ = "staging_conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    original_text = Column(Text, nullable=False)      # 原文（仅内部审计，不参与 LLM/导出）
    masked_text = Column(Text)                        # 脱敏后可对外文本
    conversation_json = Column(JSONType)              # [{role: user|agent, content, msg_id, timestamp}]

    thread_id = Column(String(100), nullable=False, index=True)
    channel = Column(String(40), default=Channel.AMAZON_MESSAGE, index=True)
    marketplace = Column(String(50), default="US", index=True)
    language = Column(String(10), default="en", index=True)
    order_ids = Column(JSONType)                      # 关联订单 token 列表
    source_message_ids = Column(JSONType)
    start_time = Column(BigInteger, index=True)
    end_time = Column(BigInteger)
    turn_count = Column(Integer, default=0)

    # 脱敏结果
    pii_spans = Column(JSONType)
    pii_count = Column(Integer, default=0)

    # 机器标注
    auto_scenario = Column(String(50), index=True)
    auto_secondary_scenarios = Column(JSONType)
    auto_sentiment = Column(String(20))
    auto_urgency = Column(String(20))
    auto_resolution_status = Column(String(20))
    auto_quality_score = Column(Float)
    auto_summary = Column(Text)
    auto_suggested_answer = Column(Text)
    auto_flags = Column(JSONType)
    confidence = Column(Float, default=0.0, index=True)
    label_source = Column(String(20), default="rule")     # rule|memory|llm|human
    labeler_version = Column(String(40))

    # 人工审核
    human_scenario = Column(String(50), index=True)
    human_quality = Column(String(20))                    # high|medium|low
    human_notes = Column(Text)
    modified_masked_text = Column(Text)

    # 队列与状态
    priority = Column(Integer, default=0, index=True)
    status = Column(String(20), default=LabelStatus.PENDING.value, index=True)
    reviewer_id = Column(String(100))
    reviewer_locked_at = Column(DateTime)
    reviewed_by = Column(String(100))
    reviewed_at = Column(DateTime)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('idx_segment_status_priority', 'status', 'priority'),
        Index('idx_segment_thread_window', 'thread_id', 'start_time', 'end_time'),
        Index('idx_segment_scenario_status', 'auto_scenario', 'status'),
    )


class LabeledSegment(Base):
    """审核通过的金标数据（对应原 labeled_conversations 表）"""
    __tablename__ = "labeled_conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    masked_text = Column(Text, nullable=False)
    conversation_json = Column(JSONType)
    thread_id = Column(String(100), index=True)
    channel = Column(String(40), default=Channel.AMAZON_MESSAGE)
    marketplace = Column(String(50), default="US", index=True)
    language = Column(String(10), default="en", index=True)
    order_ids = Column(JSONType)
    source_message_ids = Column(JSONType)
    start_time = Column(BigInteger)
    end_time = Column(BigInteger)

    scenario = Column(String(50), index=True)
    secondary_scenarios = Column(JSONType)
    sentiment = Column(String(20))
    urgency = Column(String(20))
    resolution_status = Column(String(20))
    auto_quality_score = Column(Float)
    quality = Column(String(20), default="medium", index=True)     # 人工质量评级
    flags = Column(JSONType)

    scenario_source = Column(String(20), default="auto")
    confidence = Column(Float)
    labeler_version = Column(String(40))

    source_segment_id = Column(Integer, index=True)
    status = Column(String(20), default=LabelStatus.APPROVED.value, index=True)
    approved_by = Column(String(100))
    approved_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index('idx_labeled_status_scenario', 'status', 'scenario'),
        Index('idx_labeled_quality', 'quality'),
    )


class Product(Base):
    """SKU 主数据（用于会话关联与运营考核计算题）"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sku = Column(String(50), unique=True, nullable=False, index=True)
    asin = Column(String(20), index=True)
    title = Column(String(300), nullable=False)
    category = Column(String(50), index=True)
    marketplace = Column(String(50), default="US")
    currency = Column(String(10), default="USD")
    price = Column(Float, default=0.0)
    cost = Column(Float, default=0.0)               # 到岸成本（含头程）
    referral_rate = Column(Float, default=0.15)     # 平台佣金率
    fba_fee = Column(Float, default=0.0)
    return_rate = Column(Float, default=0.05)
    gross_margin = Column(Float)
    breakeven_acos = Column(Float)
    stock_qty = Column(Integer, default=0)
    launch_date = Column(Date)
    created_at = Column(DateTime, default=datetime.utcnow)


class Order(Base):
    """订单（mock 数据，用于会话关联与考核）"""
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String(40), unique=True, nullable=False, index=True)
    marketplace = Column(String(50), default="US")
    buyer_hash = Column(String(100), index=True)
    sku = Column(String(50), index=True)
    asin = Column(String(20))
    qty = Column(Integer, default=1)
    item_price = Column(Float, default=0.0)
    amount_usd = Column(Float, default=0.0)
    status = Column(String(30), default="shipped", index=True)   # pending|shipped|delivered|returned|refunded
    is_return = Column(Boolean, default=False, index=True)
    ordered_at = Column(DateTime, index=True)
    shipped_at = Column(DateTime)
    delivered_at = Column(DateTime)
    carrier = Column(String(40))
    tracking_no = Column(String(60))
    refund_amount = Column(Float, default=0.0)
    refund_reason = Column(String(200))
    created_at = Column(DateTime, default=datetime.utcnow)


class AdDaily(Base):
    """广告日表（mock 数据，用于广告投放考核）"""
    __tablename__ = "ad_daily"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stat_date = Column(Date, nullable=False, index=True)
    campaign = Column(String(120), nullable=False, index=True)
    ad_type = Column(String(10), default="SP")        # SP|SB|SD
    targeting = Column(String(120))                   # 关键词 / ASIN / 受众
    match_type = Column(String(20))                   # broad|phrase|exact|auto|none
    impressions = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    spend = Column(Float, default=0.0)
    ad_sales = Column(Float, default=0.0)
    ad_orders = Column(Integer, default=0)
    units = Column(Integer, default=0)

    ctr = Column(Float, default=0.0)
    cpc = Column(Float, default=0.0)
    acos = Column(Float, default=0.0)
    roas = Column(Float, default=0.0)

    __table_args__ = (
        UniqueConstraint('stat_date', 'campaign', 'ad_type', 'targeting', 'match_type',
                         name='uq_ad_daily_row'),
    )


class PiiSpan(Base):
    """脱敏命中记录"""
    __tablename__ = "pii_spans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    segment_id = Column(Integer, index=True)
    message_id = Column(Integer, index=True)
    pii_type = Column(String(40), index=True)
    start_offset = Column(Integer, default=0)
    end_offset = Column(Integer, default=0)
    strategy = Column(String(20))
    token = Column(String(120))
    created_at = Column(DateTime, default=datetime.utcnow)


class PiiToken(Base):
    """token 映射表（加密存储，跨会话一致）"""
    __tablename__ = "pii_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    token = Column(String(120), unique=True, nullable=False, index=True)
    pii_type = Column(String(40), index=True)
    encrypted_value = Column(Text)
    store_id = Column(String(64))
    created_at = Column(DateTime, default=datetime.utcnow)


class ReviewEvent(Base):
    """审核动作流水（append-only）"""
    __tablename__ = "review_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    segment_id = Column(Integer, nullable=False, index=True)
    labeled_segment_id = Column(Integer, index=True)
    action = Column(String(30), nullable=False, index=True)   # approve|reject|modify|batch_approve
    reviewer_id = Column(String(100))
    before_json = Column(JSONType)
    after_json = Column(JSONType)
    reason = Column(String(300))
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class PipelineRun(Base):
    """流水线运行记录"""
    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stage = Column(String(40), nullable=False, index=True)    # sync|clean|mask|classify|publish|eval
    status = Column(String(20), default="running", index=True)  # running|success|failed
    params_json = Column(JSONType)
    stats_json = Column(JSONType)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime)
    error = Column(Text)


class KnowledgeChunk(Base):
    """知识库分块（仅存放脱敏后内容）"""
    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    topic_summary = Column(Text)
    content_block = Column(Text, nullable=False)
    embedding = Column(Vector(1024) if HAS_PGVECTOR else Text)
    source_ids = Column(JSONType)
    thread_id = Column(String(100), index=True)
    segment_id = Column(Integer, index=True)
    scenario = Column(String(50), index=True)
    language = Column(String(10), default="en")
    marketplace = Column(String(50), default="US")
    start_time = Column(BigInteger)
    end_time = Column(BigInteger)
    keywords = Column(JSONType)
    entities = Column(JSONType)
    chunk_type = Column(String(50))
    is_dirty = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class KnowledgeArticle(Base):
    """结构化知识条目"""
    __tablename__ = "knowledge_articles"

    id = Column(Integer, primary_key=True, autoincrement=True)

    scene = Column(Text, nullable=False)
    scenario = Column(String(50), index=True)
    language = Column(String(10), default="en")
    marketplace = Column(String(50), default="US")
    customer_says = Column(Text)
    recommended_response = Column(Text)
    key_points = Column(JSONType)

    embedding = Column(Vector(1024) if HAS_PGVECTOR else Text)

    source_chunk_id = Column(Integer)
    source_segment_id = Column(Integer)
    source_thread_id = Column(String(100))
    source_type = Column(String(20), default='chat')

    confidence = Column(Float, default=0.0)
    is_verified = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('idx_article_scenario', 'scenario'),
        Index('idx_article_verified', 'is_verified'),
    )


class CustomConversation(Base):
    """手工补充的高质量样本"""
    __tablename__ = "custom_conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    conversation_json = Column(JSONType, nullable=False)
    scenario = Column(String(50), default='product_consult', index=True)
    quality = Column(String(20), default='high')
    system_prompt = Column(Text)
    title = Column(String(200))
    description = Column(Text)
    tags = Column(JSONType)

    source = Column(String(100))
    created_by = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True, index=True)

    __table_args__ = (
        Index('idx_custom_scenario_active', 'scenario', 'is_active'),
    )


class Material(Base):
    """素材库（产品图 / Listing 素材 / 合规认证 / 物流截图）"""
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(200), nullable=False)
    stored_name = Column(String(200), nullable=False)
    file_size = Column(BigInteger, default=0)
    file_type = Column(String(100), default="application/octet-stream")
    category = Column(String(50), nullable=False, index=True)   # product_image|listing|compliance_cert|logistics_screenshot
    title = Column(String(200))
    description = Column(Text)
    remark = Column(String(500))
    tags = Column(JSONType, default=[])
    uploaded_by = Column(String(100), default="admin")
    download_count = Column(Integer, default=0)
    oss_key = Column(String(500))
    source_material_id = Column(Integer, nullable=True)
    is_pre_masked = Column(Boolean, default=False)
    folder_id = Column(Integer, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('idx_material_category', 'category'),
        Index('idx_material_folder', 'folder_id', 'category'),
    )


class Quiz(Base):
    """运营考核试卷（混合题型：choice / calc / case）"""
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    domain = Column(String(50), default='mixed', index=True)   # profit|ads|listing_ops|inventory|compliance|case_diagnosis|mixed
    questions_json = Column(JSONType, nullable=False)
    question_count = Column(Integer, default=10)
    difficulty_mix = Column(JSONType)
    status = Column(String(20), default='generated', index=True)
    generated_by = Column(String(40), default='llm')            # llm|bank
    created_at = Column(DateTime, default=datetime.utcnow)


class QuizAttempt(Base):
    """考核作答记录"""
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    quiz_id = Column(Integer, nullable=False, index=True)
    user_answers_json = Column(JSONType)
    ai_evaluation_json = Column(JSONType)
    auto_score = Column(Float)          # 客观题自动判分（百分制）
    ai_total_score = Column(Float)      # 含案例题的 AI 综合分
    human_score = Column(Float)
    human_feedback = Column(Text)
    status = Column(String(20), default='answering', index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    submitted_at = Column(DateTime)
    graded_at = Column(DateTime)
