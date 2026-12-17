import { useEffect, useRef, useState } from 'react'
import { Bot, Loader2, Send, User, Quote, Sparkles } from 'lucide-react'
import { askCopilot, getKnowledgeStats, getTaxonomy } from '../api'
import { cn } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: Array<{ ref: string; segment_id: number | null; thread_id: string | null; scenario: string | null; snippet: string }>
  usedLlm?: boolean
}

const SUGGESTIONS = [
  '买家说没收到货但物流显示已签收，应该怎么回复？',
  '深色床品掉色被投诉，按政策应该退款还是换货？',
  '买家要求退货但已超过 30 天，口径怎么给？',
  'OEKO-TEX 认证被问到，标准回复是什么？',
]

export default function AIChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [scenario, setScenario] = useState('')
  const [scenarios, setScenarios] = useState<Array<{ code: string; label: string }>>([])
  const [stats, setStats] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    getTaxonomy().then(data => setScenarios(data.scenarios)).catch(() => undefined)
    getKnowledgeStats().then(setStats).catch(() => undefined)
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const ask = async (question: string) => {
    const trimmed = question.trim()
    if (!trimmed || loading) return
    setInput('')
    setMessages(prev => [...prev, { role: 'user', content: trimmed }])
    setLoading(true)
    try {
      const result = await askCopilot({ question: trimmed, scenario: scenario || undefined, top_k: 6 })
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: result.answer, citations: result.citations, usedLlm: result.used_llm },
      ])
    } catch (error: any) {
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: `请求失败：${getErrorMessage(error, '请稍后重试')}` },
      ])
    } finally {
      setLoading(false)
    }
  }

  const labelOf = (code: string | null) => {
    if (!code) return '未知场景'
    return scenarios.find(item => item.code === code)?.label || code
  }

  return (
    <div className="h-full flex flex-col bg-dark-800">
      <header className="px-6 py-4 border-b border-dark-600 bg-dark-900/60 space-y-3">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-white">运营 Copilot</h1>
            <p className="text-xs text-gray-500 mt-0.5">
              基于审核通过的金标知识块回答，强制带引用；证据不足会明确说明
            </p>
          </div>
          {stats && (
            <div className="flex gap-2 text-[11px]">
              <span className="px-2 py-1 rounded bg-dark-900 border border-dark-600 text-gray-400">
                知识块 {stats.chunks}
              </span>
              <span className="px-2 py-1 rounded bg-dark-900 border border-dark-600 text-emerald-400">
                向量化 {stats.with_embedding}
              </span>
            </div>
          )}
        </div>
        <div className="flex items-center gap-2">
          <select
            value={scenario}
            onChange={e => setScenario(e.target.value)}
            className="px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-[11px] text-white"
          >
            <option value="">全部场景</option>
            {scenarios.map(item => (
              <option key={item.code} value={item.code}>{item.label}</option>
            ))}
          </select>
          <span className="text-[10px] text-gray-600">限定场景可提升检索精度</span>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto custom-scrollbar px-6 py-5 space-y-4">
        {messages.length === 0 && (
          <div className="max-w-2xl mx-auto text-center space-y-4 pt-10">
            <div className="w-16 h-16 mx-auto rounded-2xl bg-accent-primary/10 flex items-center justify-center">
              <Sparkles size={26} className="text-accent-primary" />
            </div>
            <p className="text-sm text-gray-400">问一个客服 / 运营口径问题，我会引用知识库里的样本回答你</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-left">
              {SUGGESTIONS.map(item => (
                <button
                  key={item}
                  onClick={() => ask(item)}
                  className="px-3 py-2 rounded-lg bg-dark-900/60 border border-dark-600 text-xs text-gray-300 hover:border-accent-primary/40 text-left"
                >
                  {item}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((message, index) => (
          <div key={index} className={cn('flex gap-3', message.role === 'user' ? 'justify-end' : 'justify-start')}>
            {message.role === 'assistant' && (
              <div className="w-8 h-8 rounded-full bg-accent-primary/15 flex items-center justify-center flex-shrink-0">
                <Bot size={15} className="text-accent-primary" />
              </div>
            )}
            <div className="max-w-[76%] space-y-2">
              <div
                className={cn(
                  'rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap',
                  message.role === 'user'
                    ? 'bg-accent-primary/20 text-gray-100'
                    : 'bg-dark-700 text-gray-100',
                )}
              >
                {message.content}
              </div>
              {message.role === 'assistant' && message.usedLlm === false && (
                <p className="text-[10px] text-amber-500">未启用 LLM，仅返回检索证据</p>
              )}
              {(message.citations || []).length > 0 && (
                <div className="space-y-1">
                  {message.citations!.map(citation => (
                    <div
                      key={citation.ref}
                      className="flex items-start gap-2 text-[11px] text-gray-500 bg-dark-900/60 border border-dark-600 rounded-lg px-2 py-1.5"
                    >
                      <Quote size={10} className="mt-0.5 text-accent-primary flex-shrink-0" />
                      <div className="min-w-0">
                        <span className="text-accent-primary mr-1">[{citation.ref}]</span>
                        <span className="text-gray-500">
                          {labelOf(citation.scenario)} · {citation.thread_id}
                        </span>
                        <p className="text-gray-400 truncate">{citation.snippet}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            {message.role === 'user' && (
              <div className="w-8 h-8 rounded-full bg-dark-700 flex items-center justify-center flex-shrink-0">
                <User size={15} className="text-gray-300" />
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-xs text-gray-500">
            <Loader2 size={13} className="animate-spin" /> 正在检索知识库…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="px-6 py-4 border-t border-dark-600 bg-dark-900/60">
        <div className="flex items-end gap-2">
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                ask(input)
              }
            }}
            rows={2}
            placeholder="输入问题，Enter 发送 / Shift+Enter 换行"
            className="flex-1 px-3 py-2 bg-dark-800 border border-dark-600 rounded-lg text-sm text-white resize-none focus:outline-none focus:border-accent-primary/50"
          />
          <button
            onClick={() => ask(input)}
            disabled={loading || !input.trim()}
            className="p-2.5 rounded-lg bg-accent-primary/20 text-accent-primary disabled:opacity-40"
          >
            <Send size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}
