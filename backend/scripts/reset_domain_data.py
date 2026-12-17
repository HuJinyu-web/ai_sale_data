#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""清空业务数据（保留账号与素材库）。

用法（在 backend 目录）:
    uv run python scripts/reset_domain_data.py --yes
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
from app.services.reset import reset_domain_data  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="清空会话 / 标注 / 知识库 / 考核数据")
    parser.add_argument("--yes", action="store_true", help="确认执行")
    args = parser.parse_args()
    if not args.yes:
        print("需要 --yes 确认（该操作不可逆）")
        return

    ensure_schema()
    with get_session_local()() as db:
        deleted = reset_domain_data(db)
        print(json.dumps(deleted, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
