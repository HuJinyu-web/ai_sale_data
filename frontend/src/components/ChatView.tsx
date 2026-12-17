import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Eye, EyeOff, Mail, Package, RefreshCw, ShieldCheck } from 'lucide-react'
import { getMessages, getOrder } from '../api'
import { CHANNEL_LABELS, Message, Thread } from '../types'
import { cn, formatDateTime, truncate } from '../utils'

interface ChatViewProps {
  thread: Thread
  targetMessageId: number | null
  onTargetReached?: () => void
}

export default function ChatView({ thread, targetMessageId, onTargetReached }: ChatViewProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [loading, setLoading] = useState(true)
  const [includeRaw, setIncludeRaw] = useState(false)
  const [order, setOrder] = useState<any>(null)
  const targetRef = useRef<HTMLDivElement | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const result = await getMessages(thread.thread_id, { page: 1, page_size: 200, include_raw: includeRaw })
      setMessages(result.items)
    } catch (error) {
      console.error('Failed to load messages:', error)
      setMessages([])
    } finally {
      setLoading(false)
    }
  }, [thread.thread_id, includeRaw])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!thread.related_order_id) {
      setOrder(null)
      return
    }
    getOrder(thread.related_order_id)
      .then(setOrder)
      .catch(() => setOrder(null))
  }, [thread.related_order_id])

  useEffect(() => {
    if (targetMessageId && targetRef.current) {
      targetRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
      onTargetReached?.()
    }
  }, [targetMessageId, messages, onTargetReached])

  const piiTotal = messages.reduce((acc, m) => acc + (m.pii_types?.length || 0), 0)

  return (
    <div className="h-full flex flex-col bg-dark-800">
      {/* Header */}
      <header className="px-6 py-4 border-b border-dark-600 bg-dark-900/60 backdrop-blur">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-base font-semibold text-white truncate">
              {thread.subject || '(无主题)'}
            </h1>
            <div className="flex items-center gap-2 mt-1.5 flex-wrap text-[11px]">
              <span className="px-1.5 py-0.5 rounded bg-accent-primary/15 text-accent-primary">
                {CHANNEL_LABELS[thread.channel] || thread.channel}
              </span>
              <span className="px-1.5 py-0.5 rounded bg-dark-700 text-gray-400">{thread.marketplace}</span>
              <span className="px-1.5 py-0.5 rounded bg-dark-700 text-gray-400 uppercase">{thread.language}</span>
              {thread.scenario_label && (
                <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400">{thread.scenario_label}</span>
              )}
              {piiTotal > 0 && (
                <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 flex items-center gap-1">
                  <ShieldCheck size={10} /> {piiTotal} 处已脱敏
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            <button
              onClick={() => setIncludeRaw(v => !v)}
              className={cn(
                'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition-colors border',
                includeRaw
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  : 'bg-dark-800 text-gray-400 border-dark-600 hover:text-white',
              )}
              title="审核人员可临时查看原文（默认始终显示脱敏文本）"
            >
              {includeRaw ? <Eye size={13} /> : <EyeOff size={13} />}
              {includeRaw ? '显示原文' : '仅脱敏文本'}
            </button>
            <button
              onClick={load}
              className="p-1.5 rounded-lg bg-dark-800 border border-dark-600 text-gray-400 hover:text-white transition-colors"
              title="刷新"
            >
              <RefreshCw size={14} />
            </button>
          </div>
        </div>

        {order && (
          <div className="mt-3 flex items-center gap-3 text-xs bg-dark-800/80 border border-dark-600 rounded-lg px-3 py-2">
            <Package size={13} className="text-accent-primary" />
            <span className="text-gray-300">{truncate(order.order_id, 20)}</span>
            <span className="px-1.5 py-0.5 rounded bg-dark-700 text-gray-400">{order.status}</span>
            <span className="text-gray-400">{order.sku}</span>
            <span className="text-gray-300">${order.amount_usd}</span>
            {order.is_return && (
              <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-400">
                退货 · ${order.refund_amount}
              </span>
            )}
          </div>
        )}
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto custom-scrollbar px-6 py-5 space-y-4">
        {loading ? (
          <div className="flex items-center justify-center h-32">
            <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-accent-primary" />
          </div>
        ) : messages.length === 0 ? (
          <div className="text-center text-gray-500 py-16 text-sm">该会话没有可展示的消息</div>
        ) : (
          messages.map(msg => (
            <div key={msg.id} ref={msg.id === targetMessageId ? targetRef : undefined}>
              <MessageBubble message={msg} includeRaw={includeRaw} />
            </div>
          ))
        )}
      </div>
    </div>
  )
}

function MessageBubble({ message, includeRaw }: { message: Message; includeRaw: boolean }) {
  const isCustomer = message.sender_type === 'customer'
  const isSystem = message.sender_type === 'system'

  if (isSystem) {
    return (
      <div className="flex justify-center">
        <div className="text-[11px] text-gray-500 bg-dark-900/60 px-3 py-1 rounded-full flex items-center gap-1.5">
          <AlertTriangle size={10} /> {truncate(message.content, 120)}
        </div>
      </div>
    )
  }

  return (
    <div className={cn('flex gap-3', isCustomer ? 'justify-start' : 'justify-end')}>
      {isCustomer && (
        <div className="w-8 h-8 rounded-full bg-gradient-to-br from-sky-500 to-indigo-500 flex items-center justify-center text-[11px] font-bold text-white flex-shrink-0">
          {(message.sender_name || 'B').charAt(0).toUpperCase()}
        </div>
      )}

      <div className={cn('max-w-[70%] min-w-0', !isCustomer && 'items-end')}>
        <div className={cn('flex items-center gap-2 mb-1 text-[10px] text-gray-500', !isCustomer && 'justify-end')}>
          <span>{message.sender_name || (isCustomer ? 'Buyer' : 'HomeLoom Support')}</span>
          <span>{formatDateTime(message.timestamp)}</span>
          {message.content_type === 'review' && (
            <span className="px-1 rounded bg-amber-500/15 text-amber-400">评价</span>
          )}
        </div>

        <div
          className={cn(
            'rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap break-words',
            isCustomer
              ? 'bg-dark-700 text-gray-100 rounded-tl-sm'
              : 'bg-accent-primary/15 text-gray-100 border border-accent-primary/20 rounded-tr-sm',
          )}
        >
          {includeRaw && message.raw_content ? message.raw_content : message.content}
        </div>

        {(message.pii_types?.length > 0 || message.order_ids?.length > 0) && (
          <div className={cn('flex items-center gap-1.5 mt-1 flex-wrap', !isCustomer && 'justify-end')}>
            {message.pii_types.map(type => (
              <span key={type} className="text-[10px] px-1.5 py-0.5 rounded bg-dark-700 text-gray-500">
                {type}
              </span>
            ))}
            {includeRaw && message.pii_types?.length > 0 && (
              <span className="text-[10px] text-amber-500 flex items-center gap-1">
                <Mail size={9} /> 原文含敏感信息
              </span>
            )}
          </div>
        )}
      </div>

      {!isCustomer && (
        <div className="w-8 h-8 rounded-full bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center text-[11px] font-bold text-white flex-shrink-0">
          H
        </div>
      )}
    </div>
  )
}
