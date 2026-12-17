import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Check, Lightbulb, Loader2, RefreshCw, Trash2 } from 'lucide-react'
import { Article, buildArticles, deleteArticle, getArticles, getTaxonomy, updateArticle } from '../api'
import { cn } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

export default function ExtractorView() {
  const [articles, setArticles] = useState<Article[]>([])
  const [scenario, setScenario] = useState('')
  const [verifiedOnly, setVerifiedOnly] = useState(false)
  const [scenarios, setScenarios] = useState<Array<{ code: string; label: string }>>([])
  const [loading, setLoading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [editing, setEditing] = useState<number | null>(null)
  const [draft, setDraft] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const result = await getArticles({
        scenario: scenario || undefined,
        verified: verifiedOnly || undefined,
        limit: 100,
      })
      setArticles(result.items)
    } catch (error) {
      console.error(error)
    } finally {
      setLoading(false)
    }
  }, [scenario, verifiedOnly])

  useEffect(() => {
    getTaxonomy().then(data => setScenarios(data.scenarios)).catch(() => undefined)
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const handleBuild = async () => {
    setBuilding(true)
    try {
      const result = await buildArticles({ min_quality: 'medium', limit: 20 })
      window.alert(`已提炼 ${result.created} 条，跳过 ${result.skipped} 条（LLM：${result.used_llm ? '开' : '关'}）`)
      await load()
    } catch (error: any) {
      window.alert(getErrorMessage(error, '提炼失败'))
    } finally {
      setBuilding(false)
    }
  }

  const saveEdit = async (id: number) => {
    try {
      await updateArticle(id, { recommended_response: draft })
      setEditing(null)
      await load()
    } catch (error: any) {
      window.alert(getErrorMessage(error, '保存失败'))
    }
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-4">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white">知识提炼（SOP / 回复模板）</h1>
          <p className="text-xs text-gray-500 mt-0.5">
            从审核通过的高质量金标里提炼可复用口径：买家诉求 → 标准回复 → 关键要点
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleBuild}
            disabled={building}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-accent-primary/20 text-accent-primary disabled:opacity-50"
          >
            {building ? <Loader2 size={13} className="animate-spin" /> : <Lightbulb size={13} />} 提炼一批
          </button>
          <button
            onClick={load}
            className="p-1.5 rounded-lg bg-dark-900 border border-dark-600 text-gray-400 hover:text-white"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </header>

      <div className="flex items-center gap-2">
        <select
          value={scenario}
          onChange={e => setScenario(e.target.value)}
          className="px-2 py-1.5 bg-dark-900 border border-dark-600 rounded text-[11px] text-white"
        >
          <option value="">全部场景</option>
          {scenarios.map(item => (
            <option key={item.code} value={item.code}>{item.label}</option>
          ))}
        </select>
        <button
          onClick={() => setVerifiedOnly(v => !v)}
          className={cn(
            'px-2 py-1.5 rounded text-[11px] border',
            verifiedOnly
              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
              : 'border-dark-600 text-gray-400',
          )}
        >
          仅看已核实
        </button>
        <span className="text-[11px] text-gray-500">共 {articles.length} 条</span>
      </div>

      {articles.length === 0 ? (
        <div className="text-center text-gray-500 py-16 text-sm">
          还没有提炼结果，先在审核中心通过一批金标，再点「提炼一批」
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
          {articles.map(article => (
            <div key={article.id} className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-2">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent-primary/15 text-accent-primary">
                  {article.scenario_label || article.scene}
                </span>
                <span className="text-[10px] text-gray-500">置信度 {(article.confidence * 100).toFixed(0)}%</span>
                {article.is_verified && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400 flex items-center gap-1">
                    <BadgeCheck size={10} /> 已核实
                  </span>
                )}
                <div className="ml-auto flex items-center gap-1">
                  {!article.is_verified && (
                    <button
                      onClick={() => updateArticle(article.id, { is_verified: true }).then(load)}
                      className="p-1 rounded text-emerald-400 hover:bg-emerald-500/10"
                      title="标记为已核实"
                    >
                      <Check size={13} />
                    </button>
                  )}
                  <button
                    onClick={() => {
                      if (window.confirm('删除该知识条目？')) {
                        deleteArticle(article.id).then(load)
                      }
                    }}
                    className="p-1 rounded text-rose-400 hover:bg-rose-500/10"
                    title="删除"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>

              <div>
                <p className="text-[10px] text-gray-500">买家诉求</p>
                <p className="text-xs text-gray-300 leading-relaxed">{article.customer_says}</p>
              </div>

              <div>
                <p className="text-[10px] text-gray-500">标准回复</p>
                {editing === article.id ? (
                  <div className="space-y-1.5">
                    <textarea
                      value={draft}
                      onChange={e => setDraft(e.target.value)}
                      rows={5}
                      className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white resize-none"
                    />
                    <div className="flex justify-end gap-2">
                      <button onClick={() => setEditing(null)} className="text-[11px] text-gray-400">取消</button>
                      <button onClick={() => saveEdit(article.id)} className="text-[11px] text-emerald-400">保存</button>
                    </div>
                  </div>
                ) : (
                  <p
                    className="text-xs text-gray-200 leading-relaxed whitespace-pre-wrap cursor-pointer hover:text-white"
                    onClick={() => {
                      setEditing(article.id)
                      setDraft(article.recommended_response || '')
                    }}
                  >
                    {article.recommended_response}
                  </p>
                )}
              </div>

              {(article.key_points || []).length > 0 && (
                <ul className="text-[11px] text-gray-500 space-y-0.5 list-disc pl-4">
                  {article.key_points.map((point, index) => (
                    <li key={index}>{point}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
