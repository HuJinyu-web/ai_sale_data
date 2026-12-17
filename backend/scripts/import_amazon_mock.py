#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 mock_data/amazon 里的 JSONL 幂等导入领域表。

用法（在 backend 目录）:
    uv run python scripts/import_amazon_mock.py --source ../mock_data/amazon --reset
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.amazon_mock import AmazonMockConnector  # noqa: E402
from app.models.database import ensure_schema, get_session_local  # noqa: E402
from app.services.amazon_import import import_from_connector  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="导入 Amazon mock 数据源到领域表")
    parser.add_argument("--source", type=str, default=str(BACKEND_DIR.parent / "mock_data" / "amazon"))
    parser.add_argument("--reset", action="store_true", help="导入前清空已有业务数据")
    args = parser.parse_args()

    ensure_schema()
    session_factory = get_session_local()
    connector = AmazonMockConnector(args.source)
    with session_factory() as db:
        stats = import_from_connector(db, connector, reset=args.reset)
        print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
