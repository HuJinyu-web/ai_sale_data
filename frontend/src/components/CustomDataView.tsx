import { useCallback, useEffect, useState } from 'react'
import { Plus, RefreshCw, Trash2, X } from 'lucide-react'
import { createCustomSample, deleteCustomSample, getCustomSamples, getTaxonomy } from '../api'
import { QA_QUALITY_LABELS } from '../types'
import { formatDateTime } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

export default function CustomDataView() {
  const [items, setItems] = useState<any[]>([])
  const [scenarios, setScenarios] = useState<Array<{ code: string; label: string }>>([])
  const [scenario, setScenario] = useState('')
  const [loading, setLoading] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({
    title: '',
    scenario: 'product_consult',
    quality: 'high',
    buyer: '',
    agent: '',
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const result = await getCustomSamples({ scenario: scenario || undefined, page: 1, page_size: 50 })
      setItems(result.items || [])
    } catch (error) {
      console.error(error)
    } finally {
      setLoading(false)
    }
  }, [scenario])

  useEffect(() => {
    getTaxonomy().then(data => setScenarios(data.scenarios)).catch(() => undefined)
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const submit = async () => {
    if (!form.buyer.trim() || !form.agent.trim()) {
      window.alert('买家消息与客服回复都要填写')
      return
    }
    try {
      await createCustomSample({
        title: form.title || undefined,
        scenario: form.scenario,
        quality: form.quality,
        conversation_json: [
          { role: 'user', content: form.buyer },
          { role: 'agent', content: form.agent },
        ],
      })
      setShowForm(false)
      setForm({ title: '', scenario: 'product_consult', quality: 'high', buyer: '', agent: '' })
      await load()
    } catch (error: any) {
      window.alert(getErrorMessage(error, '保存失败'))
    }
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-4">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white">自定义样本</h1>
          <p className="text-xs text-gray-500 mt-0.5">
            手工补充高质量「买家问题 → 客服回复」样本（入库前自动脱敏），与金标一起进入数据集
          </p>
        </div>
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
            onClick={() => setShowForm(v => !v)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-accent-primary/20 text-accent-primary"
          >
            <Plus size={13} /> 新增样本
          </button>
          <button
            onClick={load}
            className="p-1.5 rounded-lg bg-dark-900 border border-dark-600 text-gray-400 hover:text-white"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </header>

      {showForm && (
        <section className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-sm text-white">新增样本</p>
            <button onClick={() => setShowForm(false)} className="text-gray-500 hover:text-white">
              <X size={14} />
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
            <input
              value={form.title}
              onChange={e => setForm(prev => ({ ...prev, title: e.target.value }))}
              placeholder="标题（可选）"
              className="px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white md:col-span-2"
            />
            <select
              value={form.scenario}
              onChange={e => setForm(prev => ({ ...prev, scenario: e.target.value }))}
              className="px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
            >
              {scenarios.map(item => (
                <option key={item.code} value={item.code}>{item.label}</option>
              ))}
            </select>
            <select
              value={form.quality}
              onChange={e => setForm(prev => ({ ...prev, quality: e.target.value }))}
              className="px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
            >
              {Object.entries(QA_QUALITY_LABELS).map(([code, label]) => (
                <option key={code} value={code}>{label}</option>
              ))}
            </select>
          </div>
          <textarea
            value={form.buyer}
            onChange={e => setForm(prev => ({ ...prev, buyer: e.target.value }))}
            rows={3}
            placeholder="买家消息（英文）"
            className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white resize-none"
          />
          <textarea
            value={form.agent}
            onChange={e => setForm(prev => ({ ...prev, agent: e.target.value }))}
            rows={4}
            placeholder="客服回复（英文，符合亚马逊政策）"
            className="w-full px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white resize-none"
          />
          <div className="flex justify-end">
            <button
              onClick={submit}
              className="px-3 py-1.5 rounded-lg text-xs bg-emerald-500/20 text-emerald-300"
            >
              保存（自动脱敏）
            </button>
          </div>
        </section>
      )}

      {items.length === 0 ? (
        <div className="text-center text-gray-500 py-16 text-sm">还没有自定义样本</div>
      ) : (
        <div className="space-y-2">
          {items.map(item => (
            <div key={item.id} className="bg-dark-900/60 border border-dark-600 rounded-xl p-3">
              <div className="flex items-center gap-2">
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent-primary/15 text-accent-primary">
                  {item.scenario_label || item.scenario}
                </span>
                <span className="text-[10px] text-gray-500">{QA_QUALITY_LABELS[item.quality] || item.quality}</span>
                {item.title && <span className="text-xs text-gray-300">{item.title}</span>}
                <span className="ml-auto text-[10px] text-gray-600">{formatDateTime(item.created_at)}</span>
                <button
                  onClick={() => {
                    if (window.confirm('删除该样本？')) {
                      deleteCustomSample(item.id).then(load)
                    }
                  }}
                  className="p-1 rounded text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 size={13} />
                </button>
              </div>
              <div className="mt-2 space-y-1">
                {(item.conversation_json || []).map((turn: any, index: number) => (
                  <p key={index} className="text-[11px] text-gray-400">
                    <span className={turn.role === 'agent' ? 'text-accent-primary' : 'text-sky-400'}>
                      {turn.role === 'agent' ? 'AGENT' : 'BUYER'}:
                    </span>{' '}
                    {turn.content}
                  </p>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
