import { useCallback, useEffect, useState } from 'react'
import { Loader2, Search as SearchIcon } from 'lucide-react'
import { getThreads, searchMessages } from '../api'
import { SearchResult, Thread } from '../types'
import { cn, formatDateTime, truncate } from '../utils'

interface SearchViewProps {
  onJumpToMessage?: (thread: Thread, messageId: number) => void
}

export default function SearchView({ onJumpToMessage }: SearchViewProps) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [senderType, setSenderType] = useState('')

  const runSearch = useCallback(async () => {
    if (!query.trim()) {
      setResults([])
      setTotal(0)
      return
    }
    setLoading(true)
    try {
      const response = await searchMessages({
        q: query.trim(),
        page: 1,
        page_size: 50,
        sender_type: senderType || undefined,
      })
      setResults(response.items)
      setTotal(response.total)
    } catch (error) {
      console.error(error)
    } finally {
      setLoading(false)
    }
  }, [query, senderType])

  useEffect(() => {
    const timer = setTimeout(runSearch, 300)
    return () => clearTimeout(timer)
  }, [runSearch])

  const jump = async (result: SearchResult) => {
    if (!onJumpToMessage) return
    try {
      const thread = await getThreads({ search: result.thread_id, page_size: 1 }).then(r =>
        r.items.find(item => item.thread_id === result.thread_id),
      )
      if (thread) {
        onJumpToMessage(thread, result.id)
      }
    } catch (error) {
      console.error(error)
    }
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-4">
      <header>
        <h1 className="text-lg font-bold text-white">全局搜索</h1>
        <p className="text-xs text-gray-500 mt-0.5">搜索买家消息 / 客服回复，结果为脱敏后片段</p>
      </header>

      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" size={16} />
          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="输入关键词，例如 refund / damaged / grommet"
            className="w-full pl-9 pr-3 py-2.5 bg-dark-900 border border-dark-600 rounded-lg text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent-primary/50"
          />
        </div>
        <select
          value={senderType}
          onChange={e => setSenderType(e.target.value)}
          className="px-2 py-2.5 bg-dark-900 border border-dark-600 rounded-lg text-xs text-white"
        >
          <option value="">全部发言方</option>
          <option value="customer">仅买家</option>
          <option value="agent">仅客服</option>
        </select>
      </div>

      {loading ? (
        <div className="flex justify-center py-10">
          <Loader2 size={18} className="animate-spin text-accent-primary" />
        </div>
      ) : results.length === 0 ? (
        <div className="text-center text-gray-500 py-16 text-sm">
          {query ? '没有匹配结果' : '输入关键词开始搜索'}
        </div>
      ) : (
        <>
          <p className="text-[11px] text-gray-500">共 {total} 条结果</p>
          <div className="space-y-2">
            {results.map(result => (
              <button
                key={result.id}
                onClick={() => jump(result)}
                className="w-full text-left bg-dark-900/60 border border-dark-600 rounded-xl p-3 hover:border-accent-primary/40 transition-colors"
              >
                <div className="flex items-center gap-2 text-[11px] text-gray-500">
                  <span
                    className={cn(
                      'px-1.5 py-0.5 rounded',
                      result.sender_type === 'agent'
                        ? 'bg-accent-primary/15 text-accent-primary'
                        : 'bg-sky-500/15 text-sky-400',
                    )}
                  >
                    {result.sender_type === 'agent' ? '客服' : '买家'}
                  </span>
                  <span>{truncate(result.thread_subject || result.thread_id, 30)}</span>
                  <span className="ml-auto">{formatDateTime(result.timestamp)}</span>
                </div>
                <p className="text-xs text-gray-300 mt-1.5 leading-relaxed">
                  {result.highlight || result.content}
                </p>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
