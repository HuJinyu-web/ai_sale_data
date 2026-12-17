import axios from 'axios'
import type {
  Message,
  OpsDomain,
  PaginatedResponse,
  Quiz,
  QuizAttempt,
  ScenarioOption,
  SearchResult,
  Segment,
  SegmentDetail,
  Thread,
} from './types'

const api = axios.create({
  baseURL: '/api',
  timeout: 120000,
})

api.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      window.dispatchEvent(new Event('auth:unauthorized'))
    }
    return Promise.reject(error)
  },
)

export default api

// ─────────────── 会话工作台 ───────────────

export async function getThreads(params: {
  page?: number
  page_size?: number
  search?: string
  channel?: string
  scenario?: string
  review_status?: string
  has_order?: boolean
}): Promise<PaginatedResponse<Thread>> {
  const { data } = await api.get('/chats/threads', { params })
  return data
}

export async function getThread(threadId: string): Promise<Thread> {
  const { data } = await api.get(`/chats/threads/${encodeURIComponent(threadId)}`)
  return data
}

export async function getMessages(
  threadId: string,
  params: { page?: number; page_size?: number; before_time?: number; include_raw?: boolean } = {},
): Promise<PaginatedResponse<Message>> {
  const { data } = await api.get(`/chats/messages/${encodeURIComponent(threadId)}`, { params })
  return data
}

export async function getMessageContext(
  messageId: number,
  contextSize = 25,
  includeRaw = false,
): Promise<{ target_message_id: number; thread_id: string; items: Message[]; total: number }> {
  const { data } = await api.get(`/chats/context/${messageId}`, {
    params: { context_size: contextSize, include_raw: includeRaw },
  })
  return data
}

export async function getOrder(orderId: string) {
  const { data } = await api.get(`/chats/orders/${encodeURIComponent(orderId)}`)
  return data
}

export async function getOverview() {
  const { data } = await api.get('/chats/overview')
  return data as {
    threads: number
    messages: number
    customers: number
    published: number
    by_channel: Record<string, number>
    by_scenario: Record<string, number>
    by_review_status: Record<string, number>
    scenario_labels: Record<string, string>
  }
}

// ─────────────── 搜索 ───────────────

export async function searchMessages(params: {
  q: string
  page?: number
  page_size?: number
  thread_id?: string
  sender_type?: string
}): Promise<{ items: SearchResult[]; total: number; page: number; page_size: number; has_more: boolean }> {
  const { data } = await api.get('/search/messages', { params })
  return data
}

// ─────────────── 审核中心 ───────────────

export async function getReviewQueue(params: {
  status?: string
  scenario?: string
  min_confidence?: number
  max_confidence?: number
  priority?: number
  with_pii?: boolean
  label_source?: string
  page?: number
  page_size?: number
}): Promise<{
  items: Segment[]
  total: number
  page: number
  page_size: number
  has_more: boolean
  scenario_options: ScenarioOption[]
}> {
  const { data } = await api.get('/labeling/queue', { params })
  return data
}

export async function getSegmentDetail(segmentId: number): Promise<SegmentDetail> {
  const { data } = await api.get(`/labeling/segments/${segmentId}`)
  return data
}

export async function approveSegment(
  segmentId: number,
  payload: { scenario?: string; quality?: string; notes?: string; modified_masked_text?: string },
) {
  const { data } = await api.post(`/labeling/segments/${segmentId}/approve`, payload)
  return data
}

export async function rejectSegment(segmentId: number, reason: string) {
  const { data } = await api.post(`/labeling/segments/${segmentId}/reject`, { reason })
  return data
}

export async function batchReview(payload: {
  ids: number[]
  action: 'approve' | 'reject'
  scenario?: string
  quality?: string
  reason?: string
  force?: boolean
}) {
  const { data } = await api.post('/labeling/batch', payload)
  return data as { processed: number; blocked: number[]; blocked_reason: string }
}

