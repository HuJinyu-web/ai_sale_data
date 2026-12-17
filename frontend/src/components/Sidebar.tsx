import { useCallback, useEffect, useState } from 'react'
import { Search, Filter, MessageCircle, Package, Star, RotateCcw } from 'lucide-react'
import { getThreads, getTaxonomy } from '../api'
import { CHANNEL_LABELS, Thread } from '../types'
import { cn, formatTime, truncate } from '../utils'

interface SidebarProps {
  selectedThread: Thread | null
  onSelectThread: (thread: Thread) => void
}

const CHANNEL_ICONS: Record<string, any> = {
  amazon_message: MessageCircle,
  amazon_review: Star,
  return_request: RotateCcw,
}

const REVIEW_STATUS_LABELS: Record<string, { label: string; className: string }> = {
  pending: { label: '待审核', className: 'bg-amber-500/15 text-amber-400' },
  approved: { label: '已通过', className: 'bg-emerald-500/15 text-emerald-400' },
  rejected: { label: '已拒绝', className: 'bg-rose-500/15 text-rose-400' },
  modified: { label: '已修订', className: 'bg-sky-500/15 text-sky-400' },
}

export default function Sidebar({ selectedThread, onSelectThread }: SidebarProps) {
  const [threads, setThreads] = useState<Thread[]>([])
  const [loading, setLoading] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')
  const [channel, setChannel] = useState<string>('')
  const [scenario, setScenario] = useState<string>('')
  const [total, setTotal] = useState(0)
  const [scenarios, setScenarios] = useState<Array<{ code: string; label: string }>>([])
  const [showFilters, setShowFilters] = useState(false)

  useEffect(() => {
    getTaxonomy()
      .then(data => setScenarios(data.scenarios))
      .catch(() => setScenarios([]))
  }, [])

  const loadThreads = useCallback(async () => {
    setLoading(true)
    try {
      const result = await getThreads({
        page: 1,
        page_size: 80,
        search: searchQuery || undefined,
        channel: channel || undefined,
        scenario: scenario || undefined,
      })
      setThreads(result.items)
      setTotal(result.total)
    } catch (error) {
      console.error('Failed to load threads:', error)
    } finally {
      setLoading(false)
    }
  }, [searchQuery, channel, scenario])

  useEffect(() => {
    const timer = setTimeout(loadThreads, 250)
    return () => clearTimeout(timer)
  }, [loadThreads])

  return (
    <aside className="w-full h-full bg-dark-900 border-r border-dark-600 flex flex-col overflow-hidden">
      <div className="p-4 border-b border-dark-600 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-white">会话工作台</h2>
          <button
            onClick={() => setShowFilters(v => !v)}
            className={cn(
              'p-1.5 rounded-lg transition-colors',
              showFilters ? 'bg-accent-primary/20 text-accent-primary' : 'text-gray-400 hover:text-white hover:bg-dark-700',
            )}
            title="筛选"
          >
            <Filter size={16} />
          </button>
        </div>

        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" size={16} />
          <input
            type="text"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder="搜索主题 / 买家 / 订单号"
            className="w-full pl-9 pr-3 py-2 bg-dark-800 border border-dark-600 rounded-lg text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent-primary/50"
          />
        </div>

        {showFilters && (
          <div className="space-y-2 animate-fade-in">
            <select
              value={channel}
              onChange={e => setChannel(e.target.value)}
              className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded-lg text-xs text-white focus:outline-none"
            >
              <option value="">全部渠道</option>
              {Object.entries(CHANNEL_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            <select
              value={scenario}
              onChange={e => setScenario(e.target.value)}
              className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded-lg text-xs text-white focus:outline-none"
            >
              <option value="">全部场景</option>
              {scenarios.map(item => (
                <option key={item.code} value={item.code}>{item.label}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar">
        {loading ? (
          <div className="flex items-center justify-center h-32">
            <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-accent-primary" />
          </div>
        ) : threads.length === 0 ? (
          <div className="text-center text-gray-500 py-12 text-sm">暂无会话</div>
        ) : (
          threads.map(thread => (
            <ThreadItem
              key={thread.id}
              thread={thread}
              isSelected={selectedThread?.thread_id === thread.thread_id}
              onClick={() => onSelectThread(thread)}
            />
          ))
        )}
      </div>

      <div className="p-3 border-t border-dark-600 text-xs text-gray-500 text-center">
        共 {total} 个会话
      </div>
    </aside>
  )
}

function ThreadItem({ thread, isSelected, onClick }: { thread: Thread; isSelected: boolean; onClick: () => void }) {
  const Icon = CHANNEL_ICONS[thread.channel] || MessageCircle
  const status = thread.review_status ? REVIEW_STATUS_LABELS[thread.review_status] : null

  return (
    <button
      onClick={onClick}
      className={cn(
        'w-full px-3 py-3 flex gap-3 transition-all border-l-2',
        isSelected
          ? 'bg-dark-700/70 border-accent-primary'
          : 'border-transparent hover:bg-dark-700/40',
      )}
    >
      <div className="w-9 h-9 rounded-lg bg-dark-700 flex items-center justify-center flex-shrink-0">
        <Icon size={16} className="text-accent-primary" />
      </div>

      <div className="flex-1 min-w-0 text-left">
        <div className="flex items-center justify-between gap-2">
          <span className={cn('text-sm font-medium truncate', isSelected ? 'text-white' : 'text-gray-200')}>
            {truncate(thread.subject || thread.display_name || thread.thread_id, 22)}
          </span>
          {thread.last_time && (
            <span className="text-[10px] text-gray-500 flex-shrink-0">{formatTime(thread.last_time)}</span>
          )}
        </div>

        <p className="text-xs text-gray-500 truncate mt-0.5">{truncate(thread.last_message, 26) || '暂无消息'}</p>

        <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-dark-700 text-gray-400">
            {CHANNEL_LABELS[thread.channel] || thread.channel}
          </span>
          {thread.scenario_label && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent-primary/15 text-accent-primary">
              {thread.scenario_label}
            </span>
          )}
          {thread.related_order_id && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-dark-700 text-gray-400 flex items-center gap-1">
              <Package size={9} /> 关联订单
            </span>
          )}
          {status && (
            <span className={cn('text-[10px] px-1.5 py-0.5 rounded', status.className)}>{status.label}</span>
          )}
        </div>
      </div>
    </button>
  )
}
