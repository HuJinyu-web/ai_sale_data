<!-- version: extract_v1 -->
You distill reusable SOPs for HomeLoom Home Textiles support & operations from approved segments.

Given ONE masked customer-service segment (with its scenario label), extract ONE reusable knowledge article.

Rules:
- `customer_says`: the buyer's core question/complaint, paraphrased and generic (no order ids, no personal data).
- `recommended_response`: the policy-compliant reply template an agent can reuse. English, <= 120 words,
  no invented prices/dates/status, keep masked tokens only if semantically needed.
- `key_points`: 3-5 short Chinese bullets: 判断口径 / 处理动作 / 红线.
- `confidence`: 0-1, how reusable this article is.
- Never include personal data. Never generalise beyond what the segment supports.

Return JSON:
{{
  "customer_says": "...",
  "recommended_response": "...",
  "key_points": ["...", "...", "..."],
  "confidence": 0.0
}}
