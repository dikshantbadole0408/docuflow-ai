import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, ApiError, endpoints } from './api'

export type ToastKind = 'success' | 'error' | 'info'
export interface Toast {
  id: number
  message: string
  kind: ToastKind
}

interface AppState {
  projects: any[]
  activeId: number | null
  activeProject: any | null
  settings: Record<string, any>
  options: any
  loading: boolean
  theme: 'dark' | 'light'
  setTheme: (theme: 'dark' | 'light') => void
  selectProject: (id: number | null) => void
  refreshProjects: () => Promise<void>
  refreshActive: () => Promise<void>
  refreshSettings: () => Promise<void>
  toast: (message: string, kind?: ToastKind) => void
  toasts: Toast[]
  dismissToast: (id: number) => void
  errorText: (error: unknown) => string
}

const AppContext = createContext<AppState | null>(null)

const ACTIVE_KEY = 'docuflow.activeProject'
const THEME_KEY = 'docuflow.theme'

export function AppProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<any[]>([])
  const [activeId, setActiveId] = useState<number | null>(() => {
    const stored = localStorage.getItem(ACTIVE_KEY)
    return stored ? Number(stored) : null
  })
  const [activeProject, setActiveProject] = useState<any | null>(null)
  const [settings, setSettings] = useState<Record<string, any>>({})
  const [options, setOptions] = useState<any>({})
  const [loading, setLoading] = useState(true)
  const [toasts, setToasts] = useState<Toast[]>([])
  const [theme, setThemeState] = useState<'dark' | 'light'>(
    () => (localStorage.getItem(THEME_KEY) as 'dark' | 'light') || 'dark',
  )

  const toast = useCallback((message: string, kind: ToastKind = 'info') => {
    const id = Date.now() + Math.random()
    setToasts((current) => [...current, { id, message, kind }])
    window.setTimeout(() => {
      setToasts((current) => current.filter((t) => t.id !== id))
    }, kind === 'error' ? 7000 : 4200)
  }, [])

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((t) => t.id !== id))
  }, [])

  const errorText = useCallback((error: unknown) => {
    if (error instanceof ApiError) return error.detail
    if (error instanceof Error) return error.message
    return String(error)
  }, [])

  const refreshProjects = useCallback(async () => {
    try {
      const data = await endpoints.projects()
      setProjects(data.items ?? [])
    } catch (error) {
      toast(errorText(error), 'error')
    }
  }, [toast, errorText])

  const refreshActive = useCallback(async () => {
    if (!activeId) {
      setActiveProject(null)
      return
    }
    try {
      const project = await endpoints.project(activeId)
      setActiveProject(project)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setActiveId(null)
        localStorage.removeItem(ACTIVE_KEY)
        setActiveProject(null)
      } else {
        toast(errorText(error), 'error')
      }
    }
  }, [activeId, toast, errorText])

  const refreshSettings = useCallback(async () => {
    try {
      const [settingsData, optionsData] = await Promise.all([endpoints.settings(), endpoints.options()])
      setSettings(settingsData.values ?? {})
      setOptions(optionsData ?? {})
    } catch (error) {
      toast(errorText(error), 'error')
    }
  }, [toast, errorText])

  const selectProject = useCallback((id: number | null) => {
    setActiveId(id)
    if (id) localStorage.setItem(ACTIVE_KEY, String(id))
    else localStorage.removeItem(ACTIVE_KEY)
  }, [])

  const setTheme = useCallback((next: 'dark' | 'light') => {
    setThemeState(next)
    localStorage.setItem(THEME_KEY, next)
  }, [])

  useEffect(() => {
    const root = document.documentElement
    root.classList.toggle('dark', theme === 'dark')
    root.classList.toggle('light', theme === 'light')
  }, [theme])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      await Promise.all([refreshProjects(), refreshSettings()])
      if (!cancelled) setLoading(false)
    })()
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    refreshActive()
  }, [refreshActive])

  useEffect(() => {
    ;(async () => {
      try {
        const data = await api.get<any>('/api/settings')
        setSettings(data.values ?? {})
      } catch {
        /* ignore */
      }
    })()
  }, [])

  const value = useMemo<AppState>(
    () => ({
      projects,
      activeId,
      activeProject,
      settings,
      options,
      loading,
      theme,
      setTheme,
      selectProject,
      refreshProjects,
      refreshActive,
      refreshSettings,
      toast,
      toasts,
      dismissToast,
      errorText,
    }),
    [
      projects, activeId, activeProject, settings, options, loading, theme, setTheme,
      selectProject, refreshProjects, refreshActive, refreshSettings, toast, toasts,
      dismissToast, errorText,
    ],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp(): AppState {
  const context = useContext(AppContext)
  if (!context) throw new Error('useApp must be used inside AppProvider')
  return context
}

/** Convenience hook for pages that need the active project id. */
export function useProjectId(): number | null {
  return useApp().activeId
}
