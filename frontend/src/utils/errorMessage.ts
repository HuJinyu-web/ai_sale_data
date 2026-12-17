/**
 * 统一把后端错误转成「可直接渲染的字符串」。
 *
 * 后端有两类错误体：
 *   {"detail": "字符串"}                        FastAPI 默认
 *   {"detail": {"code": 40100, "message": "..."}}  自定义业务错误
 *
 * 直接把 detail 塞进 JSX 会触发
 * "Objects are not valid as a React child" → 整棵 React 树被卸载 → 白屏。
 * 因此所有展示错误的地方都必须走这里。
 */
export function getErrorMessage(error: unknown, fallback: string): string {
  const err = error as any
  const detail = err?.response?.data?.detail

  if (typeof detail === 'string' && detail.trim()) return detail

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: any) => (typeof item?.msg === 'string' ? item.msg : ''))
      .filter(Boolean)
    if (messages.length > 0) return messages.join('；')
  }

  if (detail && typeof detail === 'object') {
    for (const key of ['message', 'msg', 'error']) {
      const value = (detail as any)[key]
      if (typeof value === 'string' && value.trim()) return value
    }
  }

  const responseDetail = err?.response?.data
  if (typeof responseDetail === 'string' && responseDetail.trim()) return responseDetail
  if (responseDetail && typeof responseDetail === 'object') {
    for (const key of ['message', 'msg', 'error']) {
      const value = (responseDetail as any)[key]
      if (typeof value === 'string' && value.trim()) return value
    }
  }

  if (typeof err?.message === 'string' && err.message.trim()) return err.message

  return fallback
}

/** 是否是登录态失效（需要弹出登录框而不是报错） */
export function isUnauthorized(error: unknown): boolean {
  const status = (error as any)?.response?.status
  return status === 401 || status === 403
}