export async function getReviewStats() {
  const { data } = await api.get('/labeling/stats')
  return data as {
    total: number
    by_status: Record<string, number>
    by_scenario: Record<string, number>
    scenario_labels: Record<string, string>
    by_label_source: Record<string, number>
    confidence: { threshold: number; high: number; low: number }
    pii_spans_total: number
    human_agreement: number | null
    human_reviewed: number
    published: number
  }
}

export async function getPublished(params: { scenario?: string; quality?: string; page?: number; page_size?: number }) {
  const { data } = await api.get('/labeling/published', { params })
  return data
}

// ─────────────── 流水线 / 同步 ───────────────

export async function syncFromAmazon(payload: { reset?: boolean; source_dir?: string } = {}) {
  const { data } = await api.post('/admin/sync', payload)
  return data
}

export async function runPipeline(stage: 'clean' | 'classify' | 'run', payload: {
  use_llm?: boolean
  limit?: number
  thread_id?: string
} = {}) {
  const path = stage === 'run' ? '/admin/pipeline/run' : `/admin/pipeline/${stage}`
  const { data } = await api.post(path, payload)
  return data
}

export async function getFunnel() {
  const { data } = await api.get('/admin/funnel')
  return data
}

export async function getBusinessOverview() {
  const { data } = await api.get('/admin/business')
  return data as {
    products: number
    orders: number
    returns: number
    gmv: number
    refunds: number
    net_revenue: number
    ad_spend: number
    ad_sales: number
    acos: number
    tacos: number
    return_rate: number
  }
}

export async function getRuns(limit = 10) {
  const { data } = await api.get('/admin/runs', { params: { limit } })
  return data as Array<{
    id: number
    stage: string
    status: string
    stats: Record<string, unknown>
    started_at: string
    finished_at: string | null
    error: string | null
  }>
}

export async function runEvaluation() {
  const { data } = await api.post('/admin/evaluate')
  return data
}

export async function getLastEvaluation() {
  const { data } = await api.get('/admin/evaluate/last')
  return data as { report: any; created_at?: string }
}

// ─────────────── 知识库 / Copilot ───────────────

export async function getKnowledgeStats() {
  const { data } = await api.get('/knowledge/stats')
  return data as { chunks: number; with_embedding: number; by_scenario: Record<string, number> }
}

export async function buildKnowledge(payload: { min_quality?: string; limit?: number; with_embedding?: boolean }) {
  const { data } = await api.post('/knowledge/build', payload)
  return data
}

export async function askCopilot(payload: { question: string; scenario?: string; top_k?: number }) {
  const { data } = await api.post('/knowledge/ask', payload)
  return data as {
    answer: string
    citations: Array<{ ref: string; segment_id: number | null; thread_id: string | null; scenario: string | null; snippet: string }>
    chunks: Array<{ id: number; content: string; scenario: string | null }>
    used_llm: boolean
  }
}

// ─────────────── 知识提炼 ───────────────

export interface Article {
  id: number
  scene: string
  scenario: string | null
  scenario_label: string | null
  customer_says: string | null
  recommended_response: string | null
  key_points: string[]
  confidence: number
  is_verified: boolean
  source_segment_id: number | null
  created_at: string | null
}

export async function buildArticles(payload: { min_quality?: string; limit?: number; use_llm?: boolean }) {
  const { data } = await api.post('/extractor/build', payload)
  return data
}

export async function getArticles(params: { scenario?: string; verified?: boolean; limit?: number }) {
  const { data } = await api.get('/extractor/articles', { params })
  return data as { items: Article[]; total: number }
}

export async function updateArticle(id: number, payload: Partial<{ recommended_response: string; key_points: string[]; is_verified: boolean }>) {
  const { data } = await api.post(`/extractor/articles/${id}`, payload)
  return data
}

export async function deleteArticle(id: number) {
  const { data } = await api.delete(`/extractor/articles/${id}`)
  return data
}

// ─────────────── 数据集导出 ───────────────

