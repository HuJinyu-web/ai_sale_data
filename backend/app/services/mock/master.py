# -*- coding: utf-8 -*-
"""
Mock 主数据：家纺 SKU / 订单 / 广告日表 / 买家。

单站点 Amazon.com（US），全部金额 USD。
所有随机走同一个 `random.Random(seed)`，遍历只走 list，保证同 seed 输出逐字节一致。
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any

SELLER_ID = "A2HOMELOOMUS01"
BRAND = "HomeLoom"
MARKETPLACE = "US"
MARKETPLACE_ID = "ATVPDKIKX0DER"

CATEGORIES = ["Bedding Sets", "Duvet Covers", "Sheet Sets", "Curtains", "Towels", "Pillowcases", "Throw Blankets"]

PRODUCT_TEMPLATES: list[tuple[str, str, str, float, float]] = [
    # (category, sku_prefix, title, price_low, price_high)
    ("Bedding Sets", "BED", "3-Piece Microfiber Comforter Set", 49.99, 89.99),
    ("Bedding Sets", "BED", "7-Piece Bed in a Bag with Sheets", 79.99, 129.99),
    ("Duvet Covers", "DUV", "100% Egyptian Cotton Duvet Cover", 59.99, 119.99),
    ("Duvet Covers", "DUV", "Washed Linen Duvet Cover Set", 89.99, 159.99),
    ("Sheet Sets", "SHT", "400 Thread Count Sateen Sheet Set", 39.99, 79.99),
    ("Sheet Sets", "SHT", "Deep Pocket Microfiber Sheet Set", 24.99, 44.99),
    ("Curtains", "CUR", "100% Blackout Grommet Curtain Panels", 29.99, 54.99),
    ("Curtains", "CUR", "Semi-Sheer Linen Blend Curtains", 34.99, 64.99),
    ("Towels", "TWL", "6-Piece Turkish Cotton Towel Set", 32.99, 59.99),
    ("Towels", "TWL", "Quick-Dry Bath Towel Set", 27.99, 49.99),
    ("Pillowcases", "PIL", "Set of 2 Satin Pillowcases", 14.99, 24.99),
    ("Pillowcases", "PIL", "Cooling Bamboo Pillowcase Pair", 19.99, 32.99),
    ("Throw Blankets", "THR", "Chunky Knit Throw Blanket", 34.99, 69.99),
    ("Throw Blankets", "THR", "Sherpa Fleece Throw Blanket", 22.99, 42.99),
]

COLOR_WORDS = ["Ivory", "Sage Green", "Charcoal", "Navy Blue", "Blush Pink", "Sand Beige", "Slate Grey", "Oatmeal"]
SIZE_WORDS = ["Twin", "Full/Queen", "King", "California King"]

CARRIERS = [
    ("UPS", "1Z"),
    ("FedEx", "FEDEX12"),
    ("USPS", "USPS22"),
    ("Amazon Logistics", "TBA"),
]

AD_CAMPAIGNS = [
    ("SP-Auto-Bedding", "SP", "auto", "auto"),
    ("SP-Manual-Duvet-Exact", "SP", "egyptian cotton duvet cover", "exact"),
    ("SP-Manual-Sheets-Phrase", "SP", "deep pocket sheet set", "phrase"),
    ("SP-Manual-Curtain-Broad", "SP", "blackout curtains bedroom", "broad"),
    ("SB-Brand-HomeLoom", "SB", "homeloom", "exact"),
    ("SB-Category-Towels", "SB", "turkish cotton towels", "phrase"),
    ("SD-Retargeting", "SD", "site-retargeting audience", "none"),
    ("SD-Competitor-ASIN", "SD", "asin-expansion", "none"),
]

SIZE_TIER_FBA_FEE = {
    "Twin": 8.42,
    "Full/Queen": 11.36,
    "King": 12.87,
    "California King": 13.92,
}


def _dt(start: date, offset_days: int, hour: int, minute: int) -> datetime:
    base = datetime(start.year, start.month, start.day) + timedelta(days=offset_days)
    return base.replace(hour=hour, minute=minute)


def _asin(rng: random.Random) -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "B0" + "".join(rng.choice(alphabet) for _ in range(8))


def _order_id(rng: random.Random) -> str:
    return f"{rng.randint(100, 999)}-{rng.randint(1000000, 9999999)}-{rng.randint(1000000, 9999999)}"


def _tracking_no(rng: random.Random, carrier: str) -> str:
    if carrier == "UPS":
        alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        return "1Z" + "".join(rng.choice(alphabet) for _ in range(16))
    if carrier == "FedEx":
        return "".join(str(rng.randint(0, 9)) for _ in range(12))
    if carrier == "USPS":
        return "9400" + "".join(str(rng.randint(0, 9)) for _ in range(18))
    return "TBA" + "".join(str(rng.randint(0, 9)) for _ in range(12))


def build_products(rng: random.Random, start: date, days: int) -> list[dict[str, Any]]:
    products: list[dict[str, Any]] = []
    for i in range(40):
        category, prefix, base_title, low, high = PRODUCT_TEMPLATES[i % len(PRODUCT_TEMPLATES)]
        size = SIZE_WORDS[i % len(SIZE_WORDS)]
        color = COLOR_WORDS[(i * 3) % len(COLOR_WORDS)]
        title = f"{BRAND} {base_title} - {color}, {size}"
        price = round(rng.uniform(low, high), 2)
        fba_fee = round(SIZE_TIER_FBA_FEE[size] * rng.uniform(0.95, 1.15), 2)
        referral_rate = 0.15
        # 反推到岸成本：保证毛利率（扣佣金与 FBA 后）落在 25%~42%
        target_margin = round(rng.uniform(0.25, 0.42), 4)
        cost = round(price * (1 - target_margin) - price * referral_rate - fba_fee, 2)
        cost = max(round(price * 0.12, 2), cost)
        gross_margin = round((price - cost - price * referral_rate - fba_fee) / price, 4)
        products.append(
            {
                "sku": f"HL-{prefix}-{i + 1:03d}",
                "asin": _asin(rng),
                "title": title,
                "category": category,
                "size": size,
                "color": color,
                "marketplace": MARKETPLACE,
                "currency": "USD",
                "price": price,
                "cost": cost,
                "referral_rate": referral_rate,
                "fba_fee": fba_fee,
                "return_rate": round(rng.uniform(0.03, 0.12), 4),
                "gross_margin": gross_margin,
                "breakeven_acos": gross_margin,
                "stock_qty": rng.randint(0, 800),
                "launch_offset": -rng.randint(30, 240) if i < 24 else rng.randint(5, max(6, days - 30)),
            }
        )
    for p in products:
        p["launch_date"] = (start + timedelta(days=p.pop("launch_offset"))).isoformat()
    return products


def build_buyers(rng: random.Random, count: int = 160) -> list[dict[str, Any]]:
    buyers: list[dict[str, Any]] = []
    cities = ["Austin", "Denver", "Seattle", "Boston", "Chicago", "Phoenix", "Portland", "Atlanta"]
    states = {"Austin": "TX", "Denver": "CO", "Seattle": "WA", "Boston": "MA",
              "Chicago": "IL", "Phoenix": "AZ", "Portland": "OR", "Atlanta": "GA"}
    first = ["Emily", "Michael", "Sarah", "David", "Jessica", "Daniel", "Amanda", "Chris",
             "Rachel", "Kevin", "Laura", "Brian", "Megan", "Jason", "Nicole", "Ryan"]
    last = ["Johnson", "Smith", "Brown", "Miller", "Davis", "Wilson", "Moore", "Taylor",
            "Anderson", "Thomas", "Clark", "Lewis", "Walker", "Hall", "Young", "King"]
    for i in range(count):
        city = cities[i % len(cities)]
        buyers.append(
            {
                "buyer_hash": f"BH-{i + 1:04d}",
                "display_name": f"Buyer {i + 1:04d}",
                "real_name": f"{first[i % len(first)]} {last[(i * 5) % len(last)]}",
                "email": f"{first[i % len(first)].lower()}.{last[(i * 5) % len(last)].lower()}@example.com",
                "phone": f"+1 ({200 + i % 700}) {100 + i % 800}-{1000 + (i * 7) % 8999}",
                "address": f"{100 + (i * 13) % 8900} {['Maple', 'Oak', 'Cedar', 'Birch', 'Willow'][i % 5]} "
                           f"{['St', 'Ave', 'Ln', 'Dr'][i % 4]}",
                "city": city,
                "state": states[city],
                "zip": f"{10000 + (i * 137) % 89000}",
                "marketplace": MARKETPLACE,
                "locale": "en_US",
                "country": "US",
            }
        )
    return buyers


def build_orders(
    rng: random.Random,
    start: date,
    days: int,
    products: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
    count: int = 520,
) -> list[dict[str, Any]]:
    orders: list[dict[str, Any]] = []
    for i in range(count):
        product = products[rng.randrange(len(products))]
        buyer = buyers[rng.randrange(len(buyers))]
        offset = rng.randint(0, max(1, days - 1))
        qty = rng.choice([1, 1, 1, 2, 2, 3])
        roll = rng.random()
        if roll < 0.80:
            status = "delivered"
        elif roll < 0.88:
            status = "shipped"
        elif roll < 0.92:
            status = "pending"
        elif roll < 0.97:
            status = "returned"
        else:
            status = "refunded"
        carrier, _ = CARRIERS[rng.randrange(len(CARRIERS))]
        ordered_at = _dt(start, offset, rng.randint(6, 22), rng.randint(0, 59))
        shipped_at = ordered_at + timedelta(hours=rng.randint(6, 48))
        delivered_at = shipped_at + timedelta(days=rng.randint(2, 9))
        refund_amount = 0.0
        refund_reason = None
        if status in ("returned", "refunded"):
            refund_amount = round(product["price"] * qty, 2)
            refund_reason = rng.choice(
                ["Item defective or does not work", "Missing parts or accessories",
                 "Received wrong item", "No longer needed", "Item arrived too late",
                 "Bought by mistake", "Unauthorized purchase"]
            )
        orders.append(
            {
                "order_id": _order_id(rng),
                "marketplace": MARKETPLACE,
                "buyer_hash": buyer["buyer_hash"],
                "sku": product["sku"],
                "asin": product["asin"],
                "qty": qty,
                "item_price": product["price"],
                "amount_usd": round(product["price"] * qty, 2),
                "status": status,
                "is_return": status in ("returned", "refunded"),
                "ordered_at": ordered_at.isoformat(),
                "shipped_at": shipped_at.isoformat(),
                "delivered_at": delivered_at.isoformat() if status in ("delivered", "returned", "refunded") else None,
                "carrier": carrier,
                "tracking_no": _tracking_no(rng, carrier),
                "refund_amount": refund_amount,
                "refund_reason": refund_reason,
            }
        )
    return orders


def build_ad_daily(rng: random.Random, start: date, days: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for d in range(days):
        stat_date = (start + timedelta(days=d)).isoformat()
        # 旺季（第 60 天之后）整体放量
        season = 1.35 if d > days * 0.66 else 1.0
        for campaign, ad_type, targeting, match_type in AD_CAMPAIGNS:
            impressions = int(rng.randint(1800, 26000) * season)
            ctr = rng.uniform(0.0035, 0.0125)
            clicks = max(1, int(impressions * ctr))
            cpc = round(rng.uniform(0.45, 1.65), 2)
            spend = round(clicks * cpc, 2)
            cvr = rng.uniform(0.05, 0.16)
            ad_orders = max(1, int(clicks * cvr))
            aov = rng.uniform(48.0, 96.0)
            ad_sales = round(ad_orders * aov, 2)
            units = ad_orders + rng.randint(0, max(1, ad_orders // 3))
            rows.append(
                {
                    "stat_date": stat_date,
                    "campaign": campaign,
                    "ad_type": ad_type,
                    "targeting": targeting,
                    "match_type": match_type,
                    "impressions": impressions,
                    "clicks": clicks,
                    "spend": spend,
                    "ad_sales": ad_sales,
                    "ad_orders": ad_orders,
                    "units": units,
                    "ctr": round(clicks / impressions, 6) if impressions else 0.0,
                    "cpc": round(spend / clicks, 4) if clicks else 0.0,
                    "acos": round(spend / ad_sales, 6) if ad_sales else 0.0,
                    "roas": round(ad_sales / spend, 4) if spend else 0.0,
                }
            )
    return rows


def build_master(seed: int, start: date, days: int) -> dict[str, Any]:
    rng = random.Random(seed)
    products = build_products(rng, start, days)
    buyers = build_buyers(rng)
    orders = build_orders(rng, start, days, products, buyers)
    ad_daily = build_ad_daily(rng, start, days)
    return {
        "seller": {"seller_id": SELLER_ID, "brand": BRAND, "marketplace": MARKETPLACE,
                   "marketplace_id": MARKETPLACE_ID, "currency": "USD"},
        "products": products,
        "buyers": buyers,
        "orders": orders,
        "ad_daily": ad_daily,
    }
