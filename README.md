# HomeLoom · 跨境电商家纺数据中台

面向**跨境电商家纺品牌（Amazon US 单站点）**的数据中台：把亚马逊卖家后台的买家消息 / 退货请求 / 商品评价，会话内容、脱敏、标注，加工成**可审计、可复用、可训练**的运营资产，并配套 AI 运营培训考核。
---

## 核心链路

```
Amazon 卖家后台（mock 接口：buyer-seller messages / returns / reviews / orders / ads）
        │  connectors/amazon_mock.py  →  scripts/import_amazon_mock.py（幂等 upsert）
        ▼
ODS 贴源层   raw_chats(原文不可变) · sessions · contacts · orders · products · ad_daily
        │  services/pipeline/clean.py  清洗：引用链/签名档/平台页脚剥离、噪声判定、订单号抽取
        │  services/pipeline/mask.py   脱敏：邮箱/电话/地址/姓名/卡号/订单号/物流号/买家ID
        ▼
DWD 明细层   staging_conversations（对话分段 Segment + 脱敏文本 + PII 命中 + 订单 token）
        │  services/pipeline/classify.py  机器标注：规则层 → 记忆层（人工纠正回流）→ LLM 层
        ▼
审核中心     routers/labeling.py  队列 / 通过 / 拒绝 / 修订 / 批量护栏 / 审计事件
        ▼
labels 金标   labeled_conversations（人工定稿带 human_lock，重跑不覆盖）
        ▼
消费层      知识库 knowledge_chunks（脱敏 + 向量）→ 运营 Copilot 问答（强制引用）
            知识提炼 knowledge_articles（买家诉求 → 标准回复 → 要点）
            数据集导出 ShareGPT / Alpaca / OpenAI / JSONL（零 PII 复扫 + manifest）
            运营考核 利润核算 / 亚马逊广告 / Listing / 库存 / 合规 / 实战诊断
```

---

## 功能模块

### 1. 会话工作台
- 亚马逊买家消息线程视图（买家消息 / 商品评价 / 退货请求三种渠道）
- 默认展示**脱敏文本**，审核人员可临时切换原文对照
- 关联订单卡片（状态、SKU、金额、退货与退款）
- 按渠道 / 场景 / 审核状态 / 关键词筛选

### 2. 数据流水线（后台治理）
- **一键从亚马逊接口同步**（幂等，可带 reset）
- 分阶段重跑：清洗脱敏 → 机器标注 → 一键全流程
- 漏斗统计：原始消息 → 清洗保留率 → 分段 → 机器标注 → 待审核 → 金标发布
- 经营概览：SKU / 订单 / GMV / 退款 / 广告花费 / ACOS / 退货率
- **评测报告**：对 mock ground truth 计算分类 Accuracy / Precision / Recall / F1 与脱敏召回

### 3. 审核中心
- 统一队列，按优先级（投诉/法律风险、低置信度）与置信度升序
- 原/净文对照、PII 命中明细、机器标注卡片（场景 / 情绪 / 紧急度 / 质量分 / 建议回复）
- 人工判定：场景、质量（高/中/低）、备注、人工修订文本
- 批量通过/拒绝，带**护栏**（低置信度必须 force）
- 全量审核动作写入 `review_events`（append-only 审计）

### 4. 知识库与运营 Copilot
- 从金标构建知识块（脱敏文本 + DashScope embedding + 关键词）
- 向量 + 关键词混合检索，回答**强制带引用** `[S1]…`，证据不足会明确说明

### 5. 知识提炼
- 金标 → SOP 条目：买家诉求 → 标准回复 → 关键要点（有 LLM 走 LLM，无 LLM 走结构化兜底）
- 支持人工编辑与「标记已核实」

### 6. 数据集导出
- ShareGPT / Alpaca / OpenAI Chat / JSONL
- 按场景、质量、条数筛选；system prompt 按场景注入
- **导出前零 PII 复扫** + manifest（条数、场景分布、sha256、PII 违规数）

