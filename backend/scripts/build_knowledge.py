#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从已发布金标重建知识库分块（含向量）。

用法（在 backend 目录）:
    uv run python scripts/build_knowledge.py --min-quality medium --limit 200
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.database import ensure_schema, get_session_local  # noqa: E402
from app.services.knowledge import build_chunks  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="重建知识库分块")
    parser.add_argument("--min-quality", default="medium", choices=["low", "medium", "high"])
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-embedding", action="store_true")
    args = parser.parse_args()

    ensure_schema()
    with get_session_local()() as db:
        stats = build_chunks(
            db,
            min_quality=args.min_quality,
            limit=args.limit,
            with_embedding=not args.no_embedding,
        )
        print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
