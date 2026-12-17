#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""跑通流水线：清洗脱敏 → 机器标注 → 评测。

用法（在 backend 目录）:
    uv run python scripts/run_pipeline.py --stage clean
    uv run python scripts/run_pipeline.py --stage classify --no-llm
    uv run python scripts/run_pipeline.py --stage all --with-llm
    uv run python scripts/run_pipeline.py --stage eval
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
from app.services.pipeline import evaluate as eval_svc  # noqa: E402
from app.services.pipeline import orchestrator  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="运行数据流水线")
    parser.add_argument("--stage", default="all", choices=["clean", "classify", "all", "eval"])
    parser.add_argument("--with-llm", action="store_true", help="机器标注启用 LLM 层")
    parser.add_argument("--no-llm", action="store_true", help="只用规则层")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--thread-id", type=str, default=None)
    args = parser.parse_args()

    use_llm = True if args.with_llm else (False if args.no_llm else None)

    ensure_schema()
    with get_session_local()() as db:
        if args.stage == "clean":
            result = orchestrator.run_clean_and_mask(db, thread_id=args.thread_id, limit=args.limit)
        elif args.stage == "classify":
            result = orchestrator.run_classify(db, use_llm=use_llm, limit=args.limit)
        elif args.stage == "eval":
            result = eval_svc.run_evaluation(db)
        else:
            clean_stats = orchestrator.run_clean_and_mask(db, thread_id=args.thread_id, limit=args.limit)
            classify_stats = orchestrator.run_classify(db, use_llm=use_llm, limit=args.limit)
            result = {"clean": clean_stats, "classify": classify_stats}
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
