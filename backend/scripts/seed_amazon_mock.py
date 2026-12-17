#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 Amazon 卖家后台 mock 数据源（确定性，可重放）。

用法（在 backend 目录）:
    uv run python scripts/seed_amazon_mock.py --seed 20261217 --days 90 --threads 300
    产出文件: ../mock_data/amazon/{seller.json, products.jsonl, buyers.jsonl, orders.jsonl,
                                    ad_daily.jsonl, conversations.jsonl, _stats.json}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.mock.conversations import generate_conversations  # noqa: E402
from app.services.mock.master import build_master  # noqa: E402

DEFAULT_START = date(2026, 9, 18)


def _write_jsonl(path: Path, rows: list[dict]) -> str:
    lines = [json.dumps(row, ensure_ascii=False) for row in rows]
    content = "\n".join(lines) + ("\n" if lines else "")
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _write_json(path: Path, obj) -> str:
    content = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 Amazon 卖家后台 mock 数据源")
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--start", type=str, default=DEFAULT_START.isoformat())
    parser.add_argument("--threads", type=int, default=300)
    parser.add_argument(
        "--out",
        type=str,
        default=str(BACKEND_DIR.parent / "mock_data" / "amazon"),
    )
    args = parser.parse_args()

    start = date.fromisoformat(args.start)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    master = build_master(args.seed, start, args.days)
    conversations = generate_conversations(args.seed, start, args.days, master, thread_count=args.threads)

    hash_records: dict[str, str] = {}
    hash_records["seller.json"] = _write_json(out_dir / "seller.json", master["seller"])
    hash_records["products.jsonl"] = _write_jsonl(out_dir / "products.jsonl", master["products"])
    hash_records["buyers.jsonl"] = _write_jsonl(out_dir / "buyers.jsonl", master["buyers"])
    hash_records["orders.jsonl"] = _write_jsonl(out_dir / "orders.jsonl", master["orders"])
    hash_records["ad_daily.jsonl"] = _write_jsonl(out_dir / "ad_daily.jsonl", master["ad_daily"])
    hash_records["conversations.jsonl"] = _write_jsonl(out_dir / "conversations.jsonl", conversations["threads"])

    threads = conversations["threads"]
    all_messages = [m for t in threads for m in t["messages"]]
    stats = {
        "seed": args.seed,
        "start": args.start,
        "days": args.days,
        "threads": len(threads),
        "messages": len(all_messages),
        "products": len(master["products"]),
        "buyers": len(master["buyers"]),
        "orders": len(master["orders"]),
        "ad_daily": len(master["ad_daily"]),
        "scenarios": {},
        "hashes": hash_records,
        "output": str(out_dir),
    }
    scenario_weights = dict(
        [(c, w) for c, w in [
            ("order_tracking", 26), ("return_refund", 18), ("quality_issue", 14),
            ("product_consult", 14), ("complaint_review", 7), ("pricing_promo", 6),
            ("order_change", 5), ("stock_availability", 4), ("payment_tax", 3), ("compliance_cert", 3),
        ]]
    )
    stats["scenarios"] = scenario_weights
    hash_records["_stats.json"] = _write_json(out_dir / "_stats.json", stats)

    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
