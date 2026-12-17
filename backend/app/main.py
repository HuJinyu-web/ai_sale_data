# -*- coding: utf-8 -*-
"""
AiWxChat 后端主入口 - 跨境电商家纺数据中台
"""
from contextlib import asynccontextmanager
import sqlalchemy
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.models.database import get_engine, Base
# 导入所有模型以确保 create_all 建表
from app.models.chat import (
    Customer, Thread, RawMessage, Segment, LabeledSegment, Product, Order, AdDaily,
    PiiSpan, PiiToken, ReviewEvent, PipelineRun, KnowledgeChunk, KnowledgeArticle,
    Material, CustomConversation, Quiz, QuizAttempt, SenderType, Channel, Scenario, LabelStatus,
)
from app.models.user import User
from app.routers import chats, search, knowledge, export, filter, labeling, admin, custom, materials, auth, extractor, quiz
from app.services.schema_sync import ensure_legacy_material_schema

settings = get_settings()


def _seed_bootstrap_users(db) -> None:
    """首次启动时写入管理员与审核员账号（开发环境用）。"""
    from app.services.auth import create_user
    for username, password, nickname, role in [
        ("admin", "admin123", "管理员", "admin"),
        ("reviewer", "reviewer123", "审核员", "reviewer"),
        ("ops", "ops123", "运营", "reviewer"),
    ]:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            continue
        try:
            create_user(db=db, username=username, password=password, nickname=nickname, role=role)
        except Exception as exc:  # pragma: no cover - 幂等兜底
            print(f"[WARN] failed to seed user {username}: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    print("[INFO] Creating database tables...")
    try:
        engine = get_engine()
        try:
            with engine.connect() as conn:
                conn.execute(sqlalchemy.text("CREATE EXTENSION IF NOT EXISTS vector"))
                conn.commit()
                print("[INFO] pgvector extension enabled")
        except Exception as exc:
            print(f"[INFO] pgvector extension skipped: {exc}")
        Base.metadata.create_all(bind=engine)
        added_material = ensure_legacy_material_schema(engine)
        if added_material:
            print(f"[INFO] Patched legacy materials columns: {', '.join(added_material)}")
        from app.services.schema_sync import ensure_domain_schema

        patched = ensure_domain_schema(engine)
        for table, columns in patched.items():
            if columns:
                print(f"[INFO] Patched {table}: {', '.join(columns)}")

        # 引导账号（每次启动检查，幂等）
        from app.models.database import get_session_local
        db = get_session_local()()
        try:
            _seed_bootstrap_users(db)
            db.commit()
        finally:
            db.close()

        print("[INFO] Database tables ready")
    except Exception as exc:
        print(f"[WARN] Database init failed: {exc}")
        print("[INFO] Some features may not work without database")
    yield
    print("[INFO] Shutting down...")


app = FastAPI(
    title="Homeloom Data Platform API",
    description="跨境电商家纺数据中台 API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Tos-Key", "X-Total-Examples", "X-Total-Rows", "X-Total-Tags", "X-Format"],
)

app.include_router(auth.router)
app.include_router(chats.router)
app.include_router(search.router)
app.include_router(knowledge.router)
app.include_router(export.router)
app.include_router(filter.router)
app.include_router(labeling.router)
app.include_router(admin.router)
app.include_router(custom.router)
app.include_router(materials.router)
app.include_router(extractor.router)
app.include_router(quiz.router)


@app.get("/")
def root():
    return {"name": "Homeloom Data Platform API", "version": "2.0.0", "status": "running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
