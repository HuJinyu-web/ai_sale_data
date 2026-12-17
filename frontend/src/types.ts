// ─────────── 会话（Amazon 买家消息线程） ───────────
export interface Thread {
  id: number
  thread_id: string
  channel: 'amazon_message' | 'amazon_review' | 'return_request' | string
  marketplace: string
  language: string
  subject: string | null
  buyer_hash: string | null
  display_name: string | null
  related_order_id: string | null
  order_status: string | null
  last_message: string | null
  last_time: number | null
  message_count: number
  status: string | null
  scenario: string | null
  scenario_label: string | null
  review_status: string | null
}

// ─────────── 消息 ───────────
export interface Message {
  id: number
  external_id: string | null
  thread_id: string
  sender_type: 'customer' | 'agent' | 'system' | 'bot' | string
  sender_name: string | null
  content: string | null
  raw_content: string | null
  content_type: string
  timestamp: number
  subject: string | null
  pii_types: string[]
  order_ids: string[]
}

export interface SearchResult {
  id: number
  thread_id: string
  thread_subject: string | null
  sender_type: string
  sender_name: string | null
  content: string | null
  timestamp: number
  highlight: string | null
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  has_more: boolean
}

// ─────────── 审核样本 ───────────
export interface Segment {
  id: number
  thread_id: string
  channel: string
  marketplace: string
  language: string
  order_ids: string[]
  pii_count: number
  masked_text: string | null
  turn_count: number
  auto_scenario: string | null
  auto_scenario_label: string | null
  auto_secondary_scenarios: string[]
  auto_sentiment: string | null
  auto_urgency: string | null
  auto_resolution_status: string | null
  auto_quality_score: number | null
  auto_flags: string[]
  auto_summary: string | null
  auto_suggested_answer: string | null
  confidence: number | null
  label_source: string | null
  priority: number
  status: 'pending' | 'approved' | 'rejected' | 'modified' | string
  human_scenario: string | null
  human_scenario_label: string | null
  human_quality: string | null
  human_notes: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  start_time: number | null
  end_time: number | null
}

export interface SegmentDetail extends Segment {
  original_text: string | null
  conversation_json: Array<{ role: string; content: string; msg_id?: number; timestamp?: number }>
  pii_spans: Array<{ pii_type: string; start_offset: number; end_offset: number; strategy: string; token?: string | null }>
  modified_masked_text: string | null
}

export interface ScenarioOption {
  code: string
  label: string
}

// ─────────── 素材 ───────────
export type MaterialCategory = 'product_image' | 'listing' | 'compliance_cert' | 'logistics_screenshot' | 'folder'

export interface Material {
  id: number
  filename: string
  stored_name: string
  file_size: number
  file_type: string
  category: MaterialCategory | string
  title: string | null
  description: string | null
  remark: string | null
  tags: string[]
  uploaded_by: string | null
  download_count: number
  oss_key: string | null
  source_material_id: number | null
  is_pre_masked: boolean
  folder_id: number | null
  bound_student_id?: number | null
  bound_student_name?: string | null
  created_at: string
}

// ─────────── 运营考核 ───────────
export type QuestionType = 'choice' | 'calc' | 'case'

export interface QuizQuestion {
  id: string
  seq?: number
  type: QuestionType
  domain: string
  difficulty?: string
  stem: string
  options?: string[]
  standard_answer?: number | number[] | string | null
  tolerance?: number
  unit?: string
  explanation?: string
  reference_answer?: string
  rubric?: string[]
}

export interface Quiz {
  id: number
  title: string
  domain: string
  domain_label: string
  question_count: number
  difficulty_mix: Record<string, number>
  generated_by: string
  status: string
  created_at: string
  questions?: QuizQuestion[]
}

export interface GradeResultItem {
  id: string
  seq?: number
  type: QuestionType
  domain?: string
  score: number
  detail?: string
  answer?: unknown
  standard_answer?: unknown
  reference_answer?: string
  explanation?: string
}

export interface QuizAttempt {
  attempt_id: number
  auto_score: number
  ai_total_score: number
  evaluation: {
    results: GradeResultItem[]
    summary: {
      objective_avg: number
      case_avg: number
      total_avg: number
      question_count: number
    }
  }
}

export interface OpsDomain {
  code: string
  label: string
  description: string | null
}

export const CHANNEL_LABELS: Record<string, string> = {
  amazon_message: '买家消息',
  amazon_review: '商品评价',
  return_request: '退货请求',
}

export const QA_QUALITY_LABELS: Record<string, string> = {
  high: '高质量',
  medium: '中质量',
  low: '低质量',
}