export async function getExportFormats() {
  const { data } = await api.get('/export/formats')
  return data as {
    formats: Array<{ code: string; label: string }>
    scenarios: ScenarioOption[]
    qualities: Array<{ code: string; label: string }>
  }
}

export async function previewDataset(payload: {
  format: string
  scenarios?: string[]
  qualities?: string[]
  language?: string
  limit?: number
}) {
  const { data } = await api.post('/export/preview', payload)
  return data as { manifest: Record<string, any>; sample: any[] }
}

export async function buildDataset(payload: {
  format: string
  scenarios?: string[]
  qualities?: string[]
  language?: string
  limit?: number
}) {
  const { data } = await api.post('/export/dataset', payload)
  return data as { manifest: Record<string, any>; records: any[] }
}

export async function downloadDataset(payload: {
  format: string
  scenarios?: string[]
  qualities?: string[]
  limit?: number
}) {
  const response = await api.post('/export/download', payload, { responseType: 'blob' })
  return response
}

// ─────────────── 自定义样本 ───────────────

export async function getCustomSamples(params: { scenario?: string; page?: number; page_size?: number }) {
  const { data } = await api.get('/custom/list', { params })
  return data
}

export async function createCustomSample(payload: {
  title?: string
  description?: string
  scenario: string
  quality: string
  tags?: string[]
  conversation_json: Array<{ role: string; content: string }>
}) {
  const { data } = await api.post('/custom', payload)
  return data
}

export async function deleteCustomSample(id: number) {
  const { data } = await api.delete(`/custom/${id}`)
  return data
}

// ─────────────── 运营考核 ───────────────

export async function getOpsDomains(): Promise<OpsDomain[]> {
  const { data } = await api.get('/quiz/domains')
  return data
}

export async function generateQuiz(payload: { domain: string; count: number; use_llm?: boolean }): Promise<Quiz> {
  const { data } = await api.post('/quiz/generate', payload)
  return data
}

export async function getQuiz(quizId: number): Promise<Quiz> {
  const { data } = await api.get(`/quiz/${quizId}`)
  return data
}

export async function listQuizzes(): Promise<{ items: Quiz[] }> {
  const { data } = await api.get('/quiz/list')
  return data
}

export async function submitQuiz(quizId: number, answers: Record<string, string | number>): Promise<QuizAttempt> {
  const { data } = await api.post(`/quiz/${quizId}/submit`, { answers })
  return data
}

export async function getQuizStats() {
  const { data } = await api.get('/quiz/stats')
  return data as {
    quizzes: number
    attempts: number
    avg_total_score: number | null
    avg_objective_score: number | null
  }
}

// ─────────────── 领域字典 ───────────────

export async function getTaxonomy(): Promise<{ scenarios: Array<ScenarioOption & { description?: string }>; flags: string[] }> {
  const { data } = await api.get('/filter/taxonomy')
  return data
}

export async function previewMask(text: string) {
  const { data } = await api.post('/filter/preview', { text })
  return data as {
    cleaned: string
    dropped: boolean
    drop_reason: string | null
    masked: string
    pii_types: string[]
    hits: Array<{ pii_type: string; start_offset: number; end_offset: number; strategy: string; token?: string | null }>
    order_refs: string[]
  }
}

// ─────────────── 素材库 ───────────────

export interface FolderData {
  id: number
  name: string
  category?: string
  folder_id?: number | null
  parent_folder_id?: number | null
  file_count?: number
  created_at: string
}

export interface GetMaterialsParams {
  page?: number
  page_size?: number
  category?: string
  search?: string
  tag?: string
  folder_id?: number | null
  all_folders?: boolean
}

export async function getMaterials(params: GetMaterialsParams = {}) {
  const { data } = await api.get('/materials/list', { params })
  return data as {
    items: any[]
    total: number
    page: number
    page_size: number
    has_more: boolean
  }
}

export async function getMaterialsStatus() {
  const { data } = await api.get('/materials/status')
  return data as { configured: boolean; bucket?: string | null; region?: string | null }
}