### 7. AI 运营培训与考核
- 考核域：利润核算、亚马逊广告投放、Listing 与流量、库存供应链、合规与政策、实战诊断
- 三种题型：
  - **选择题**：自动判分
  - **计算题**：从 mock 真实经营数据抽题（可复算），支持百分比/小数两种作答，容差判分
  - **案例题**：AI 按 rubric 评分（无 LLM 时按 rubric 关键词覆盖度兜底）
- 组卷来源：LLM 出题 或 内置题库（离线可用）

### 8. 素材库
- 产品图 / Listing 素材 / 合规认证 / 物流截图，文件夹管理、标签、下载、图片打码（OCR + 手绘）

### 9. 自定义样本
- 手工补充「买家问题 → 客服回复」，入库前自动脱敏，与金标一起进入数据集

---

## 关键设计

| 主题 | 设计 |
|---|---|
| **数据源抽象** | `connectors/base.py` 定义 `AmazonConnector` 协议；`amazon_mock.py` 读 JSONL。接真实 SP-API 只需新增 adapter |
| **原文不可变** | `raw_chats.content` 永不被改写；脱敏结果落在 `staging_conversations.masked_text` |
| **对外只用脱敏文本** | LLM 标注 / embedding / 导出 一律使用 masked 文本；导出再做一次零 PII 复扫 |
| **可关联的脱敏** | 订单号/物流号/买家ID 以 HMAC token（`[ORDER:8F3A2C]`）保留，同一订单跨会话一致 |
| **标注三层级联** | 规则（词库 + 正则）→ 记忆（人工纠正签名回流）→ LLM（schema 校验 + 文件缓存 + prompt_version） |
| **人机分工** | 置信度路由：≥0.85 可批量；0.5–0.85 普通队列；<0.5 或投诉/法律风险 → 高优先人工 |
| **人工定稿优先** | `label_source='human'` 与 `approved` 状态不被重跑覆盖（human_lock） |
| **可复现** | mock 工厂固定 seed，输出逐字节一致；LLM 结果带缓存，离线模式只读缓存 |
| **可评测** | mock 数据自带 `_truth`（场景 / 语言 / 情绪 / PII 类型 / 噪声），自动算准确率与脱敏召回 |

---

## 场景分类体系

| 代码 | 中文 | 典型内容 |
|---|---|---|
| `product_consult` | 商品咨询 | 材质、尺寸、颜色、套装内容、遮光率、深口袋 |
| `order_tracking` | 订单轨迹物流 | 未收到货、轨迹停滞、清关延误、丢件 |
| `return_refund` | 退货退款 | 退货标签、退款进度、换货、30 天窗口 |
| `quality_issue` | 质量破损 | 破损、起球、掉色、缩水、少件、错发 |
| `pricing_promo` | 价格促销 | 优惠券、价格保护、批发报价 |
| `order_change` | 改单改址 | 取消、改地址、改数量 |
| `payment_tax` | 支付关税发票 | 重复扣款、支付失败、税费、发票 |
| `stock_availability` | 缺货补货 | 补货时间、预售、是否停产 |
| `complaint_review` | 差评投诉 | 差评、索赔、法律威胁、举报 |
| `compliance_cert` | 认证合规 | OEKO-TEX、16 CFR 1632/1633、Prop 65 |
| `spam` / `system` / `other` | 垃圾 / 系统 / 其他 | 广告拉群、自动回复与退信 |

---

## 快速开始

### 1. 启动数据库

```bash
# 本地开发（宿主机端口 5434，避开本机原生 PostgreSQL 的 5432）
docker compose -f docker-compose.db.yml up -d
```

### 2. 后端

