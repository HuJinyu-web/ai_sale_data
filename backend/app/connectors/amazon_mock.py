# -*- coding: utf-8 -*-
"""Amazon Mock Connector：从 mock_data/amazon 的 JSONL 读取（离线可复现）。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator


class AmazonMockConnector:
    name = "mock"

    def __init__(self, source_dir: str | Path | None = None):
        if source_dir is None:
            from app.config import get_settings

            settings = get_settings()
            base = Path(settings.amazon_mock_source_dir)
            if not base.is_absolute():
                base = (Path(__file__).resolve().parents[3] / base).resolve()
            source_dir = base
        self.source_dir = Path(source_dir)

    # ── 基础读取 ──
    def _iter(self, filename: str) -> Iterator[dict[str, Any]]:
        path = self.source_dir / filename
        if not path.exists():
            return
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def _json(self, filename: str) -> dict[str, Any]:
        path = self.source_dir / filename
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    # ── 协议实现 ──
    def fetch_seller(self) -> dict[str, Any]:
        return self._json("seller.json")

    def fetch_products(self) -> list[dict[str, Any]]:
        return list(self._iter("products.jsonl"))

    def fetch_buyers(self) -> list[dict[str, Any]]:
        return list(self._iter("buyers.jsonl"))

    def fetch_orders(self) -> list[dict[str, Any]]:
        return list(self._iter("orders.jsonl"))

    def fetch_ad_daily(self) -> list[dict[str, Any]]:
        return list(self._iter("ad_daily.jsonl"))

    def fetch_conversations(self) -> list[dict[str, Any]]:
        return list(self._iter("conversations.jsonl"))

    def stats(self) -> dict[str, Any]:
        return self._json("_stats.json")
