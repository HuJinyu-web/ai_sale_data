# -*- coding: utf-8 -*-
"""外部数据源 Connector（真实接入与离线 mock 实现同一套方法）。"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class AmazonConnector(Protocol):
    """Amazon 卖家数据源协议（对齐 SP-API 资源语义）。"""

    name: str

    def fetch_seller(self) -> dict[str, Any]:
        """卖家账户信息：seller_id / brand / marketplace / currency。"""
        ...

    def fetch_products(self) -> list[dict[str, Any]]:
        """商品主数据（Catalog Items + Fees 预估）。"""
        ...

    def fetch_buyers(self) -> list[dict[str, Any]]:
        """买家（已哈希身份）。"""
        ...

    def fetch_orders(self) -> list[dict[str, Any]]:
        """订单（Orders API）。"""
        ...

    def fetch_ad_daily(self) -> list[dict[str, Any]]:
        """广告日绩效（Advertising API 报表）。"""
        ...

    def fetch_conversations(self) -> list[dict[str, Any]]:
        """买家消息线程（Buyer-Seller Messaging），含消息列表。"""
        ...


def get_connector(name: str | None = None, **kwargs: Any) -> AmazonConnector:
    from app.config import get_settings

    resolved = (name or get_settings().amazon_connector or "mock").lower()
    if resolved == "mock":
        from .amazon_mock import AmazonMockConnector

        return AmazonMockConnector(**kwargs)
    raise ValueError(f"暂不支持的 Amazon connector: {resolved}（当前仅实现 mock）")
