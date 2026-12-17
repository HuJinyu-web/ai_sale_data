import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  BookOpen,
  Calculator,
  CheckCircle2,
  ClipboardList,
  FileQuestion,
  Loader2,
  Play,
  RotateCcw,
  Sparkles,
} from 'lucide-react'
import { generateQuiz, getOpsDomains, getQuiz, getQuizStats, submitQuiz } from '../api'
import { OpsDomain, Quiz, QuizAttempt, QuizQuestion } from '../types'
import { cn } from '../utils'
import { getErrorMessage } from '../utils/errorMessage'

const TYPE_META: Record<string, { label: string; icon: any; className: string }> = {
  choice: { label: '选择题', icon: FileQuestion, className: 'bg-sky-500/15 text-sky-400' },
  calc: { label: '计算题', icon: Calculator, className: 'bg-violet-500/15 text-violet-400' },
  case: { label: '案例题', icon: BookOpen, className: 'bg-amber-500/15 text-amber-400' },
}

export default function QuizView() {
  const [domains, setDomains] = useState<OpsDomain[]>([])
  const [domain, setDomain] = useState('mixed')
  const [count, setCount] = useState(8)
  const [quiz, setQuiz] = useState<Quiz | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [attempt, setAttempt] = useState<QuizAttempt | null>(null)
  const [stats, setStats] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const loadStats = useCallback(async () => {
    try {
      setStats(await getQuizStats())
    } catch (error) {
      console.error(error)
    }
  }, [])

  useEffect(() => {
    getOpsDomains().then(setDomains).catch(() => setDomains([]))
    loadStats()
  }, [loadStats])

  const handleGenerate = async () => {
    setLoading(true)
    setAttempt(null)
    setAnswers({})
    try {
      const created = await generateQuiz({ domain, count })
      const full = await getQuiz(created.id)
      setQuiz(full)
    } catch (error: any) {
      console.error(error)
      window.alert(getErrorMessage(error, '出题失败：请检查 LLM 配置或后端日志'))
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = async () => {
    if (!quiz) return
    setSubmitting(true)
    try {
      const result = await submitQuiz(quiz.id, answers)
      setAttempt(result)
      await loadStats()
    } catch (error: any) {
      window.alert(getErrorMessage(error, '提交失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const questions = quiz?.questions || []
  const answeredCount = useMemo(
    () => questions.filter(q => (answers[q.id] || '').trim().length > 0).length,
    [answers, questions],
  )
  const resultMap = useMemo(() => {
    const map: Record<string, any> = {}
    attempt?.evaluation?.results?.forEach(item => {
      map[String(item.id)] = item
    })
    return map
  }, [attempt])

  return (
    <div className="h-full overflow-y-auto custom-scrollbar bg-dark-800 p-6 space-y-5">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-bold text-white">AI 运营培训与考核</h1>
          <p className="text-xs text-gray-500 mt-0.5">
            利润核算 · 亚马逊广告投放 · Listing / 库存 / 合规 · 实战诊断 —— 选择题与计算题自动判分，案例题 AI 评分
          </p>
        </div>
        {stats && (
          <div className="flex gap-2 text-[11px]">
            <span className="px-2 py-1 rounded bg-dark-900 border border-dark-600 text-gray-400">
              试卷 {stats.quizzes}
            </span>
            <span className="px-2 py-1 rounded bg-dark-900 border border-dark-600 text-gray-400">
              作答 {stats.attempts}
            </span>
            <span className="px-2 py-1 rounded bg-dark-900 border border-dark-600 text-emerald-400">
              均分 {stats.avg_total_score ?? '—'}
            </span>
          </div>
        )}
      </header>

      {/* 组卷 */}
      <section className="bg-dark-900/60 border border-dark-600 rounded-xl p-4 flex flex-wrap items-end gap-3">
        <label className="text-[11px] text-gray-500 space-y-1">
          考核域
          <select
            value={domain}
            onChange={e => setDomain(e.target.value)}
            className="block w-56 px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
          >
            {domains.map(item => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-[11px] text-gray-500 space-y-1">
          题量
          <input
            type="number"
            min={3}
            max={20}
            value={count}
            onChange={e => setCount(Number(e.target.value))}
            className="block w-20 px-2 py-1.5 bg-dark-800 border border-dark-600 rounded text-xs text-white"
          />
        </label>
        <button
          onClick={handleGenerate}
          disabled={loading}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs bg-accent-primary/20 text-accent-primary hover:bg-accent-primary/30 disabled:opacity-50"
        >
          {loading ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
          {loading ? '生成中…' : 'AI 出题'}
        </button>
        {quiz && (
          <button
            onClick={() => {
              setQuiz(null)
              setAttempt(null)
              setAnswers({})
            }}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-300"
          >
            <RotateCcw size={13} /> 重新组卷
          </button>
        )}
      </section>

      {!quiz ? (
        <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {domains.map(item => (
            <div key={item.code} className="bg-dark-900/60 border border-dark-600 rounded-xl p-4">
              <p className="text-sm text-white flex items-center gap-1.5">
                <ClipboardList size={13} className="text-accent-primary" /> {item.label}
              </p>
              <p className="text-[11px] text-gray-500 mt-1 leading-relaxed">{item.description}</p>
            </div>
          ))}
        </section>
      ) : (
        <>
          <section className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h2 className="text-sm font-semibold text-white">{quiz.title}</h2>
              <p className="text-[11px] text-gray-500 mt-0.5">
                {quiz.question_count} 题 · 选择题 {quiz.difficulty_mix?.choice ?? 0} · 计算题{' '}
                {quiz.difficulty_mix?.calc ?? 0} · 案例题 {quiz.difficulty_mix?.case ?? 0} · 题库来源{' '}
                {quiz.generated_by === 'llm' ? 'LLM + 真实数据' : '内置题库 + 真实数据'}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-gray-500">
                {answeredCount}/{questions.length} 已作答
              </span>
              <button
                onClick={handleSubmit}
                disabled={submitting || !answeredCount}
                className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30 disabled:opacity-50"
              >
                {submitting ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />} 提交并判分
              </button>
            </div>
          </section>

          {attempt && (
            <section className="bg-dark-900/60 border border-emerald-500/30 rounded-xl p-4 grid grid-cols-2 md:grid-cols-4 gap-3">
              <ScoreCard label="综合得分" value={attempt.ai_total_score} tone="text-emerald-400" />
              <ScoreCard label="客观题均分" value={attempt.evaluation?.summary?.objective_avg} tone="text-sky-400" />
              <ScoreCard label="案例题均分" value={attempt.evaluation?.summary?.case_avg} tone="text-amber-400" />
              <ScoreCard label="题目数" value={attempt.evaluation?.summary?.question_count} tone="text-gray-200" />
            </section>
          )}

          <section className="space-y-3">
            {questions.map((question, index) => (
              <QuestionCard
                key={question.id}
                index={index + 1}
                question={question}
                value={answers[question.id] || ''}
                onChange={value => setAnswers(prev => ({ ...prev, [question.id]: value }))}
                result={resultMap[String(question.id)]}
                disabled={!!attempt}
              />
            ))}
          </section>
        </>
      )}
    </div>
  )
}

function ScoreCard({ label, value, tone }: { label: string; value: any; tone: string }) {
  return (
    <div>
      <p className="text-[10px] text-gray-500">{label}</p>
      <p className={cn('text-xl font-semibold', tone)}>
        {typeof value === 'number' ? value.toFixed(1) : '—'}
      </p>
    </div>
  )
}

function QuestionCard({
  index,
  question,
  value,
  onChange,
  result,
  disabled,
}: {
  index: number
  question: QuizQuestion
  value: string
  onChange: (value: string) => void
  result?: any
  disabled: boolean
}) {
  const meta = TYPE_META[question.type] || TYPE_META.choice
  const Icon = meta.icon

  return (
    <div className="bg-dark-900/60 border border-dark-600 rounded-xl p-4">
      <div className="flex items-center gap-2 mb-2">
        <span className="text-[11px] text-gray-500">#{index}</span>
        <span className={cn('text-[10px] px-1.5 py-0.5 rounded flex items-center gap-1', meta.className)}>
          <Icon size={10} /> {meta.label}
        </span>
        <span className="text-[10px] text-gray-600">{question.domain}</span>
        {question.difficulty && <span className="text-[10px] text-gray-600">{question.difficulty}</span>}
        {result && (
          <span
            className={cn(
              'ml-auto text-[11px] px-2 py-0.5 rounded',
              result.score >= 10
                ? 'bg-emerald-500/15 text-emerald-400'
                : result.score > 0
                  ? 'bg-amber-500/15 text-amber-400'
                  : 'bg-rose-500/15 text-rose-400',
            )}
          >
            {result.score} / 10
          </span>
        )}
      </div>

      <p className="text-sm text-gray-100 leading-relaxed whitespace-pre-wrap mb-3">{question.stem}</p>

      {question.type === 'choice' ? (
        <div className="space-y-1.5">
          {(question.options || []).map((option, optionIndex) => (
            <label
              key={optionIndex}
              className={cn(
                'flex items-start gap-2 px-3 py-2 rounded-lg border cursor-pointer text-xs transition-colors',
                value === String(optionIndex)
                  ? 'border-accent-primary/50 bg-accent-primary/10 text-white'
                  : 'border-dark-600 bg-dark-800/60 text-gray-300 hover:border-dark-500',
              )}
            >
              <input
                type="radio"
                name={question.id}
                checked={value === String(optionIndex)}
                onChange={() => onChange(String(optionIndex))}
                disabled={disabled}
                className="mt-0.5"
              />
              <span>
                {String.fromCharCode(65 + optionIndex)}. {option}
              </span>
            </label>
          ))}
        </div>
      ) : question.type === 'calc' ? (
        <div className="space-y-1.5">
          <input
            value={value}
            onChange={e => onChange(e.target.value)}
            disabled={disabled}
            placeholder={question.unit ? `请输入数值（${question.unit}）` : '请输入数值'}
            className="w-full px-3 py-2 bg-dark-800 border border-dark-600 rounded-lg text-xs text-white focus:outline-none focus:border-accent-primary/50"
          />
          <p className="text-[10px] text-gray-600">
            答题提示：比例类答案可直接填百分比（例如 18.37%）或小数（0.1837）。
          </p>
        </div>
      ) : (
        <textarea
          value={value}
          onChange={e => onChange(e.target.value)}
          disabled={disabled}
          rows={5}
          placeholder="请给出问题定位思路与具体动作，越具体得分越高"
          className="w-full px-3 py-2 bg-dark-800 border border-dark-600 rounded-lg text-xs text-white resize-none focus:outline-none focus:border-accent-primary/50"
        />
      )}

      {result && (
        <div className="mt-3 text-[11px] space-y-1 border-t border-dark-700 pt-2">
          {result.detail && <p className="text-gray-400">{result.detail}</p>}
          {question.type === 'calc' && result.standard_answer != null && (
            <p className="text-sky-400">
              标准答案：{Array.isArray(result.standard_answer) ? result.standard_answer.join(' , ') : result.standard_answer}
            </p>
          )}
          {question.type === 'choice' && result.standard_answer != null && (
            <p className="text-sky-400">正确答案：{String.fromCharCode(65 + Number(result.standard_answer))}</p>
          )}
          {result.explanation && <p className="text-gray-500">解析：{result.explanation}</p>}
          {question.type === 'case' && result.reference_answer && (
            <p className="text-gray-500 leading-relaxed">参考要点：{result.reference_answer}</p>
          )}
          {result.score >= 10 && (
            <p className="text-emerald-400 flex items-center gap-1">
              <CheckCircle2 size={11} /> 满分
            </p>
          )}
        </div>
      )}
    </div>
  )
}
