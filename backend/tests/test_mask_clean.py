# -*- coding: utf-8 -*-
"""脱敏与清洗的单元测试（不依赖数据库 / 网络）。"""
from app.services.pipeline import clean as clean_svc
from app.services.pipeline import mask as mask_svc


def test_order_id_tokenized_and_stable():
    text = "My order 112-3456789-1234567 never arrived."
    first = mask_svc.mask_text(text)
    second = mask_svc.mask_text(text)

    assert "112-3456789-1234567" not in first.masked_text
    assert "[ORDER:" in first.masked_text
    # 同一订单号在不同位置/不同调用里得到同一 token
    assert first.masked_text == second.masked_text
    assert first.pii_types == ["order_id"]


def test_email_and_phone_masked():
    text = "Reach me at jane.doe@example.com or 415-555-0132 please."
    result = mask_svc.mask_text(text)

    assert "jane.doe@example.com" not in result.masked_text
    assert "j***@example.com" in result.masked_text
    assert "0132" in result.masked_text
    assert set(result.pii_types) >= {"email", "phone"}


def test_address_and_name_replaced():
    text = "My name is Alice and ship to 1234 Maple St, Austin, TX 78701"
    result = mask_svc.mask_text(text)

    assert "[NAME]" in result.masked_text
    assert "[ADDRESS]" in result.masked_text
    assert "1234 Maple St" not in result.masked_text


def test_person_name_not_triggered_by_apology():
    text = "I am sorry about the uneven fade, that's a dye lot defect."
    result = mask_svc.mask_text(text)
    assert "[NAME]" not in result.masked_text
    assert "person_name" not in result.pii_types


def test_card_requires_luhn():
    valid = "4111 1111 1111 1111"
    invalid = "1234 5678 9012 3456"
    assert "card" in mask_svc.mask_text(f"card {valid}").pii_types
    assert "card" not in mask_svc.mask_text(f"card {invalid}").pii_types


def test_clean_strips_quote_and_footer():
    raw = (
        "Where is my order? It has been 9 days.\n"
        "On Tue, Dec 9, 2026 at 10:12 AM Support <support@homeloom.com> wrote:\n"
        "> previous message\n"
        "This email was sent to you by Amazon.com, Inc."
    )
    result = clean_svc.clean_body(raw)
    assert result.text == "Where is my order? It has been 9 days."


def test_clean_flags_auto_reply_and_noise():
    assert clean_svc.clean_body("Automatic reply: I am out of office").dropped
    assert clean_svc.clean_body("ok").dropped
    assert clean_svc.clean_body("https://example.com/abc").dropped


def test_build_segments_splits_on_idle_gap():
    messages = [
        clean_svc.MessageView(id=1, sender_type="customer", content="hi", timestamp=100),
        clean_svc.MessageView(id=2, sender_type="agent", content="hello", timestamp=200),
        clean_svc.MessageView(id=3, sender_type="customer", content="again", timestamp=200 + 86400),
    ]
    blocks = clean_svc.build_segments(messages, idle_gap_seconds=3600, max_turns=10)
    assert len(blocks) == 2
    assert [m.id for m in blocks[0]] == [1, 2]


def test_merge_same_role_merges_consecutive():
    turns = [
        {"role": "user", "content": "a", "msg_id": 1},
        {"role": "user", "content": "b", "msg_id": 2},
        {"role": "agent", "content": "c", "msg_id": 3},
    ]
    merged = clean_svc.merge_same_role(turns)
    assert len(merged) == 2
    assert merged[0]["content"] == "a\nb"
