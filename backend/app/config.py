# -*- coding: utf-8 -*-
"""
应用配置 - 跨境电商家纺数据中台
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用设置"""

    # 数据库配置（默认与 Docker / 线上保持一致）
    database_url: str = "postgresql://postgres:aiwxchat2024@localhost:5432/aiwxchat"

    # OpenAI 配置
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"

    # DeepSeek 配置
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"

    # 云端 Embedding API（DashScope / Ark，OpenAI 兼容接口）
    ark_api_key: str = ""
    ark_embedding_model: str = "text-embedding-v3"
    ark_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # 豆包视觉理解模型（火山方舟，素材图片信息抽取）
    ark_vision_api_key: str = ""
    ark_vision_model: str = ""
    ark_vision_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"

    # ─── 电商领域配置 ───
    ecom_brand: str = "HomeLoom Home Textiles"
    ecom_store_id: str = "A2HOMELOOMUS01"          # 卖家账户 / 店铺 ID
    ecom_marketplace_id: str = "ATVPDKIKX0DER"     # Amazon.com
    ecom_marketplace_code: str = "US"
    ecom_currency: str = "USD"
    ecom_default_language: str = "en"

    # ─── 数据源（Amazon mock 接口） ───
    amazon_connector: str = "mock"                 # mock | sp_api（预留）
    amazon_mock_source_dir: str = "../mock_data/amazon"
    amazon_sync_page_size: int = 100

    # ─── LLM 统一客户端 ───
    ecom_llm_profile: str = "deepseek"             # deepseek | openai
    ecom_llm_model: str = ""                       # 留空则用 profile 默认模型
    ecom_use_llm_labeling: bool = True             # 关闭后只用规则层（离线可跑）
    ecom_llm_cache_dir: str = "../mock_data/cache"
    ecom_offline: bool = False                     # True 时 LLM 只读缓存

    # ─── 脱敏配置 ───
    pii_hmac_key: str = "homeloom-pii-dev-key-change-in-production"

    # ─── 流水线配置 ───
    pipeline_idle_gap_seconds: int = 21600        # 线程切段空闲间隔（6 小时）
    pipeline_max_turns: int = 8                    # 单段最多轮次
    pipeline_min_content_length: int = 24          # 单段最低字符数
    pipeline_confident_threshold: float = 0.85     # 高置信可直接批量通过
    pipeline_low_confident_threshold: float = 0.50  # 低于此值进入高优先人工队列

    # 火山引擎 OSS (TOS) 配置
    tos_access_key: str = ""
    tos_secret_key: str = ""
    tos_endpoint: str = ""
    tos_region: str = "cn-beijing"
    tos_bucket: str = ""
    tos_path_prefix: str = ""

    # RAG 检索配置
    rag_article_similarity_threshold: float = 0.55
    rag_chunk_similarity_threshold: float = 0.40
    rag_llm_max_tokens: int = 1500
    rag_context_max_chars: int = 6000

    # 知识库构建配置
    chunk_time_window_seconds: int = 1800
    chunk_min_messages: int = 3
    chunk_max_messages: int = 30
    chunk_min_content_length: int = 80
    chunk_min_quality_score: float = 0.4

    # JWT 认证配置
    jwt_secret_key: str = "homeloom-dev-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    refresh_token_expire_days: int = 7

    # 服务配置
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = True
    app_env: str = "dev"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