export async function getMaterialStats() {
  const { data } = await api.get('/materials/stats/summary')
  return data
}

export async function getMaterialPresignedUploadUrl(filename: string, content_type: string, category: string) {
  const { data } = await api.get('/materials/upload/presigned-url', {
    params: { filename, content_type, category },
  })
  return data as { upload_url: string; object_key: string; expires_in: number }
}

export async function recordMaterialUpload(payload: {
  filename: string
  stored_name: string
  file_size: number
  file_type: string
  category: string
  title?: string
  description?: string
  tags?: string[]
  oss_key?: string
  folder_id?: number | null
}) {
  const { data } = await api.post('/materials/upload', payload)
  return data
}

export async function proxyUploadMaterial(
  file: File,
  category: string,
  title?: string,
  folderId?: number | null,
): Promise<any> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('category', category)
  if (title) formData.append('title', title)
  if (folderId != null) formData.append('folder_id', String(folderId))
  const { data } = await api.post('/materials/upload/proxy', formData)
  return data
}

export async function getMaterialPreviewUrl(materialId: number) {
  const { data } = await api.get(`/materials/${materialId}/preview`)
  return data as { url: string; filename: string; file_type: string; expires_in: number }
}

export async function getMaterialDownloadUrl(materialId: number) {
  const { data } = await api.get(`/materials/${materialId}/download`)
  return data as { url: string; filename: string; file_type: string; expires_in: number }
}

export async function deleteMaterial(materialId: number) {
  const { data } = await api.delete(`/materials/${materialId}`)
  return data
}

export async function updateMaterial(
  materialId: number,
  payload: { filename?: string; title?: string; description?: string; remark?: string; tags?: string[]; category?: string },
) {
  const { data } = await api.put(`/materials/${materialId}`, payload)
  return data
}

export async function maskMaterial(materialId: number) {
  const { data } = await api.post(`/materials/${materialId}/mask`)
  return data
}

export async function manualMaskMaterial(materialId: number, blob: Blob, regions?: string): Promise<any> {
  const formData = new FormData()
  formData.append('file', blob, 'masked.png')
  if (regions) formData.append('regions', regions)
  const { data } = await api.post(`/materials/${materialId}/mask/manual`, formData)
  return data
}

export async function getMaterialTags(category?: string) {
  const { data } = await api.get('/materials/tags', { params: category ? { category } : undefined })
  return data as Array<{ name: string; count: number }>
}

export async function batchTagMaterials(payload: { material_ids: number[]; add_tags?: string[]; remove_tags?: string[] }) {
  const { data } = await api.post('/materials/batch-tag', payload)
  return data
}

export async function getFolders(category?: string, parentFolderId?: number | null) {
  const { data } = await api.get('/materials/folders/list', {
    params: { category: category || undefined, folder_id: parentFolderId ?? undefined },
  })
  return data as FolderData[]
}

export async function createFolder(name: string, category?: string, parentFolderId?: number | null) {
  const { data } = await api.post('/materials/folder', {
    name,
    category: category || 'product_image',
    parent_folder_id: parentFolderId ?? null,
  })
  return data
}

export async function renameFolder(folderId: number, name: string) {
  const { data } = await api.put(`/materials/folder/${folderId}`, { name })
  return data
}

export async function deleteFolder(folderId: number) {
  const { data } = await api.delete(`/materials/folder/${folderId}`)
  return data
}

export async function moveMaterial(materialId: number, folderId: number | null) {
  const { data } = await api.put(`/materials/${materialId}/move`, { folder_id: folderId })
  return data
}

export async function previewMaterialsRag(category?: string) {
  const { data } = await api.post('/materials/export/rag/preview', { category })
  return data
}

export async function exportMaterialsRag(category?: string, limit?: number) {
  const { data } = await api.post('/materials/export/rag', { category, limit })
  return data as { blob: Blob; tosKey: string | null }
}