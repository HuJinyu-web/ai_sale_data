# AGENTS.md — HomeLoom 数据中台开发指南

本文件给 AI 助手与人类贡献者使用：说明这个仓库是什么、边界在哪里、改动时要守的规矩。

## 1. 项目定位

跨境电商家纺品牌（Amazon US 单站点）的数据中台。

- 输入：亚马逊卖家后台的买家消息 / 退货请求 / 商品评价 + 订单与广告数据（当前为 mock 数据源，接口语义对齐 SP-API）
- 处理：清洗 → 脱敏 → 机器标注 → 人工审核 → 金标
- 输出：知识库（Copilot 问答）、SOP 知识条目、训练数据集、运营考核

**不是**：聊天工具、CRM、ERP。不要在这里加实时聊天、推送、客服工作台之外的业务功能。

## 2. 技术栈与目录

```
backend/   FastAPI + SQLAlchemy + PostgreSQL17/pgvector
  app/core/llm.py                 所有 LLM 调用的唯一入口
  app/connectors/                 数据源协议 + Amazon mock
  app/domain/ecom/                领域配置（场景词库、PII 规则、噪声规则、运营题库、prompts）
  app/services/pipeline/          clean / mask / classify / evaluate / orchestrator
  app/services/mock/              mock 工厂（确定性 + ground truth）
  app/routers/                   HTTP 层（只做编排，不写业务规则）
frontend/  React18 + Vite + Tailwind（深色主题，中文界面）
docker/    initdb（只建扩展，业务数据由脚本导入）
mock_data/ 生成产物与 LLM 缓存（可再生，可清空）
```

## 3. 不可违反的红线

1. **原文永不修改**：`raw_chats.content` 是 ODS 层，任何清洗/脱敏结果写 `staging_conversations`。
2. **对外只用脱敏文本**：LLM 标注、embedding、导出、RAG 上下文一律用 `masked_text`；导出前必须过零 PII 复扫。
3. **人工结论优先**：`label_source='human'` 或 `status='approved'` 的样本不允许被流水线覆盖（human_lock）。
4. **LLM 只走 `app/core/llm.py`**：必须带 schema 校验、文件缓存与 `prompt_version`，保证可复现与可回滚。
5. **配置化，不硬编码**：场景、关键词、PII 正则、噪声规则、题库都在 `app/domain/ecom/*.yml`；新增场景只改 YAML。
6. **不在代码里写死业务数字**：价格、费率、阈值来自 mock 数据或配置。

## 4. 数据模型约定

| 表 | 语义 | 注意 |
|---|---|---|
| `contacts` | 买家（脱敏身份） | 只有 `buyer_hash`，无明文邮箱/电话 |
| `sessions` | 会话线程 | `thread_id` 幂等键；记录 channel / marketplace |
| `raw_chats` | 原始消息 | `(channel, external_id)` 唯一；`raw_payload._truth` 是 mock 真值 |
| `staging_conversations` | 审核单元（Segment） | 脱敏文本 + PII 命中 + 订单 token + 机器标注 |
| `labeled_conversations` | 金标 | `source_segment_id` 幂等；导出唯一来源 |
| `orders` / `products` / `ad_daily` | 经营数据 | 考核计算题与经营概览的数据来源 |
| `pii_spans` / `pii_tokens` | 脱敏审计 | token 是 HMAC 摘要，不存明文 |
| `review_events` | 审核流水 | append-only，禁止更新/删除 |
| `pipeline_runs` | 流水线记录 | 每次运行都要落一条 |

## 5. 开发流程

```bash
cd backend
uv sync
uv run pytest -q                                   # 单测必须全绿
uv run python scripts/run_pipeline.py --stage all --no-llm   # 离线可复现验证
```

- 改判定逻辑（场景/脱敏/评分）：必须同时补/改 `backend/tests/` 下的单测。
- 改分类体系：改 `domain/ecom/taxonomy.yml`，同步更新 README 的场景表与 `test_classify_quiz.py` 的用例。
- 改 PII 规则：改 `domain/ecom/pii_policy.yml`，跑 `scripts/run_pipeline.py --stage eval` 看召回是否掉。
- 前端：`npm run build`（含 `tsc --noEmit`）必须通过。

## 6. 常见坑

- 分段粒度由 `PIPELINE_IDLE_GAP_SECONDS` 控制（默认 6 小时）；调小会显著增加样本数并切碎对话。
- `classify` 的 LLM 缓存键包含 masked 文本哈希：改了清洗/脱敏规则会导致缓存失效并重新调用 LLM。
- 导出/评测依赖 `raw_payload._truth`，只有 mock 数据有；真实接入后评测脚本需换成人工标注集。
- 素材库前端 `MaterialView` 较大，改动时只做局部替换，避免整文件重写。

## 7. 已下线模块

「学生管理 / 学员喜报绑定」「微信 ETL / 语音消息」「销售课程话术与 AI 销售考核」「素材导出 RAG（迁移至知识中心）」——相关代码已删除，不要从历史版本恢复。
