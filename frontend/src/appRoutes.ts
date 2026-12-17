export type ViewMode =
  | 'chat'
  | 'search'
  | 'ai'
  | 'export'
  | 'admin'
  | 'review'
  | 'custom'
  | 'extractor'
  | 'materials'
  | 'quiz'

const VIEW_PATHS: Record<Exclude<ViewMode, 'chat'>, string> = {
  search: '/search',
  ai: '/ai',
  export: '/export',
  admin: '/admin',
  review: '/review',
  custom: '/custom',
  extractor: '/extractor',
  materials: '/materials',
  quiz: '/quiz',
}

export const getViewModeFromPath = (pathname: string): ViewMode => {
  const normalized = pathname.replace(/\/+$/, '') || '/'

  for (const [viewMode, path] of Object.entries(VIEW_PATHS)) {
    if (normalized === path) {
      return viewMode as Exclude<ViewMode, 'chat'>
    }
  }

  if (normalized === '/' || normalized === '/chat' || normalized.startsWith('/chat/')) {
    return 'chat'
  }

  return 'chat'
}

export const buildChatPath = (threadId?: string | null, messageId?: number | null): string => {
  const basePath = threadId ? `/chat/${encodeURIComponent(threadId)}` : '/chat'

  if (messageId == null) {
    return basePath
  }

  return `${basePath}?messageId=${messageId}`
}

export const buildViewPath = (viewMode: ViewMode, threadId?: string | null, messageId?: number | null): string => {
  if (viewMode === 'chat') {
    return buildChatPath(threadId, messageId)
  }

  return VIEW_PATHS[viewMode]
}

export const getChatRouteState = (
  pathname: string,
  search: string,
): { threadId: string | null; messageId: number | null } => {
  if (getViewModeFromPath(pathname) !== 'chat') {
    return { threadId: null, messageId: null }
  }

  const match = pathname.match(/^\/chat\/([^/?#]+)/)
  const threadId = match ? decodeURIComponent(match[1]) : null
  const rawMessageId = new URLSearchParams(search).get('messageId')
  const messageId = rawMessageId && /^\d+$/.test(rawMessageId) ? Number(rawMessageId) : null

  if (!threadId) {
    return { threadId: null, messageId: null }
  }

  return { threadId, messageId }
}
