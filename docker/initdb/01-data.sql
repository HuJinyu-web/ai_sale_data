-- ============================================================
-- 跨境电商家纺数据中台 · 数据库初始化
--
-- 只负责启用扩展；表结构由后端启动时的 SQLAlchemy create_all 建出，
-- 业务数据全部由 mock 工厂导入：
--   uv run python scripts/seed_amazon_mock.py
--   uv run python scripts/import_amazon_mock.py --reset
--   uv run python scripts/... （清洗/脱敏/标注）
-- ============================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- 说明：不再内置任何演示数据，避免与 mock 数据源冲突。
