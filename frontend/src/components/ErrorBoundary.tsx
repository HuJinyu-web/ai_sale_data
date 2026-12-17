import { Component, ErrorInfo, ReactNode } from 'react'
import { AlertTriangle, RotateCcw } from 'lucide-react'

interface Props {
  children: ReactNode
}

interface State {
  error: Error | null
  info: string
}

/**
 * 全局渲染兜底：任何一个组件抛错都不会再让整页变成白屏，
 * 而是显示可读的错误信息 + 一键重试（重新挂载子树）。
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null, info: '' }

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('[ErrorBoundary]', error, errorInfo)
    this.setState({ info: errorInfo.componentStack || '' })
  }

  private handleReset = () => {
    this.setState({ error: null, info: '' })
  }

  private handleReload = () => {
    window.location.reload()
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <div className="h-screen w-full flex items-center justify-center bg-dark-800 p-6">
        <div className="max-w-xl w-full bg-dark-900/70 border border-rose-500/30 rounded-2xl p-6 space-y-4">
          <div className="flex items-center gap-2 text-rose-400">
            <AlertTriangle size={18} />
            <h1 className="text-base font-semibold">页面渲染出错了</h1>
          </div>
          <p className="text-sm text-gray-300 leading-relaxed break-all">
            {this.state.error.message || String(this.state.error)}
          </p>
          {this.state.info && (
            <pre className="text-[10px] text-gray-500 bg-dark-950/60 border border-dark-700 rounded-lg p-3 max-h-40 overflow-auto">
              {this.state.info.slice(0, 1200)}
            </pre>
          )}
          <div className="flex items-center gap-2">
            <button
              onClick={this.handleReset}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-accent-primary/20 text-accent-primary hover:bg-accent-primary/30"
            >
              <RotateCcw size={13} /> 重试
            </button>
            <button
              onClick={this.handleReload}
              className="px-3 py-1.5 rounded-lg text-xs bg-dark-800 border border-dark-600 text-gray-300 hover:text-white"
            >
              刷新页面
            </button>
          </div>
        </div>
      </div>
    )
  }
}
