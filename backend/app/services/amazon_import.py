# -*- coding: utf-8 -*-
"""
Amazon 数据导入（幂等）

把 Connector 拉到的数据写入领域表：
  products / orders / ad_daily / contacts(Customer) / sessions(Thread) / raw_chats(RawMessage)

幂等键：
  products.sku / orders.order_id / contacts.buyer_hash /
  sessions.thread_id / raw_chats(channel, external_id) / ad_daily 复合键
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session as DBSession

from app.models.chat import (
    AdDaily,
    Channel,
    Customer,
    Order,
    PipelineRun,
    Product,
    RawMessage,
    Thread,
)

CHANNEL_MAP = {
    "amazon_message": Channel.AMAZON_MESSAGE,
    "return_request": Channel.RETURN_REQUEST,
    "amazon_review": Channel.AMAZON_REVIEW,
}


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def import_products(db: DBSession, rows: list[dict[str, Any]]) -> int:
    count = 0
    for row in rows:
        product = db.query(Product).filter(Product.sku == row["sku"]).first()
        if product is None:
            product = Product(sku=row["sku"])
            db.add(product)
        product.asin = row.get("asin")
        product.title = row.get("title", row["sku"])
        product.category = row.get("category")
        product.marketplace = row.get("marketplace", "US")
        product.currency = row.get("currency", "USD")
        product.price = float(row.get("price") or 0)
        product.cost = float(row.get("cost") or 0)
        product.referral_rate = float(row.get("referral_rate") or 0.15)
        product.fba_fee = float(row.get("fba_fee") or 0)
        product.return_rate = float(row.get("return_rate") or 0.0)
        product.gross_margin = row.get("gross_margin")
        product.breakeven_acos = row.get("breakeven_acos")
        product.stock_qty = int(row.get("stock_qty") or 0)
        product.launch_date = _parse_date(row.get("launch_date"))
        count += 1
    db.commit()
    return count


def import_buyers(db: DBSession, rows: list[dict[str, Any]], store_id: str | None = None) -> int:
    count = 0
    for row in rows:
        buyer_hash = row["buyer_hash"]
        customer = db.query(Customer).filter(Customer.buyer_hash == buyer_hash).first()
        if customer is None:
            customer = Customer(buyer_hash=buyer_hash)
            db.add(customer)
        customer.display_name = row.get("display_name") or buyer_hash
        customer.buyer_name_masked = row.get("display_name") or buyer_hash
        customer.marketplace = row.get("marketplace", "US")
        customer.country = row.get("country", "US")
        customer.locale = row.get("locale", "en_US")
        customer.store_id = store_id
        count += 1
    db.commit()
    return count


def import_orders(db: DBSession, rows: list[dict[str, Any]]) -> int:
    count = 0
    for row in rows:
        order = db.query(Order).filter(Order.order_id == row["order_id"]).first()
        if order is None:
            order = Order(order_id=row["order_id"])
            db.add(order)
        order.marketplace = row.get("marketplace", "US")
        order.buyer_hash = row.get("buyer_hash")
        order.sku = row.get("sku")
        order.asin = row.get("asin")
        order.qty = int(row.get("qty") or 1)
        order.item_price = float(row.get("item_price") or 0)
        order.amount_usd = float(row.get("amount_usd") or 0)
        order.status = row.get("status", "shipped")
        order.is_return = bool(row.get("is_return"))
        order.ordered_at = _parse_dt(row.get("ordered_at"))
        order.shipped_at = _parse_dt(row.get("shipped_at"))
        order.delivered_at = _parse_dt(row.get("delivered_at"))
        order.carrier = row.get("carrier")
        order.tracking_no = row.get("tracking_no")
        order.refund_amount = float(row.get("refund_amount") or 0)
        order.refund_reason = row.get("refund_reason")
        count += 1
    db.commit()
    return count


def import_ad_daily(db: DBSession, rows: list[dict[str, Any]]) -> int:
    count = 0
    for row in rows:
        stat_date = _parse_date(row["stat_date"])
        existing = (
            db.query(AdDaily)
            .filter(
                AdDaily.stat_date == stat_date,
                AdDaily.campaign == row["campaign"],
                AdDaily.ad_type == row.get("ad_type", "SP"),
                AdDaily.targeting == row.get("targeting"),
                AdDaily.match_type == row.get("match_type"),
            )
            .first()
        )
        if existing is None:
            existing = AdDaily(
                stat_date=stat_date,
                campaign=row["campaign"],
                ad_type=row.get("ad_type", "SP"),
                targeting=row.get("targeting"),
                match_type=row.get("match_type"),
            )
            db.add(existing)
        existing.impressions = int(row.get("impressions") or 0)
        existing.clicks = int(row.get("clicks") or 0)
        existing.spend = float(row.get("spend") or 0)
        existing.ad_sales = float(row.get("ad_sales") or 0)
        existing.ad_orders = int(row.get("ad_orders") or 0)
        existing.units = int(row.get("units") or 0)
        existing.ctr = float(row.get("ctr") or 0)
        existing.cpc = float(row.get("cpc") or 0)
        existing.acos = float(row.get("acos") or 0)
        existing.roas = float(row.get("roas") or 0)
        count += 1
    db.commit()
    return count


def import_conversations(db: DBSession, threads: list[dict[str, Any]], store_id: str | None = None) -> dict[str, int]:
    thread_count = 0
    message_count = 0
    new_messages = 0

    for payload in threads:
        thread_id = payload["thread_id"]
        channel = CHANNEL_MAP.get(payload.get("channel", "amazon_message"), Channel.AMAZON_MESSAGE)
        buyer_hash = payload.get("buyer_hash")

        thread = db.query(Thread).filter(Thread.thread_id == thread_id).first()
        if thread is None:
            thread = Thread(thread_id=thread_id)
            db.add(thread)
        thread.channel = channel
        thread.store_id = store_id
        thread.marketplace = payload.get("marketplace", "US")
        thread.language = payload.get("language", "en")
        thread.subject = payload.get("subject")
        thread.buyer_hash = buyer_hash
        thread.display_name = payload.get("display_name") or buyer_hash

        messages = payload.get("messages") or []
        last_msg = None
        for msg in messages:
            external_id = msg.get("external_id")
            existing = (
                db.query(RawMessage)
                .filter(RawMessage.channel == channel, RawMessage.external_id == external_id)
                .first()
            )
            if existing is None:
                existing = RawMessage(channel=channel, external_id=external_id)
                db.add(existing)
                new_messages += 1
            existing.thread_id = thread_id
            existing.sender_type = msg.get("sender_type", "customer")
            existing.sender_name = msg.get("sender_name")
            existing.content = msg.get("content")
            existing.content_type = msg.get("content_type", "text")
            existing.language = payload.get("language", "en")
            existing.marketplace = payload.get("marketplace", "US")
            existing.subject = msg.get("subject") or payload.get("subject")
            existing.timestamp = int(msg.get("timestamp") or 0)
            existing.raw_payload = msg.get("raw_payload") or {}
            message_count += 1
            if last_msg is None or existing.timestamp >= last_msg.timestamp:
                last_msg = existing

        thread.message_count = len(messages)
        if last_msg is not None:
            thread.last_message = (last_msg.content or "")[:200]
            thread.last_time = last_msg.timestamp
        order_id = payload.get("related_order_id")
        if order_id:
            thread.related_order_id = order_id
            thread.order_status = payload.get("order_status")
        thread_count += 1

    db.commit()
    return {"threads": thread_count, "messages": message_count, "new_messages": new_messages}


def refresh_customer_stats(db: DBSession) -> int:
    """回填买家的消息数与时间范围。"""
    from sqlalchemy import func

    rows = (
        db.query(
            Thread.buyer_hash,
            func.count(Thread.id),
            func.max(Thread.last_time),
        )
        .group_by(Thread.buyer_hash)
        .all()
    )
    updated = 0
    for buyer_hash, thread_count, last_time in rows:
        if not buyer_hash:
            continue
        customer = db.query(Customer).filter(Customer.buyer_hash == buyer_hash).first()
        if customer is None:
            continue
        customer.message_count = int(thread_count or 0)
        customer.last_seen_at = datetime.fromtimestamp(last_time) if last_time else customer.last_seen_at
        updated += 1
    db.commit()
    return updated


def import_from_connector(db: DBSession, connector, *, reset: bool = False) -> dict[str, Any]:
    """从 Connector 全量同步（幂等）。"""
    if reset:
        from app.services.reset import reset_domain_data

        reset_domain_data(db)

    run = PipelineRun(stage="sync", status="running", params_json={"connector": getattr(connector, "name", "mock")})
    db.add(run)
    db.commit()
    db.refresh(run)

    stats: dict[str, Any] = {}
    try:
        seller = connector.fetch_seller() or {}
        store_id = seller.get("seller_id")

        stats["products"] = import_products(db, connector.fetch_products())
        stats["buyers"] = import_buyers(db, connector.fetch_buyers(), store_id)
        stats["orders"] = import_orders(db, connector.fetch_orders())
        stats["ad_daily"] = import_ad_daily(db, connector.fetch_ad_daily())
        conv = import_conversations(db, connector.fetch_conversations(), store_id)
        stats.update(conv)
        stats["customers"] = refresh_customer_stats(db)

        run.status = "success"
        run.stats_json = stats
        run.finished_at = datetime.utcnow()
        db.commit()
        return stats
    except Exception as exc:
        db.rollback()
        run.status = "failed"
        run.error = str(exc)
        run.finished_at = datetime.utcnow()
        db.commit()
        raise