```bash
cd backend
cp env.example .env         # 填 DEEPSEEK_API_KEY / ARK_API_KEY（可留空，规则层仍可用）
uv sync

# 生成 mock 数据源（确定性，固定 seed 可复现）
uv run python scripts/seed_amazon_mock.py --seed 20261217 --days 90 --threads 300

# 幂等导入（--reset 先清空业务数据）
uv run python scripts/import_amazon_mock.py --reset

# 清洗 + 脱敏 + 切段
uv run python scripts/run_pipeline.py --stage clean

# 机器标注（--with-llm 启用 LLM 层；--no-llm 只用规则层）
uv run python scripts/run_pipeline.py --stage classify --with-llm

# 评测（对比 mock ground truth）
uv run python scripts/run_pipeline.py --stage eval

# 起服务
uv run uvicorn app.main:app --reload --port 8000
```

首次启动会自动创建引导账号：

| 账号 | 密码 | 角色 |
|---|---|---|
| `admin` | `admin123` | admin |
| `reviewer` | `reviewer123` | reviewer |
| `ops` | `ops123` | reviewer |

> 生产环境请立刻改密，并将 `PII_HMAC_KEY` / `JWT_SECRET_KEY` 换成密钥托管注入的强随机值。

### 3. 前端

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000，代理到后端 8000
```

### 4. 一键全栈

```bash
docker compose up -d --build
```

---

## 目录结构（后端）

```
backend/app/
  config.py                     领域与流水线配置
  core/llm.py                   统一 LLM 客户端（schema 校验 + 文件缓存 + 离线模式）
  connectors/                   数据源协议 + Amazon mock connector
  domain/ecom/                  taxonomy.yml / pii_policy.yml / noise_patterns.yml
                                ops_knowledge.yml / prompts/*.md
  models/chat.py                领域模型（Customer/Thread/RawMessage/Segment/LabeledSegment/
                                Product/Order/AdDaily/PiiSpan/PiiToken/ReviewEvent/PipelineRun…）
  services/
    amazon_import.py            幂等导入
    pipeline/{clean,mask,classify,evaluate,orchestrator}.py
    mock/{master,conversations}.py   mock 工厂（含 ground truth）
    knowledge.py rag.py extractor.py training_data.py quiz.py
    reset.py schema_sync.py material_serializer.py
  routers/{chats,search,labeling,admin,quiz,export,knowledge,extractor,custom,filter,materials,auth}.py
backend/scripts/                seed / import / run_pipeline / build_knowledge / reset / eval
backend/tests/                  脱敏清洗、规则分类、判分等单测
```

---

## 常见问题

**Q：没有 LLM Key 能跑吗？**
能。清洗、脱敏、规则分类、内置题库组卷、计算题判分、数据集导出全部离线可用；LLM 只影响标注准确率上限、知识提炼质量与案例题评分。

**Q：怎么接真实亚马逊接口？**
实现 `connectors/base.py` 的 `AmazonConnector` 协议（`fetch_seller/products/buyers/orders/ad_daily/conversations`），在 `config.amazon_connector` 切换，导入脚本与流水线无需改动。

**Q：脱敏后的订单号怎么和订单表对上？**
masked 文本里是 HMAC token；关联关系存在 `staging_conversations.order_ids`（token 列表），订单明文只在内部表 `orders`，不进入 LLM/导出链路。

**Q：重跑会不会覆盖人工结论？**
不会。`label_source='human'` 或状态为 `approved` 的样本在机器标注阶段会被跳过（human_lock）。

**Q：mock 数据能复现吗？**
能。`seed_amazon_mock.py` 固定 seed，`_stats.json` 里记录了每个文件的 sha256；同 seed 重跑逐字节一致。

---

## 端口

| 服务 | 端口 |
|---|---|
| 前端（dev） | 3000 |
| 前端（Docker） | 80 |
| 后端 API | 8000 |
| PostgreSQL（本地 dev） | 5434 |
| PostgreSQL（全栈 compose） | 5435 |
| Swagger | http://localhost:8000/docs |

---

## 许可证

MIT
