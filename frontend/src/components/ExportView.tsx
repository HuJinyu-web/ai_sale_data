import { useEffect, useState } from 'react'
import { Download, FileJson, Loader2, ShieldCheck } from 'lucide-react'
import { buildDataset, downloadDataset, getExportFormats, previewDataset } from '../api'
import { ScenarioOption } from '../types'
import { cn } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

export default function ExportView() {
  const [formats, setFormats] = useState<Array<{ code: string; label: string }>>([])
  const [scenarios, setScenarios] = useState<ScenarioOption[]>([])
  const [qualities, setQualities] = useState<Array<{ code: string; label: string }>>([])
  const [format, setFormat] = useState('sharegpt')
  const [selectedScenarios, setSelectedScenarios] = useState<string[]>([])
  const [selectedQualities, setSelectedQualities] = useState<string[]>(['high'])
  const [limit, setLimit] = useState<number | ''>(500)
  const [manifest, setManifest] = useState<any>(null)
  const [sample, setSample] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)

  useEffect(() => {
    getExportFormats()
      .then(data => {
        setFormats(data.formats)
        setScenarios(data.scenarios)
        setQualities(data.qualities)
      })
      .catch(() => undefined)
  }, [])

  const payload = () => ({
    format,
    scenarios: selectedScenarios.length ? selectedScenarios : undefined,
    qualities: selectedQualities.length ? selectedQualities : undefined,
    limit: limit === '' ? undefined : Number(limit),
  })

  const handlePreview = async () => {
    setLoading(true)
    try {
      const result = await previewDataset(payload())
      setManifest(result.manifest)
      setSample(result.sample)
    } catch (error: any) {
      window.alert(getErrorMessage(error, '预览失败'))
    } finally {
      setLoading(false)
    }
  }

  const handleBuild = async () => {
    setLoading(true)
    try {
      const result = await buildDataset(payload())
      setManifest(result.manifest)
      setSample(result.records.slice(0, 3))
    } catch (error: any) {
      window.alert(getErrorMessage(error, '导出失败'))
    } finally {
      setLoading(false)
    }
  }

  const handleDownload = async () => {
    setDownloading(true)
    try {
      const response = await downloadDataset(payload())
      const url = window.URL.createObjectURL(new Blob([response.data]))
      const link = document.createElement('a')
      link.href = url
      link.download = `homeloom_${format}.json`
      link.click()
      window.URL.revokeObjectURL(url)
    } catch (error: any) {
      window.alert(getErrorMessage(error, '下载失败'))
    } finally {
      setDownloading(false)
    }
  }

  const toggle = (list: string[], value: string, setter: (next: string[]) => void) => {
    setter(list.includes(value) ? list.filter(item => item !== value) : [...list, value])
  }

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-5">
      <header>
        <h1 className="text-lg font-bold text-white">数据集导出</h1>
        <p className="text-xs text-gray-500 mt-0.5">
          仅导出已审核通过的脱敏金标；导出前做零 PII 复扫，并生成带 sha256 的 manifest
        </p>
      </header>

      <section className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-4">
        <div>
          <p className="text-[11px] text-gray-500 mb-2">格式</p>
          <div className="flex flex-wrap gap-2">
            {formats.map(item => (
              <button
                key={item.code}
                onClick={() => setFormat(item.code)}
                className={cn(
                  'px-3 py-1.5 rounded-lg text-xs border transition-colors',
                  format === item.code
                    ? 'border-accent-primary/50 bg-accent-primary/10 text-accent-primary'
                    : 'border-dark-600 bg-dark-800 text-gray-300 hover:border-dark-500',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <p className="text-[11px] text-gray-500 mb-2">场景（不选=全部）</p>
          <div className="flex flex-wrap gap-1.5">
            {scenarios.map(item => (
              <button
                key={item.code}
                onClick={() => toggle(selectedScenarios, item.code, setSelectedScenarios)}
                className={cn(
                  'px-2 py-1 rounded text-[11px] border',
                  selectedScenarios.includes(item.code)
                    ? 'border-accent-primary/50 bg-accent-primary/10 text-accent-primary'
                    : 'border-dark-600 text-gray-400 hover:text-white',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <p className="text-[11px] text-gray-500 mb-2">质量</p>
          <div className="flex gap-1.5">
            {qualities.map(item => (
              <button
                key={item.code}
                onClick={() => toggle(selectedQualities, item.code, setSelectedQualities)}
                className={cn(
                  'px-2 py-1 rounded text-[11px] border',
                  selectedQualities.includes(item.code)
                    ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-300'
                    : 'border-dark-600 text-gray-400 hover:text-white',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-end gap-3 flex-wrap">
          <label className="text-[11px] text-gray-500 space-y-1">
            条数上限
            <input
              type="number"
              min={1}
              value={limit}
              onChange={e => setLimit(e.target.value === '' ? '' : Number(e.target.value))}
              className="block w-28 px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
            />
          </label>
          <button
            onClick={handlePreview}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-200 disabled:opacity-50"
          >
            {loading ? <Loader2 size={13} className="animate-spin" /> : <FileJson size={13} />} 预览
          </button>
          <button
            onClick={handleBuild}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs bg-accent-primary/20 text-accent-primary disabled:opacity-50"
          >
            <FileJson size={13} /> 生成数据集
          </button>
          <button
            onClick={handleDownload}
            disabled={downloading}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs bg-emerald-500/20 text-emerald-300 disabled:opacity-50"
          >
            {downloading ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />} 下载 JSON
          </button>
        </div>
      </section>

      {manifest && (
        <section className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 space-y-3">
          <div className="flex items-center gap-2 flex-wrap text-[11px]">
            <span className="px-2 py-0.5 rounded bg-dark-800 text-gray-300">{manifest.format}</span>
            <span className="px-2 py-0.5 rounded bg-dark-800 text-gray-300">样本 {manifest.segments}</span>
            <span className="px-2 py-0.5 rounded bg-dark-800 text-gray-300">记录 {manifest.records}</span>
            <span
              className={cn(
                'px-2 py-0.5 rounded flex items-center gap-1',
                manifest.zero_pii_assertion
                  ? 'bg-emerald-500/15 text-emerald-400'
                  : 'bg-rose-500/15 text-rose-400',
              )}
            >
              <ShieldCheck size={10} />
              {manifest.zero_pii_assertion ? '零 PII 校验通过' : `PII 违规 ${manifest.pii_violations}`}
            </span>
            <span className="px-2 py-0.5 rounded bg-dark-800 text-gray-500">
              sha256 {String(manifest.sha256).slice(0, 12)}…
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px]">
            <div>
              <p className="text-gray-500 mb-1">场景分布</p>
              <div className="space-y-0.5">
                {Object.entries(manifest.scenario_distribution || {}).map(([key, value]: any) => (
                  <div key={key} className="flex justify-between text-gray-300">
                    <span>{key}</span>
                    <span>{value}</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="text-gray-500 mb-1">质量分布</p>
              <div className="space-y-0.5">
                {Object.entries(manifest.quality_distribution || {}).map(([key, value]: any) => (
                  <div key={key} className="flex justify-between text-gray-300">
                    <span>{key}</span>
                    <span>{value}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {sample.length > 0 && (
            <div>
              <p className="text-[11px] text-gray-500 mb-1">样例</p>
              <pre className="text-[10px] text-gray-300 bg-dark-950/60 border border-dark-700 rounded-lg p-3 overflow-x-auto max-h-72">
{JSON.stringify(sample, null, 2)}
              </pre>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
