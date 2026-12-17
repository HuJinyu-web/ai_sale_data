import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Layers,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react'
import {
  approveSegment,
  batchReview,
  getReviewQueue,
  getReviewStats,
  getSegmentDetail,
  rejectSegment,
} from '../api'
import { QA_QUALITY_LABELS, ScenarioOption, Segment, SegmentDetail } from '../types'
import { cn, formatDateTime, truncate } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'
import { requestLogin } from '../utils/authEvents'
import { useAuth } from '../contexts/AuthContext'

const CONFIDENCE_STYLES = (confidence: number | null) => {
  const value = confidence ?? 0
  if (value >= 0.85) return 'bg-emerald-500/15 text-emerald-400'
  if (value >= 0.5) return 'bg-amber-500/15 text-amber-400'
  return 'bg-rose-500/15 text-rose-400'
}

export default function ReviewCenter() {
  const { isAuthenticated } = useAuth()
  const [stats, setStats] = useState<any>(null)
  const [queue, setQueue] = useState<Segment[]>([])
  const [options, setOptions] = useState<ScenarioOption[]>([])
  const [status, setStatus] = useState('pending')
  const [scenario, setScenario] = useState('')
  const [onlyPii, setOnlyPii] = useState(false)
  const [priority, setPriority] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [detail, setDetail] = useState<SegmentDetail | null>(null)
  const [force, setForce] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  const loadStats = useCallback(async () => {
    try {
      setStats(await getReviewStats())
    } catch (error) {
      console.error(error)
    }
  }, [])

  const loadQueue = useCallback(async () => {
    setLoading(true)
    try {
      const result = await getReviewQueue({
        status,
        scenario: scenario || undefined,
        with_pii: onlyPii || undefined,
        priority: priority ? Number(priority) : undefined,
        page: 1,
        page_size: 50,
      })
      setQueue(result.items)
      setOptions(result.scenario_options)
      if (result.items.length && !result.items.some(i => i.id === activeId)) {
        setActiveId(result.items[0].id)
      }
    } catch (error) {
      console.error(error)
    } finally {
      setLoading(false)
    }
  }, [status, scenario, onlyPii, priority, activeId])

  useEffect(() => {
    loadStats()
  }, [loadStats])

  useEffect(() => {
    loadQueue()
  }, [loadQueue])

  useEffect(() => {
    if (!activeId) {
      setDetail(null)
      return
    }
    getSegmentDetail(activeId).then(setDetail).catch(() => setDetail(null))
  }, [activeId])

  const refresh = async () => {
    await Promise.all([loadStats(), loadQueue()])
  }

  // 审核动作需要登录（后端会 401），未登录时直接引导登录而不是报错
  const requireAuth = () => {
    if (!isAuthenticated) {
      requestLogin()
      return false
    }
    return true
  }

  const handleApprove = async (payload: { scenario?: string; quality?: string; notes?: string; modified_masked_text?: string }) => {
    if (!activeId || !requireAuth()) return
    setBusy(true)
    try {
      await approveSegment(activeId, payload)
      setMessage('已通过并写入金标')
      await refresh()
    } catch (error: any) {
      setMessage(getErrorMessage(error, '操作失败'))
    } finally {
      setBusy(false)
      setTimeout(() => setMessage(null), 2600)
    }
  }

  const handleReject = async () => {
    if (!activeId || !requireAuth()) return
    const reason = window.prompt('拒绝原因（会写入审计）', '噪声样本 / 信息不足')
    if (!reason) return
    setBusy(true)
    try {
      await rejectSegment(activeId, reason)
      setMessage('已拒绝')
      await refresh()
    } catch (error: any) {
      setMessage(getErrorMessage(error, '操作失败'))
    } finally {
      setBusy(false)
      setTimeout(() => setMessage(null), 2600)
    }
  }

  const handleBatch = async (action: 'approve' | 'reject') => {
    if (!selectedIds.length || !requireAuth()) return
    setBusy(true)
    try {
      const result = await batchReview({ ids: selectedIds, action, force })
      setMessage(
        `批量${action === 'approve' ? '通过' : '拒绝'} ${result.processed} 条` +
          (result.blocked.length ? `，${result.blocked.length} 条被拦截（置信度不足）` : ''),
      )
      setSelectedIds([])
      await refresh()
    } catch (error: any) {
      setMessage(getErrorMessage(error, '批量操作失败'))
    } finally {
      setBusy(false)
      setTimeout(() => setMessage(null), 3200)
    }
  }

  const selectableIds = useMemo(() => queue.map(item => item.id), [queue])

  return (
    <div className="h-full flex flex-col bg-dark-800">
      <header className="px-6 py-4 border-b border-dark-600 bg-dark-900/60">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-white">审核中心</h1>
            <p className="text-xs text-gray-500 mt-0.5">
              机器预标注 → 人工确认真伪与质量 → 金标落库（人工定稿不会被重跑覆盖）
            </p>
          </div>
          <button
            onClick={refresh}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-300 hover:text-white"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> 刷新
          </button>
        </div>

        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-6 gap-2 mt-4">
            <StatCard label="待审核" value={stats.by_status?.pending ?? 0} tone="amber" />
            <StatCard label="已通过" value={(stats.by_status?.approved ?? 0) + (stats.by_status?.modified ?? 0)} tone="emerald" />
            <StatCard label="已拒绝" value={stats.by_status?.rejected ?? 0} tone="rose" />
            <StatCard label="已发布金标" value={stats.published ?? 0} tone="sky" />
            <StatCard
              label="人机一致率"
              value={stats.human_agreement == null ? '—' : `${(stats.human_agreement * 100).toFixed(1)}%`}
              tone="violet"
            />
            <StatCard label="脱敏片段" value={stats.pii_spans_total ?? 0} tone="slate" />
          </div>
        )}

        {!isAuthenticated && (
          <div className="mt-3 flex items-center gap-3 px-3 py-2 rounded-lg bg-amber-500/10 border border-amber-500/30">
            <ShieldCheck size={14} className="text-amber-400 flex-shrink-0" />
            <p className="text-[11px] text-amber-200/90">
              审核动作需要登录（每个通过 / 拒绝都会写入审计、记录审核人），当前为只读浏览。
            </p>
            <button
              onClick={requestLogin}
              className="ml-auto px-2.5 py-1 rounded-md text-[11px] bg-amber-500/20 text-amber-200 hover:bg-amber-500/30"
            >
              去登录
            </button>
          </div>
        )}
      </header>

      <div className="flex-1 flex min-h-0">
        {/* 队列 */}
        <div className="w-[380px] flex-shrink-0 border-r border-dark-600 flex flex-col min-h-0">
          <div className="px-3 py-2.5 border-b border-dark-600 space-y-2">
            <div className="flex gap-1.5">
              {[
                { code: 'pending', label: '待审核' },
                { code: 'approved', label: '已通过' },
                { code: 'rejected', label: '已拒绝' },
                { code: 'all', label: '全部' },
              ].map(tab => (
                <button
                  key={tab.code}
                  onClick={() => setStatus(tab.code)}
                  className={cn(
                    'px-2 py-1 rounded-md text-[11px] transition-colors',
                    status === tab.code
                      ? 'bg-accent-primary/20 text-accent-primary'
                      : 'text-gray-400 hover:bg-dark-700',
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <div className="flex gap-1.5">
              <select
                value={scenario}
                onChange={e => setScenario(e.target.value)}
                className="flex-1 px-2 py-1 bg-dark-800 border border-dark-600 rounded text-[11px] text-white"
              >
                <option value="">全部场景</option>
                {options.map(option => (
                  <option key={option.code} value={option.code}>{option.label}</option>
                ))}
              </select>
              <select
                value={priority}
                onChange={e => setPriority(e.target.value)}
                className="px-2 py-1 bg-dark-800 border border-dark-600 rounded text-[11px] text-white"
              >
                <option value="">优先级</option>
                <option value="100">高优先</option>
                <option value="50">普通</option>
                <option value="10">高置信</option>
              </select>
              <button
                onClick={() => setOnlyPii(v => !v)}
                className={cn(
                  'px-2 py-1 rounded text-[11px] border',
                  onlyPii
                    ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                    : 'bg-dark-800 text-gray-400 border-dark-600',
                )}
                title="只看含敏感信息的样本"
              >
                PII
              </button>
            </div>

            <div className="flex items-center gap-2">
              <label className="flex items-center gap-1.5 text-[11px] text-gray-400">
                <input
                  type="checkbox"
                  checked={selectedIds.length === selectableIds.length && selectableIds.length > 0}
                  onChange={e => setSelectedIds(e.target.checked ? selectableIds : [])}
                />
                全选
              </label>
              <label className="flex items-center gap-1 text-[11px] text-gray-500">
                <input type="checkbox" checked={force} onChange={e => setForce(e.target.checked)} />
                force
              </label>
              <div className="flex-1" />
              <button
                onClick={() => handleBatch('approve')}
                disabled={!selectedIds.length || busy}
                className="px-2 py-1 rounded text-[11px] bg-emerald-500/15 text-emerald-400 disabled:opacity-40"
              >
                批量通过
              </button>
              <button
                onClick={() => handleBatch('reject')}
                disabled={!selectedIds.length || busy}
                className="px-2 py-1 rounded text-[11px] bg-rose-500/15 text-rose-400 disabled:opacity-40"
              >
                批量拒绝
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto custom-scrollbar">
            {loading ? (
              <div className="flex justify-center py-10">
                <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-accent-primary" />
              </div>
            ) : queue.length === 0 ? (
              <div className="text-center text-gray-500 py-12 text-xs">没有符合条件的样本</div>
            ) : (
              queue.map(item => (
                <button
                  key={item.id}
                  onClick={() => setActiveId(item.id)}
                  className={cn(
                    'w-full text-left px-3 py-2.5 border-l-2 transition-colors',
                    activeId === item.id
                      ? 'bg-dark-700/70 border-accent-primary'
                      : 'border-transparent hover:bg-dark-700/40',
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(item.id)}
                        onChange={e => {
                          e.stopPropagation()
                          setSelectedIds(prev =>
                            prev.includes(item.id) ? prev.filter(id => id !== item.id) : [...prev, item.id],
                          )
                        }}
                        onClick={e => e.stopPropagation()}
                      />
                      <span className="text-[11px] text-accent-primary truncate">
                        {item.human_scenario_label || item.auto_scenario_label || '未分类'}
                      </span>
                    </div>
                    <span className={cn('text-[10px] px-1.5 py-0.5 rounded', CONFIDENCE_STYLES(item.confidence))}>
                      {((item.confidence ?? 0) * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="text-[11px] text-gray-400 mt-1 line-clamp-2">
                    {truncate(item.auto_summary || item.masked_text, 90)}
                  </p>
                  <div className="flex items-center gap-1.5 mt-1 text-[10px] text-gray-500">
                    <span>{item.turn_count} 轮</span>
                    {item.pii_count > 0 && <span className="text-amber-500">{item.pii_count} PII</span>}
                    {item.priority >= 100 && <span className="text-rose-400">高优先</span>}
                    <span className="ml-auto">{item.label_source}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* 详情 */}
        <div className="flex-1 min-w-0 overflow-y-auto custom-scrollbar p-5">
          {!detail ? (
            <div className="h-full flex items-center justify-center text-gray-500 text-sm">
              <Layers className="mr-2" size={16} /> 从左侧选择一个样本
            </div>
          ) : (
            <SegmentDetailPanel
              detail={detail}
              options={options}
              busy={busy}
              onApprove={handleApprove}
              onReject={handleReject}
            />
          )}
        </div>
      </div>

      {message && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 px-4 py-2 rounded-lg bg-dark-700 border border-dark-600 text-xs text-white shadow-xl">
          {message}
        </div>
      )}
    </div>
  )
}

function StatCard({ label, value, tone }: { label: string; value: number | string; tone: string }) {
  const toneClass: Record<string, string> = {
    amber: 'text-amber-400',
    emerald: 'text-emerald-400',
    rose: 'text-rose-400',
    sky: 'text-sky-400',
    violet: 'text-violet-400',
    slate: 'text-gray-300',
  }
  return (
    <div className="bg-dark-800/80 border border-dark-600 rounded-lg px-3 py-2">
      <p className="text-[10px] text-gray-500">{label}</p>
      <p className={cn('text-lg font-semibold', toneClass[tone] || 'text-white')}>{value}</p>
    </div>
  )
}

function SegmentDetailPanel({
  detail,
  options,
  busy,
  onApprove,
  onReject,
}: {
  detail: SegmentDetail
  options: ScenarioOption[]
  busy: boolean
  onApprove: (payload: { scenario?: string; quality?: string; notes?: string; modified_masked_text?: string }) => void
  onReject: () => void
}) {
  const [scenario, setScenario] = useState(detail.human_scenario || detail.auto_scenario || '')
  const [quality, setQuality] = useState(detail.human_quality || 'high')
  const [notes, setNotes] = useState(detail.human_notes || '')
  const [showOriginal, setShowOriginal] = useState(false)
  const [editedText, setEditedText] = useState(detail.modified_masked_text || '')

  useEffect(() => {
    setScenario(detail.human_scenario || detail.auto_scenario || '')
    setQuality(detail.human_quality || 'high')
    setNotes(detail.human_notes || '')
    setEditedText(detail.modified_masked_text || '')
    setShowOriginal(false)
  }, [detail.id])

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 text-[11px] text-gray-400 flex-wrap">
          <span className="px-1.5 py-0.5 rounded bg-dark-700">#{detail.id}</span>
          <span className="px-1.5 py-0.5 rounded bg-dark-700">{detail.channel}</span>
          <span className="px-1.5 py-0.5 rounded bg-dark-700 uppercase">{detail.language}</span>
          <span className="px-1.5 py-0.5 rounded bg-dark-700">{detail.turn_count} 轮</span>
          {detail.pii_count > 0 && (
            <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 flex items-center gap-1">
              <ShieldCheck size={10} /> {detail.pii_count} 处脱敏
            </span>
          )}
          {detail.reviewed_by && <span className="text-gray-500">审核人 {detail.reviewed_by}</span>}
        </div>
        <button
          onClick={() => setShowOriginal(v => !v)}
          className="px-2 py-1 rounded text-[11px] bg-dark-800 border border-dark-600 text-gray-300"
        >
          {showOriginal ? '看脱敏文本' : '对照原文'}
        </button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-2 max-h-[420px] overflow-y-auto custom-scrollbar">
          {(detail.conversation_json || []).map((turn, index) => (
            <div key={index} className={cn('flex', turn.role === 'agent' ? 'justify-end' : 'justify-start')}>
              <div
                className={cn(
                  'max-w-[85%] rounded-xl px-3 py-2 text-xs leading-relaxed whitespace-pre-wrap',
                  turn.role === 'agent' ? 'bg-accent-primary/15 text-gray-100' : 'bg-dark-700 text-gray-200',
                )}
              >
                {turn.content}
              </div>
            </div>
          ))}
          {showOriginal && (
            <pre className="mt-3 text-[11px] text-amber-300/90 bg-dark-950/60 border border-amber-500/20 rounded-lg p-3 whitespace-pre-wrap">
              {detail.original_text}
            </pre>
          )}
        </div>

        <div className="space-y-3">
          <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-3">
            <p className="text-[11px] text-gray-500 mb-2 flex items-center gap-1">
              <Sparkles size={11} className="text-accent-primary" /> 机器标注
            </p>
            <div className="space-y-1.5 text-[11px] text-gray-300">
              <Row label="场景" value={detail.auto_scenario_label || detail.auto_scenario || '—'} />
              <Row label="情绪" value={detail.auto_sentiment || '—'} />
              <Row label="紧急度" value={detail.auto_urgency || '—'} />
              <Row label="解决状态" value={detail.auto_resolution_status || '—'} />
              <Row label="质量分" value={detail.auto_quality_score?.toString() || '—'} />
              <Row label="置信度" value={`${((detail.confidence ?? 0) * 100).toFixed(0)}%`} />
              <Row label="来源" value={detail.label_source || '—'} />
            </div>
            {(detail.auto_flags || []).length > 0 && (
              <div className="flex flex-wrap gap-1 mt-2">
                {detail.auto_flags.map(flag => (
                  <span key={flag} className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300">
                    {flag}
                  </span>
                ))}
              </div>
            )}
            {detail.auto_summary && (
              <p className="text-[11px] text-gray-400 mt-2 leading-relaxed">{detail.auto_summary}</p>
            )}
          </div>

          {detail.auto_suggested_answer && (
            <div className="bg-dark-900/60 border border-accent-primary/20 rounded-xl p-3">
              <p className="text-[11px] text-accent-primary mb-1">建议回复</p>
              <p className="text-[11px] text-gray-300 leading-relaxed whitespace-pre-wrap">
                {detail.auto_suggested_answer}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-3">
        <p className="text-xs text-gray-300 font-medium">人工判定</p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <label className="text-[11px] text-gray-500 space-y-1">
            场景
            <select
              value={scenario}
              onChange={e => setScenario(e.target.value)}
              className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
            >
              <option value="">未选择</option>
              {options.map(option => (
                <option key={option.code} value={option.code}>{option.label}</option>
              ))}
            </select>
          </label>
          <label className="text-[11px] text-gray-500 space-y-1">
            质量
            <select
              value={quality}
              onChange={e => setQuality(e.target.value)}
              className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
            >
              {Object.entries(QA_QUALITY_LABELS).map(([code, label]) => (
                <option key={code} value={code}>{label}</option>
              ))}
            </select>
          </label>
        </div>

        <label className="block text-[11px] text-gray-500 space-y-1">
          审核备注
          <textarea
            value={notes}
            onChange={e => setNotes(e.target.value)}
            rows={2}
            className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white resize-none"
            placeholder="例如：口径需按 30 天退货窗口修正"
          />
        </label>

        <label className="block text-[11px] text-gray-500 space-y-1">
          人工修订后的脱敏文本（留空表示使用原脱敏文本）
          <textarea
            value={editedText}
            onChange={e => setEditedText(e.target.value)}
            rows={3}
            className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white resize-none font-mono"
            placeholder="BUYER: ...\nAGENT: ..."
          />
        </label>

        <div className="flex items-center justify-end gap-2">
          <button
            onClick={onReject}
            disabled={busy}
            className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs bg-rose-500/15 text-rose-300 hover:bg-rose-500/25 disabled:opacity-40"
          >
            <XCircle size={13} /> 拒绝
          </button>
          <button
            onClick={() =>
              onApprove({
                scenario: scenario || undefined,
                quality,
                notes: notes || undefined,
                modified_masked_text: editedText || undefined,
              })
            }
            disabled={busy}
            className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30 disabled:opacity-40"
          >
            <CheckCircle2 size={13} /> 通过并入库
          </button>
        </div>
      </div>

      {detail.pii_spans?.length > 0 && (
        <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-3">
          <p className="text-[11px] text-gray-500 mb-2 flex items-center gap-1">
            <AlertTriangle size={11} className="text-amber-500" /> 脱敏命中明细
          </p>
          <div className="flex flex-wrap gap-1.5">
            {detail.pii_spans.slice(0, 20).map((span, index) => (
              <span
                key={index}
                className="text-[10px] px-1.5 py-0.5 rounded bg-dark-800 border border-dark-600 text-gray-400"
              >
                {span.pii_type} · {span.strategy} {span.token ? `· ${span.token}` : ''}
              </span>
            ))}
          </div>
        </div>
      )}

      {detail.reviewed_at && (
        <p className="text-[10px] text-gray-500">
          最近审核：{formatDateTime(detail.reviewed_at)} · {detail.reviewed_by}
          <ChevronRight size={10} className="inline" />
        </p>
      )}
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-gray-500">{label}</span>
      <span className="text-gray-200">{value}</span>
    </div>
  )
}
