#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对 mock ground truth 计算分类 / 脱敏评测（与 seed 同 seed 即可复现）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.database import ensure_schema, get_session_local  # noqa: E402
from app.services.pipeline.evaluate import run_evaluation  # noqa: E402


def main() -> None:
    ensure_schema()
    session_factory = get_session_local()
    with session_factory() as db:
        report = run_evaluation(db)
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
