import { useCallback, useEffect, useMemo, useState } from 'react'
import { BrowserRouter, useLocation, useNavigate } from 'react-router-dom'
import ErrorBoundary from './components/ErrorBoundary'
import Sidebar from './components/Sidebar'
import PrimarySidebar from './components/PrimarySidebar'
import ChatView from './components/ChatView'
import SearchView from './components/SearchView'
import AIChat from './components/AIChat'
import ExportView from './components/ExportView'
import AdminView from './components/AdminView'
import ReviewCenter from './components/ReviewCenter'
import CustomDataView from './components/CustomDataView'
import MaterialView from './components/MaterialView'
import ExtractorView from './components/ExtractorView'
import QuizView from './components/QuizView'
import LoginPage from './components/LoginPage'
import ToastContainer from './components/Toast'
import { ToastProvider } from './contexts/ToastContext'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import { Thread } from './types'
import { getAppMainLayoutClasses } from './appLayout'
import { buildChatPath, buildViewPath, getChatRouteState, getViewModeFromPath, type ViewMode } from './appRoutes'
import { AUTH_REQUEST_LOGIN_EVENT, AUTH_UNAUTHORIZED_EVENT } from './utils/authEvents'

function AppContent() {
  const layoutClasses = getAppMainLayoutClasses()
  const location = useLocation()
  const navigate = useNavigate()
  const [selectedThread, setSelectedThread] = useState<Thread | null>(null)
  const [targetMessageId, setTargetMessageId] = useState<number | null>(null)
  const [showLogin, setShowLogin] = useState(false)
  const { isAuthenticated } = useAuth()

  const viewMode = useMemo(() => getViewModeFromPath(location.pathname), [location.pathname])
  const routeState = useMemo(
    () => getChatRouteState(location.pathname, location.search),
    [location.pathname, location.search],
  )

  // 需要登录的操作（审核、导出等）返回 401 时，直接弹登录框，避免用户只看到“操作失败”
  useEffect(() => {
    const handleUnauthorized = () => setShowLogin(true)
    window.addEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized)
    window.addEventListener(AUTH_REQUEST_LOGIN_EVENT, handleUnauthorized)
    return () => {
      window.removeEventListener(AUTH_UNAUTHORIZED_EVENT, handleUnauthorized)
      window.removeEventListener(AUTH_REQUEST_LOGIN_EVENT, handleUnauthorized)
    }
  }, [])

  const openView = useCallback(
    (mode: ViewMode) => {
      navigate(buildViewPath(mode, routeState.threadId))
    },
    [navigate, routeState.threadId],
  )

  const openChat = useCallback(
    (thread: Thread) => {
      setSelectedThread(thread)
      setTargetMessageId(null)
      navigate(buildChatPath(thread.thread_id))
    },
    [navigate],
  )

  const handleJumpToMessage = useCallback(
    (thread: Thread, messageId: number) => {
      setSelectedThread(thread)
      setTargetMessageId(messageId)
      navigate(buildChatPath(thread.thread_id, messageId))
    },
    [navigate],
  )

  const loginVisible = showLogin && (!isAuthenticated || viewMode === 'chat')

  return (
    <>
      <div className={layoutClasses.main}>
        <PrimarySidebar
          currentView={viewMode}
          onOpenChat={() => openView('chat')}
          onOpenSearch={() => openView('search')}
          onOpenAI={() => openView('ai')}
          onOpenExport={() => openView('export')}
          onOpenAdmin={() => openView('admin')}
          onOpenReview={() => openView('review')}
          onOpenCustom={() => openView('custom')}
          onOpenExtractor={() => openView('extractor')}
          onOpenMaterials={() => openView('materials')}
          onOpenQuiz={() => openView('quiz')}
          onLoginClick={() => setShowLogin(true)}
        />

        {viewMode === 'chat' ? (
          <div className="flex-1 flex min-w-0">
            <div className="w-80 flex-shrink-0">
              <Sidebar selectedThread={selectedThread} onSelectThread={openChat} />
            </div>
            <main className="flex-1 min-w-0">
              {selectedThread ? (
                <ChatView
                  thread={selectedThread}
                  targetMessageId={targetMessageId}
                  onTargetReached={() => {
                    setTargetMessageId(null)
                    navigate(buildChatPath(selectedThread.thread_id), { replace: true })
                  }}
                />
              ) : (
                <EmptyState />
              )}
            </main>
          </div>
        ) : (
          <main className="flex-1 min-w-0 overflow-hidden">
            {viewMode === 'search' ? (
              <SearchView onJumpToMessage={handleJumpToMessage} />
            ) : viewMode === 'ai' ? (
              <AIChat />
            ) : viewMode === 'export' ? (
              <ExportView />
            ) : viewMode === 'admin' ? (
              <AdminView />
            ) : viewMode === 'review' ? (
              <ReviewCenter />
            ) : viewMode === 'custom' ? (
              <CustomDataView />
            ) : viewMode === 'extractor' ? (
              <ExtractorView />
            ) : viewMode === 'materials' ? (
              <MaterialView />
            ) : (
              <QuizView />
            )}
          </main>
        )}
      </div>
      {loginVisible && (
        <LoginPage
          onClose={() => setShowLogin(false)}
          onSuccess={() => setShowLogin(false)}
          canClose={isAuthenticated}
        />
      )}
    </>
  )
}

function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppContent />
            <ToastContainer />
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>
  )
}

function EmptyState() {
  return (
    <div className="flex-1 h-full flex flex-col items-center justify-center relative overflow-hidden">
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-accent-primary/5 rounded-full blur-[120px] pointer-events-none"></div>

      <div className="text-center animate-fade-in relative z-10 max-w-lg">
        <div className="w-24 h-24 mx-auto mb-8 rounded-3xl bg-dark-700/50 flex items-center justify-center shadow-2xl border border-dark-600/50">
          <svg className="w-12 h-12 text-accent-primary/80" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
          </svg>
        </div>
        <h2 className="text-4xl font-extrabold tracking-tighter text-white mb-3">HomeLoom</h2>
        <h3 className="text-xl text-accent-primary font-medium mb-6">跨境电商家纺数据中台</h3>
        <p className="text-gray-500 text-base leading-relaxed mb-10 font-light">
          ← 从左侧选择一个亚马逊买家会话开始
        </p>
      </div>
    </div>
  )
}

export default App
