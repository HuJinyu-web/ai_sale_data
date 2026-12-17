# -*- coding: utf-8 -*-
"""
Mock 会话工厂：模拟 Amazon 买家消息 / 退货请求 / 评价线程。

每条消息附带 `_truth`（场景、语言、情绪、PII 类型、是否噪声），
用于自动计算清洗 / 脱敏 / 分类指标。
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any, Iterable

SCENARIO_WEIGHTS: list[tuple[str, int]] = [
    ("order_tracking", 26),
    ("return_refund", 18),
    ("quality_issue", 14),
    ("product_consult", 14),
    ("complaint_review", 7),
    ("pricing_promo", 6),
    ("order_change", 5),
    ("stock_availability", 4),
    ("payment_tax", 3),
    ("compliance_cert", 3),
]

CHANNEL_WEIGHTS: list[tuple[str, int]] = [
    ("amazon_message", 78),
    ("return_request", 12),
    ("amazon_review", 10),
]

SIZES = ["Twin", "Full/Queen", "King", "California King"]

# ─────────────────────────── 场景模板 ───────────────────────────
# 占位符：{order_id} {tracking} {sku_title} {size} {color} {carrier}
#         {email} {phone} {address} {name} {stall_days} {refund_amount} {buyer_id} {card}
TEMPLATES: dict[str, dict[str, list[str]]] = {
    "order_tracking": {
        "open": [
            "Hi, I placed order {order_id} nine days ago and the tracking hasn't moved in {stall_days} days. The estimated delivery was two days ago. Where is my package?",
            "Hello, my order {order_id} says delivered but nothing was left at my door. Tracking is {tracking}. Can you check with {carrier}?",
            "I ordered the {sku_title} last week, order {order_id}, and it still shows 'label created'. I need it before Saturday for guests.",
            "Can you tell me where order {order_id} is? The tracking link hasn't updated since {stall_days} days ago and I'm getting worried.",
        ],
        "agent": [
            "Hi, thanks for reaching out. I checked order {order_id}: it is in transit with {carrier} and the last scan was at the regional hub. I've opened a trace with the carrier and will update you within 24 hours.",
            "I'm sorry about the delivery problem. I've submitted a carrier investigation for {tracking}. If there is no movement within 48 hours I'll ship a replacement at no cost.",
            "Thanks for the details. Your parcel is at the local delivery station and should go out for delivery shortly. I'll keep monitoring and let you know as soon as it moves.",
        ],
        "follow": [
            "Still nothing, and it's been {stall_days} days. I paid extra for expedited shipping.",
            "If it's lost can you just send a new one? I need it for the weekend.",
            "Please email me at {email} with any update, I don't check Amazon messages often.",
            "My phone number is {phone} if the carrier needs to reach me.",
        ],
        "close": [
            "I've escalated to the carrier and flagged your account for a free replacement if the scan doesn't change by tomorrow. No action needed from you.",
            "Your replacement is scheduled to ship today with priority handling, and you'll get tracking by email.",
            "I've refunded the expedited shipping fee and opened a lost-parcel claim. If you'd prefer a reshipment instead, reply and I'll arrange it.",
        ],
    },
    "return_refund": {
        "open": [
            "I want to return the {sku_title} from order {order_id}. I ordered the wrong size.",
            "Can I get a refund for order {order_id}? The color is much darker than the listing photos.",
            "I need to exchange this for a King size. Order {order_id}. What is the return process?",
            "I returned the item two weeks ago and still have no refund. Order {order_id}, return tracking {tracking}.",
        ],
        "agent": [
            "Sorry it wasn't the right fit. You're inside the 30 day window, so I've issued a prepaid return label in your account under Your Orders. Once it's scanned the refund posts within 3 to 5 business days.",
            "I checked order {order_id} and your return shows as received at our facility. The refund of {refund_amount} has been released to your original payment method.",
            "I can process the exchange for the King size today. I'll create the replacement and send a prepaid label for the original, at no extra charge.",
        ],
        "follow": [
            "Can you send the label to {email}? I don't have a printer though.",
            "I don't have a printer, is there a QR code option?",
            "How long does the refund take? My bank told me up to ten days.",
        ],
        "close": [
            "There is a QR code option: choose No printer on the return page and show the code at your nearest UPS location.",
            "Refunds usually appear in 3 to 5 business days, and some banks hold up to 10. If it hasn't posted by day 10 reply here and I'll escalate.",
        ],
    },
    "quality_issue": {
        "open": [
            "The {sku_title} arrived with a tear along the seam. Order {order_id}.",
            "After one wash the {sku_title} pilled badly and the color faded. Very disappointed.",
            "The curtain panel came with only six grommets instead of eight and the hem is crooked. Order {order_id}.",
            "I received the wrong color, I ordered {color} and got Charcoal. Order {order_id}.",
        ],
        "agent": [
            "I'm really sorry, that should never happen. Please keep the item and I've shipped a replacement with priority handling. If you'd rather have a refund, reply and I'll process it immediately.",
            "Thank you for the photos. This is a manufacturing defect, so I've approved a full refund of {refund_amount} and reported the batch to our QC team. No need to return the item.",
            "That's our mistake on the color. I've created a replacement in {color} and a prepaid label for the wrong item. Apologies for the hassle.",
        ],
        "follow": [
            "I'd rather have the refund. I'm done with this brand.",
            "A replacement is fine, but please inspect it before shipping.",
            "Can you confirm the return shipping is covered?",
        ],
        "close": [
            "Refund approved and released today, and the return shipping is on us. I've also logged your feedback for the QC review.",
            "The replacement has been quality checked and shipped. Return shipping is free and fully prepaid.",
            "I've confirmed the refund and noted the seam defect in the batch report so it doesn't repeat.",
        ],
    },
    "product_consult": {
        "open": [
            "Is the {sku_title} cotton or microfiber? I have sensitive skin.",
            "What's the difference between the Full/Queen and King sizes? My mattress is 14 inches deep.",
            "Does the duvet cover include pillow shams? I only see one in the photos.",
            "Will these blackout curtains fit a 96 inch window, and is the rod included?",
        ],
        "agent": [
            "Great question. The {sku_title} is 100% long staple cotton with a 400 thread count, OEKO-TEX certified, and it gets softer with each wash.",
            "The King measures 108 by 90 inches and fits mattresses up to 18 inches deep with fully elasticated corners, so your 14 inch mattress will be comfortable.",
            "The set includes one duvet cover and two pillow shams, with one sham in the Twin. The decorative pillows in the lifestyle photos are styling props only.",
            "The panels are sold as a pair, each 52 by 96 inches, with eight grommets for a rod up to 1.6 inches. The rod is not included.",
        ],
        "follow": [
            "Does it shrink after washing?",
            "Is it machine washable and can I tumble dry low?",
            "Which color would you recommend for a grey headboard?",
        ],
        "close": [
            "It's pre-shrunk, machine washable cold and tumble dry low, with less than 3 percent shrinkage.",
            "Happy to help. If you send a room photo I can suggest a color, and I can also share the care guide.",
            "The Ivory reads warm and pairs well with grey. I can send the color swatch photos if that helps.",
        ],
    },
    "complaint_review": {
        "open": [
            "I left a one star review and I'm considering a chargeback. Two orders in a row arrived late and nobody replied for a week.",
            "This is unacceptable. I've reported the listing to Amazon because the fabric is not what was advertised.",
            "If I don't get a resolution today I'm contacting my attorney. Order {order_id}.",
            "Worst purchase of the year. I want a full refund and I'll be filing a complaint about this seller.",
        ],
        "agent": [
            "I completely understand your frustration and I'm sorry we let you down twice. I've refunded order {order_id} in full and escalated this thread to our support lead, you'll hear from us today.",
            "Thank you for telling me directly. I've escalated to a supervisor and opened a case with our compliance team. I'd like to resolve it with a full refund plus a replacement at no cost.",
            "I hear you, and I'm sorry. I've processed a full refund, removed the shipping charge, and flagged the listing for a description audit. A supervisor will follow up within 24 hours.",
        ],
        "follow": [
            "Fine, but I want confirmation in writing.",
            "A refund is the minimum. I'm still leaving the review.",
            "My email is {email}, send the confirmation there.",
        ],
        "close": [
            "A written confirmation is on its way to your email, and we've applied a goodwill credit with no obligation to use it.",
            "Understood. The refund is complete and the review is entirely your call. We've logged the root cause so it doesn't repeat.",
            "Confirmation sent. A supervisor will review the whole thread and follow up today.",
        ],
    },
    "pricing_promo": {
        "open": [
            "Is there a coupon for the {sku_title}? I saw it cheaper last week.",
            "Do you offer a price match if the price drops after I buy?",
            "I need twelve sets for a rental property. Is there a bulk discount?",
            "The bundle shows 20 percent off but the cart only applies 10 percent. Can you check?",
        ],
        "agent": [
            "Thanks for asking. The current promotion is 10 percent off with the on-page coupon. I can't stack another discount, but I can let you know the next time the price moves.",
            "We honor a 14 day price match on our own listings. If the price drops, send me the order id and I'll refund the difference.",
            "For a twelve set order our business team can quote volume pricing. I've asked them to email you a quote within one business day.",
        ],
        "follow": [
            "Ok, please send that to {email}.",
            "Can the coupon be combined with Subscribe and Save?",
        ],
        "close": [
            "Sent. If the quote doesn't show up, reply here and I'll follow up directly.",
            "The on-page coupon can't be combined with Subscribe and Save, but the subscription already saves 5 percent on every delivery.",
        ],
    },
    "order_change": {
        "open": [
            "I need to cancel order {order_id}, I ordered the wrong size.",
            "Can I change the shipping address on order {order_id}? It's going to my old apartment.",
            "Please change the quantity from one to two on order {order_id}.",
            "I want to cancel the {sku_title}, I found it cheaper elsewhere.",
        ],
        "agent": [
            "Order {order_id} hasn't entered fulfillment yet, so I've cancelled it and the refund is on its way.",
            "I'm sorry, this order is already with the carrier so the address can't be changed. You can refuse delivery, or I can issue a prepaid return label once it arrives.",
            "I've updated the order to two sets. The additional charge will appear on your statement within 24 hours.",
        ],
        "follow": [
            "Can you send the cancellation confirmation to {email}?",
            "What happens if I just refuse the delivery?",
        ],
        "close": [
            "Cancellation confirmation is sent, and the refund posts in 3 to 5 business days.",
            "Refusing delivery works. Once it comes back to our warehouse the refund is automatic with no label needed.",
        ],
    },
    "stock_availability": {
        "open": [
            "When will the {sku_title} be back in stock in King?",
            "The listing shows unavailable, is this discontinued or a temporary stockout?",
            "Do you take preorders for the {color} curtains?",
        ],
        "agent": [
            "The King size restocks on the 18th and we prioritize backorders. I've added you to the notify list so you get an email the moment it's live.",
            "It's a temporary stockout rather than discontinued, and the next batch clears customs this week. I'd rather not guess an exact date.",
        ],
        "follow": [
            "Please notify me at {email}.",
            "Which size usually comes back first?",
        ],
        "close": [
            "You're on the list, and I've noted your King preference so fulfillment can prioritize it.",
            "Full/Queen usually lands first, then King about a week later. I'll email you either way.",
        ],
    },
    "payment_tax": {
        "open": [
            "I was charged twice for order {order_id}. Can you check?",
            "Why is the sales tax higher than on my previous order?",
            "I need an invoice with the business name for order {order_id}.",
        ],
        "agent": [
            "I see only one settled charge on our side. The second line is most likely an authorization hold that drops off in 3 to 5 business days. If it settles, send a screenshot and I'll refund it immediately.",
            "Sales tax is calculated by Amazon from the destination address and local rates, so it changes with the ship-to state.",
            "I've generated a business invoice for order {order_id} and sent it to your email on file.",
        ],
        "follow": [
            "Send it to {email} please.",
            "Can you confirm the hold will disappear automatically?",
        ],
        "close": [
            "Sent. If your accountant needs a different format, reply and I'll reissue it.",
            "Yes, it clears automatically with no action needed, and I'll keep an eye on it for you.",
        ],
    },
    "compliance_cert": {
        "open": [
            "Is the {sku_title} OEKO-TEX certified? My child sleeps in this bed.",
            "Is the fabric flame retardant? We need it for a hotel project.",
            "Does this bedding comply with California Prop 65?",
        ],
        "agent": [
            "Yes, Standard 100 by OEKO-TEX certificate class II, tested for harmful substances. I can share the certificate number and PDF on request.",
            "Our bedding is not chemically flame retardant treated. It meets the general flammability requirements of 16 CFR 1632 and 1633, and our compliance team can share the full test reports for a hotel contract.",
            "It is Prop 65 compliant and the required warning labeling is printed on the packaging insert.",
        ],
        "follow": [
            "Please send the certificate to {email}.",
            "Do you have a signed compliance declaration?",
        ],
        "close": [
            "Certificate sent. Let me know if you need a signed compliance declaration as well.",
            "I'll have the test reports and a signed declaration sent within one business day.",
        ],
    },
}

NOISE_BUYER = [
    "Thanks!",
    "ok",
    "👍",
    "got it, thanks!",
    "sounds good",
]

SPAM_MESSAGES = [
    "Earn $5000 per week working from home, whatsapp me now for details",
    "Hi, I represent a sourcing agency and would like to discuss a collaboration offer with your brand",
    "Click here to boost your Amazon ranking with guaranteed 5 star reviews",
]

SYSTEM_MESSAGES = [
    "Automatic reply: I am currently out of office and will respond when I return.",
    "This is an automated message. Please do not reply to this email.",
    "Mail delivery failed: returning message to sender.",
]

REVIEW_TEXTS = [
    "2 stars. The sheets are soft but the fitted sheet barely fits my 14 inch mattress and pops off every night. Also arrived four days late.",
    "5 stars. The blackout curtains actually block the light and the grommets feel sturdy. Ordered a second pair.",
    "1 star. Washed once on cold and the duvet cover faded unevenly. The listing photos are misleading.",
    "3 stars. Towels are decent for the price but thinner than expected and one had a pulled thread.",
]

REVIEW_REPLIES = [
    "Thank you for the honest feedback. Fitted sheet fit is a known issue with deep mattresses on this model, so I've sent you the deep pocket version at no charge.",
    "Really glad the blackout panels worked out, and thanks for coming back for a second pair.",
    "I'm sorry about the uneven fade, that's a dye lot defect. I've issued a full refund and reported the batch to QC.",
    "Thanks for flagging the pulled thread. A replacement towel set is on its way and your feedback goes to our mill.",
]

PII_PLACEHOLDERS = {
    "order_id": "{order_id}",
    "tracking_no": "{tracking}",
    "email": "{email}",
    "phone": "{phone}",
    "address": "{address}",
    "person_name": "{name}",
    "card": "{card}",
    "buyer_id": "{buyer_id}",
}


def _weighted_choice(rng: random.Random, pairs: Iterable[tuple[str, int]]) -> str:
    items = list(pairs)
    total = sum(w for _, w in items)
    roll = rng.uniform(0, total)
    cursor = 0.0
    for value, weight in items:
        cursor += weight
        if roll <= cursor:
            return value
    return items[-1][0]


def _render(template: str, ctx: dict[str, str]) -> tuple[str, list[str]]:
    """填充占位符，返回 (文本, 实际用到的 PII 类型)。"""
    text = template
    used: list[str] = []
    for pii_type, placeholder in PII_PLACEHOLDERS.items():
        key = placeholder.strip("{}")
        if placeholder in text and ctx.get(key):
            text = text.replace(placeholder, ctx[key])
            used.append(pii_type)
    return text, used


def _pii_in_text(text: str, ctx: dict[str, str]) -> list[str]:
    """按注入的真实值反查文本里实际出现的 PII 类型（用于生成 ground truth）。"""
    found: list[str] = []
    for pii_type, placeholder in PII_PLACEHOLDERS.items():
        key = placeholder.strip("{}")
        value = ctx.get(key)
        if value and value in text:
            found.append(pii_type)
    return found


def _msg(
    *,
    external_id: str,
    sender_type: str,
    content: str,
    ts: datetime,
    scenario: str,
    pii_types: list[str],
    sender_name: str | None = None,
    content_type: str = "text",
    subject: str | None = None,
    noise: bool = False,
    sentiment: str = "neutral",
) -> dict[str, Any]:
    return {
        "external_id": external_id,
        "sender_type": sender_type,
        "sender_name": sender_name,
        "content": content,
        "content_type": content_type,
        "subject": subject,
        "timestamp": int(ts.timestamp()),
        "raw_payload": {
            "_truth": {
                "scenario": scenario,
                "language": "en",
                "pii_types": sorted(set(pii_types)),
                "noise": noise,
                "sentiment": sentiment,
            }
        },
    }


def generate_conversations(
    seed: int,
    start,
    days: int,
    master: dict[str, Any],
    *,
    thread_count: int = 300,
) -> dict[str, Any]:
    rng = random.Random(seed + 7)
    if isinstance(start, datetime):
        start_dt = start
    else:
        start_dt = datetime(start.year, start.month, start.day)
    products = master["products"]
    buyers = master["buyers"]
    orders = master["orders"]
    orders_by_status: dict[str, list[dict[str, Any]]] = {}
    for order in orders:
        orders_by_status.setdefault(order["status"], []).append(order)
    in_transit_orders = orders_by_status.get("shipped", []) + orders_by_status.get("pending", [])
    return_orders = orders_by_status.get("returned", []) + orders_by_status.get("refunded", [])

    threads: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    counter = 0

    def next_msg_id() -> str:
        nonlocal counter
        counter += 1
        return f"amzn-msg-{counter:06d}"

    for idx in range(thread_count):
        scenario = _weighted_choice(rng, SCENARIO_WEIGHTS)
        channel = _weighted_choice(rng, CHANNEL_WEIGHTS)
        buyer = buyers[rng.randrange(len(buyers))]
        product = products[rng.randrange(len(products))]

        order: dict[str, Any] | None = None
        if scenario in ("order_tracking", "order_change") and in_transit_orders and rng.random() < 0.8:
            order = in_transit_orders[rng.randrange(len(in_transit_orders))]
        elif scenario in ("return_refund", "quality_issue") and return_orders and rng.random() < 0.75:
            order = return_orders[rng.randrange(len(return_orders))]
        elif rng.random() < 0.55:
            order = orders[rng.randrange(len(orders))]

        ctx: dict[str, str] = {
            "sku_title": product["title"].replace("HomeLoom ", ""),
            "size": product["size"],
            "color": product["color"],
            "email": buyer["email"],
            "phone": buyer["phone"],
            "address": buyer["address"],
            "name": buyer["real_name"],
            "buyer_id": f"A{rng.randint(10**11, 10**12 - 1):012d}",
            "card": "4111 1111 1111 1111",
            "stall_days": str(rng.randint(3, 12)),
            "refund_amount": f"{order['amount_usd']:.2f}" if order else "0.00",
            "carrier": order["carrier"] if order else "UPS",
            "order_id": order["order_id"] if order else "",
            "tracking": order["tracking_no"] if order else "",
        }

        start_offset = rng.randint(0, max(1, days - 2))
        hour = rng.randint(7, 21)
        cursor = (start_dt + timedelta(days=start_offset)).replace(
            hour=hour, minute=rng.randint(0, 59), second=0, microsecond=0
        )

        thread_messages: list[dict[str, Any]] = []
        subject = {
            "order_tracking": "Where is my order",
            "return_refund": "Return and refund request",
            "quality_issue": "Item arrived damaged",
            "product_consult": "Question about sizing",
            "complaint_review": "Complaint about your service",
            "pricing_promo": "Question about promotion",
            "order_change": "Change to my order",
            "stock_availability": "Restock question",
            "payment_tax": "Billing question",
            "compliance_cert": "Certification question",
        }.get(scenario, "Customer message")

        def add(sender_type: str, content: str, pii: list[str] | None, *, offset_min: int,
                content_type: str = "text", noise: bool = False, sentiment: str = "neutral") -> None:
            nonlocal cursor
            cursor = cursor + timedelta(minutes=offset_min)
            if pii is None:
                pii = _pii_in_text(content, ctx)
            msg = _msg(
                external_id=next_msg_id(),
                sender_type=sender_type,
                content=content,
                ts=cursor,
                scenario=scenario,
                pii_types=pii,
                sender_name=buyer["display_name"] if sender_type == "customer" else "HomeLoom Support",
                content_type=content_type,
                subject=subject,
                noise=noise,
                sentiment=sentiment,
            )
            thread_messages.append(msg)

        # ── 评价渠道：单条评价 + 官方回复 ──
        if channel == "amazon_review":
            review = REVIEW_TEXTS[rng.randrange(len(REVIEW_TEXTS))]
            add("customer", review, None, offset_min=0, content_type="review",
                sentiment="negative" if review.startswith(("1", "2")) else "positive")
            add("agent", REVIEW_REPLIES[rng.randrange(len(REVIEW_REPLIES))], None, offset_min=rng.randint(180, 900))
            # 偶尔买家补充联系方式
            if rng.random() < 0.35:
                text, _pii = _render("Please contact me at {email} to sort this out.", ctx)
                add("customer", text, None, offset_min=rng.randint(30, 240), sentiment="negative")
            thread_id = f"amzn-review-{idx + 1:04d}"
        else:
            tpl = TEMPLATES[scenario]
            opening = tpl["open"][rng.randrange(len(tpl["open"]))]
            opening_text, _opening_pii = _render(opening, ctx)
            # 买家分条发送（多消息同角色）
            parts = [p.strip() for p in opening_text.split(". ") if p.strip()]
            if len(parts) > 1 and rng.random() < 0.45:
                for part in parts:
                    add("customer", part if part.endswith((".", "?", "!")) else part + ".",
                        None, offset_min=rng.randint(0, 3),
                        sentiment="negative" if scenario in ("quality_issue", "complaint_review") else "neutral")
            else:
                add("customer", opening_text, None, offset_min=0,
                    sentiment="negative" if scenario in ("quality_issue", "complaint_review") else "neutral")

            # 买家补充身份信息（PII）
            if rng.random() < 0.32:
                extra_tpl = rng.choice(
                    [
                        "My name is {name} and my email is {email}.",
                        "You can reach me at {phone} or {email}.",
                        "Ship to {address}, that is the address on file.",
                        "The order is {order_id} and tracking is {tracking}.",
                    ]
                )
                extra_text, _extra_pii = _render(extra_tpl, ctx)
                if extra_text.strip() and ctx.get("order_id"):
                    add("customer", extra_text, None, offset_min=rng.randint(1, 6))

            reply = tpl["agent"][rng.randrange(len(tpl["agent"]))]
            reply_text, _ = _render(reply, ctx)
            add("agent", reply_text, None, offset_min=rng.randint(20, 240))

            # 买家追问
            if rng.random() < 0.72:
                follow_tpl = tpl["follow"][rng.randrange(len(tpl["follow"]))]
                follow_text, _ = _render(follow_tpl, ctx)
                add("customer", follow_text, None, offset_min=rng.randint(15, 300))

                close_text, _ = _render(tpl["close"][rng.randrange(len(tpl["close"]))], ctx)
                add("agent", close_text, None, offset_min=rng.randint(20, 180))

            # 噪声注入
            if rng.random() < 0.25:
                add("customer", NOISE_BUYER[rng.randrange(len(NOISE_BUYER))], None,
                    offset_min=rng.randint(5, 60), noise=True)

            thread_id = f"amzn-thread-{idx + 1:04d}"

        # 独立噪声线程
        if rng.random() < 0.06:
            noise_kind = rng.choice(["spam", "system"])
            noise_thread_id = f"amzn-noise-{idx + 1:04d}"
            noise_content = SPAM_MESSAGES[0] if noise_kind == "spam" else SYSTEM_MESSAGES[0]
            noise_scenario = "spam" if noise_kind == "spam" else "system"
            noise_msg = _msg(
                external_id=next_msg_id(),
                sender_type="customer" if noise_kind == "spam" else "system",
                content=noise_content,
                ts=cursor,
                scenario=noise_scenario,
                pii_types=[],
                sender_name=buyer["display_name"] if noise_kind == "spam" else "Amazon",
                noise=True,
            )
            threads.append(
                {
                    "thread_id": noise_thread_id,
                    "channel": "amazon_message",
                    "marketplace": "US",
                    "language": "en",
                    "subject": "System notification" if noise_kind == "system" else "Partnership inquiry",
                    "buyer_hash": buyer["buyer_hash"],
                    "display_name": buyer["display_name"],
                    "related_order_id": None,
                    "order_status": None,
                    "messages": [noise_msg],
                }
            )

        threads.append(
            {
                "thread_id": thread_id,
                "channel": channel,
                "marketplace": "US",
                "language": "en",
                "subject": subject,
                "buyer_hash": buyer["buyer_hash"],
                "display_name": buyer["display_name"],
                "related_order_id": order["order_id"] if order else None,
                "order_status": order["status"] if order else None,
                "scenario": scenario,
                "messages": thread_messages,
            }
        )
        messages.extend(thread_messages)

    return {"threads": threads, "messages": messages}
