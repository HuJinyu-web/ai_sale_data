import { useCallback, useEffect, useState } from 'react'
import {
  BarChart3,
  CheckCircle2,
  Cpu,
  Database,
  DownloadCloud,
  Gauge,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import {
  getBusinessOverview,
  getFunnel,
  getLastEvaluation,
  getRuns,
  runEvaluation,
  runPipeline,
  syncFromAmazon,
} from '../api'
import { cn } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

const STAGE_LABELS: Record<string, string> = {
  sync: '亚马逊同步',
  clean: '清洗脱敏',
  classify: '机器标注',
  eval: '评测',
  export: '数据集导出',
}

export default function AdminView() {
  const [funnel, setFunnel] = useState<any>(null)
  const [business, setBusiness] = useState<any>(null)
  const [runs, setRuns] = useState<any[]>([])
  const [evaluation, setEvaluation] = useState<any>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [resetOnSync, setResetOnSync] = useState(false)
  const [useLlm, setUseLlm] = useState(true)
  const [log, setLog] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    try {
      const [funnelData, businessData, runsData, evalData] = await Promise.all([
        getFunnel(),
        getBusinessOverview(),
        getRuns(8),
        getLastEvaluation(),
      ])
      setFunnel(funnelData)
      setBusiness(businessData)
      setRuns(runsData)
      setEvaluation(evalData?.report || null)
    } catch (error) {
      console.error(error)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const withBusy = async (key: string, fn: () => Promise<any>, label: string) => {
    setBusy(key)
    setLog(`${label}运行中…`)
    try {
      const result = await fn()
      setLog(`${label}完成：${JSON.stringify(result).slice(0, 300)}`)
      await loadAll()
    } catch (error: any) {
      setLog(`${label}失败：${getErrorMessage(error, '未知错误')}`)
    } finally {
      setBusy(null)
      setTimeout(() => setLog(null), 8000)
    }
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-5">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white">数据流水线</h1>
          <p className="text-xs text-gray-500 mt-0.5">
            亚马逊接口（mock）→ ODS → 清洗 → 脱敏 → 机器标注 → 人工审核 → 知识库 / 数据集
          </p>
        </div>
        <button
          onClick={loadAll}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-300 hover:text-white"
        >
          <RefreshCw size={13} /> 刷新
        </button>
      </header>

      {/* 漏斗 */}
      <section>
        <SectionTitle icon={Gauge} title="流水线漏斗" />
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2 mt-2">
          <Metric label="原始消息" value={funnel?.messages_total ?? 0} />
          <Metric label="清洗后保留" value={funnel?.messages_kept ?? 0} hint={`丢弃 ${(((funnel?.drop_rate ?? 0) * 100) || 0).toFixed(1)}%`} />
          <Metric label="对话分段" value={funnel?.segments ?? 0} />
          <Metric label="机器已标注" value={funnel?.auto_labeled ?? 0} />
          <Metric label="待审核" value={funnel?.pending ?? 0} tone="text-amber-400" />
          <Metric label="已发布金标" value={funnel?.published ?? 0} tone="text-emerald-400" />
          <Metric label="会话数" value={funnel?.threads ?? 0} />
          <Metric label="平均置信度" value={`${(((funnel?.avg_confidence ?? 0) * 100) || 0).toFixed(1)}%`} />
          <Metric label="脱敏命中" value={funnel?.pii_spans_total ?? 0} tone="text-amber-400" />
          <Metric label="通过" value={funnel?.approved ?? 0} tone="text-emerald-400" />
          <Metric label="拒绝" value={funnel?.rejected ?? 0} tone="text-rose-400" />
          <Metric label="置信阈值" value={funnel?.confident_threshold ?? '—'} />
        </div>
      </section>

      {/* 经营概览 */}
      <section>
        <SectionTitle icon={BarChart3} title="经营概览（mock 经营数据）" />
        <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-2 mt-2">
          <Metric label="SKU" value={business?.products ?? 0} />
          <Metric label="订单" value={business?.orders ?? 0} hint={`退货 ${business?.returns ?? 0}`} />
          <Metric label="GMV" value={`$${(business?.gmv ?? 0).toLocaleString()}`} />
          <Metric label="退款" value={`$${(business?.refunds ?? 0).toLocaleString()}`} tone="text-rose-400" />
          <Metric label="广告花费" value={`$${(business?.ad_spend ?? 0).toLocaleString()}`} />
          <Metric label="ACOS" value={`${((business?.acos ?? 0) * 100).toFixed(1)}%`} tone="text-sky-400" />
          <Metric label="退货率" value={`${((business?.return_rate ?? 0) * 100).toFixed(1)}%`} tone="text-amber-400" />
        </div>
      </section>

      {/* 操作 */}
      <section className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-3">
          <p className="text-sm font-medium text-white flex items-center gap-1.5">
            <DownloadCloud size={14} className="text-accent-primary" /> 数据同步（Amazon mock 接口）
          </p>
          <label className="flex items-center gap-2 text-xs text-gray-400">
            <input type="checkbox" checked={resetOnSync} onChange={e => setResetOnSync(e.target.checked)} />
            同步前清空业务数据（reset）
          </label>
          <button
            onClick={() => withBusy('sync', () => syncFromAmazon({ reset: resetOnSync }), '亚马逊同步')}
            disabled={busy === 'sync'}
            className="w-full px-3 py-2 rounded-lg text-xs bg-accent-primary/20 text-accent-primary hover:bg-accent-primary/30 disabled:opacity-50"
          >
            {busy === 'sync' ? '同步中…' : '从亚马逊后台同步'}
          </button>
          <p className="text-[11px] text-gray-500 leading-relaxed">
            幂等导入：products / orders / ad_daily / buyers / threads / messages 按业务主键 upsert，
            重复同步不会产生重复数据。
          </p>
        </div>

        <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-3">
          <p className="text-sm font-medium text-white flex items-center gap-1.5">
            <Cpu size={14} className="text-accent-primary" /> 流水线
          </p>
          <label className="flex items-center gap-2 text-xs text-gray-400">
            <input type="checkbox" checked={useLlm} onChange={e => setUseLlm(e.target.checked)} />
            机器标注启用 LLM 层（关闭则只用规则层）
          </label>
          <div className="grid grid-cols-3 gap-2">
            <button
              onClick={() => withBusy('clean', () => runPipeline('clean'), '清洗脱敏')}
              disabled={busy === 'clean'}
              className="px-2 py-2 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-200 hover:border-accent-primary/40 disabled:opacity-50"
            >
              清洗 + 脱敏
            </button>
            <button
              onClick={() => withBusy('classify', () => runPipeline('classify', { use_llm: useLlm }), '机器标注')}
              disabled={busy === 'classify'}
              className="px-2 py-2 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-200 hover:border-accent-primary/40 disabled:opacity-50"
            >
              机器标注
            </button>
            <button
              onClick={() => withBusy('run', () => runPipeline('run', { use_llm: useLlm }), '全流程')}
              disabled={busy === 'run'}
              className="px-2 py-2 rounded-lg text-xs bg-accent-primary/20 text-accent-primary hover:bg-accent-primary/30 disabled:opacity-50"
            >
              一键全流程
            </button>
          </div>
          <button
            onClick={() => withBusy('eval', runEvaluation, '评测')}
            disabled={busy === 'eval'}
            className="w-full px-3 py-2 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-200 hover:border-emerald-500/40 disabled:opacity-50 flex items-center justify-center gap-1.5"
          >
            <ShieldCheck size={13} /> 运行评测（对比 mock ground truth）
          </button>
        </div>
      </section>

      {/* 评测报告 */}
      {evaluation && (
        <section>
          <SectionTitle icon={Sparkles} title="评测报告" />
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-3 mt-2">
            <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4">
              <p className="text-xs text-gray-400 mb-2">场景分类（规则 + LLM）</p>
              <div className="grid grid-cols-2 gap-2">
                <MiniMetric label="Accuracy" value={evaluation.scenario?.metrics?.accuracy} />
                <MiniMetric label="Precision" value={evaluation.scenario?.metrics?.precision} />
                <MiniMetric label="Recall" value={evaluation.scenario?.metrics?.recall} />
                <MiniMetric label="F1" value={evaluation.scenario?.metrics?.f1} />
              </div>
              <p className="text-[11px] text-gray-500 mt-2">
                参与评分 {evaluation.scenario?.scored ?? 0} 条 · 缺失真值 {evaluation.scenario?.missing_truth ?? 0} 条
              </p>
            </div>

            <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4">
              <p className="text-xs text-gray-400 mb-2">脱敏召回（按类型）</p>
              <div className="space-y-1">
                {Object.entries(evaluation.pii?.by_type || {}).map(([type, value]: any) => (
                  <div key={type} className="flex items-center justify-between text-[11px]">
                    <span className="text-gray-400">{type}</span>
                    <span className="text-gray-200">
                      {(value.recall * 100).toFixed(1)}% ({value.detected}/{value.truth})
                    </span>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-emerald-400 mt-2">
                总体召回 {((evaluation.pii?.overall_recall ?? 0) * 100).toFixed(1)}%
              </p>
            </div>

            <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4">
              <p className="text-xs text-gray-400 mb-2">混淆矩阵（真值 → 预测）</p>
              <div className="max-h-48 overflow-y-auto custom-scrollbar space-y-1">
                {Object.entries(evaluation.scenario?.confusion || {}).map(([truth, preds]: any) => (
                  <div key={truth} className="text-[11px]">
                    <span className="text-accent-primary">{truth}</span>
                    <span className="text-gray-500"> → </span>
                    <span className="text-gray-300">
                      {Object.entries(preds)
                        .map(([pred, count]) => `${pred}:${count}`)
                        .join('  ')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 运行记录 */}
      <section>
        <SectionTitle icon={Database} title="运行记录" />
        <div className="mt-2 bg-dark-900/60 border border-dark-600 rounded-xl overflow-hidden">
          <table className="w-full text-xs">
            <thead className="bg-dark-900 text-gray-500">
              <tr>
                <th className="text-left px-3 py-2">阶段</th>
                <th className="text-left px-3 py-2">状态</th>
                <th className="text-left px-3 py-2">统计</th>
                <th className="text-left px-3 py-2">开始</th>
              </tr>
            </thead>
            <tbody>
              {runs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-gray-500">暂无记录</td>
                </tr>
              ) : (
                runs.map(run => (
                  <tr key={run.id} className="border-t border-dark-700/60">
                    <td className="px-3 py-2 text-gray-300">{STAGE_LABELS[run.stage] || run.stage}</td>
                    <td className="px-3 py-2">
                      <span
                        className={cn(
                          'px-1.5 py-0.5 rounded text-[10px]',
                          run.status === 'success'
                            ? 'bg-emerald-500/15 text-emerald-400'
                            : run.status === 'failed'
                              ? 'bg-rose-500/15 text-rose-400'
                              : 'bg-amber-500/15 text-amber-400',
                        )}
                      >
                        {run.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-500 truncate max-w-[420px]">
                      {JSON.stringify(run.stats || {}).slice(0, 160)}
                    </td>
                    <td className="px-3 py-2 text-gray-500">{(run.started_at || '').replace('T', ' ').slice(0, 19)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {log && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 max-w-[80vw] px-4 py-2 rounded-lg bg-dark-700 border border-dark-600 text-xs text-white shadow-xl flex items-start gap-2">
          <CheckCircle2 size={13} className="text-emerald-400 mt-0.5 flex-shrink-0" />
          <span className="break-all">{log}</span>
        </div>
      )}
    </div>
  )
}

function SectionTitle({ icon: Icon, title }: { icon: any; title: string }) {
  return (
    <div className="flex items-center gap-1.5 text-sm font-medium text-gray-200">
      <Icon size={14} className="text-accent-primary" /> {title}
    </div>
  )
}

function Metric({ label, value, hint, tone }: { label: string; value: number | string; hint?: string; tone?: string }) {
  return (
    <div className="bg-dark-900/60 border border-dark-600 rounded-lg px-3 py-2">
      <p className="text-[10px] text-gray-500">{label}</p>
      <p className={cn('text-base font-semibold', tone || 'text-white')}>{value}</p>
      {hint && <p className="text-[10px] text-gray-600">{hint}</p>}
    </div>
  )
}

function MiniMetric({ label, value }: { label: string; value: any }) {
  return (
    <div className="bg-dark-800/70 rounded-lg px-2 py-1.5">
      <p className="text-[10px] text-gray-500">{label}</p>
      <p className="text-sm text-gray-100">{typeof value === 'number' ? `${(value * 100).toFixed(1)}%` : '—'}</p>
    </div>
  )
}
