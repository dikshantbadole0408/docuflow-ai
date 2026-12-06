import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  AudioLines,
  Bot,
  Clapperboard,
  CircleAlert,
  CheckCircle2,
  Film,
  FolderClock,
  Image as ImageIcon,
  Info,
  Languages,
  Layers,
  LayoutDashboard,
  Moon,
  Move3d,
  Music4,
  Plus,
  Search,
  Settings as SettingsIcon,
  Sparkles,
  Subtitles,
  Sun,
  UploadCloud,
  Wand2,
  X,
} from 'lucide-react'
import { useApp } from '../lib/store'
import { StatusBadge } from './ui'

type NavItem = { to: string; label: string; icon: typeof LayoutDashboard }
type NavGroup = { label: string; items: NavItem[] }

// Ordered by the production pipeline, not by when the feature was built.
const NAV: NavGroup[] = [
  {
    label: 'Plan',
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/new', label: 'New Documentary', icon: Plus },
      { to: '/research', label: 'Research Studio', icon: Search },
    ],
  },
  {
    label: 'Write',
    items: [
      { to: '/script', label: 'Script Editor', icon: Wand2 },
      { to: '/scenes', label: 'Scene Planner', icon: Layers },
    ],
  },
  {
    label: 'Produce',
    items: [
      { to: '/animation', label: 'Blender Animation', icon: Move3d },
      { to: '/voice', label: 'Voice Studio', icon: AudioLines },
      { to: '/visuals', label: 'Visual Library', icon: ImageIcon },
      { to: '/editor', label: 'Timeline Editor', icon: Clapperboard },
      { to: '/subtitles', label: 'Subtitles', icon: Subtitles },
      { to: '/music', label: 'Music Studio', icon: Music4 },
      { to: '/automation', label: 'Automatic Production', icon: Bot },
    ],
  },
  {
    label: 'Publish',
    items: [
      { to: '/thumbnail', label: 'Thumbnail Studio', icon: Film },
      { to: '/seo', label: 'YouTube SEO', icon: Sparkles },
      { to: '/publishing', label: 'Export & Publishing', icon: UploadCloud },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/history', label: 'Project History', icon: FolderClock },
      { to: '/settings', label: 'Settings', icon: SettingsIcon },
    ],
  },
]

const TITLES: Record<string, string> = Object.fromEntries(
  NAV.flatMap((group) => group.items.map((item) => [item.to, item.label])),
)

// Which pipeline stage a project status implies, used by the header stepper.
const STATUS_STAGE: Record<string, number> = {
  draft: 0,
  researched: 0,
  scripted: 1,
  scenes_ready: 2,
  narrated: 3,
  visuals_ready: 4,
  subtitled: 4,
  rendering: 5,
  rendered: 6,
  published: 6,
  failed: -1,
}

const STEPS: { label: string; to: string }[] = [
  { label: 'Research', to: '/research' },
  { label: 'Script', to: '/script' },
  { label: 'Scenes', to: '/scenes' },
  { label: 'Voice', to: '/voice' },
  { label: 'Visuals', to: '/visuals' },
  { label: 'Render', to: '/editor' },
]

function Toasts() {
  const { toasts, dismissToast } = useApp()
  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-[60] flex w-full max-w-sm flex-col gap-2">
      {toasts.map((toast) => {
        const tone =
          toast.kind === 'success'
            ? 'border-emerald-500/30 bg-ink-850 text-emerald-100'
            : toast.kind === 'error'
              ? 'border-red-500/30 bg-ink-850 text-red-100'
              : 'border-white/10 bg-ink-850 text-slate-200'
        const Icon =
          toast.kind === 'success' ? CheckCircle2 : toast.kind === 'error' ? CircleAlert : Info
        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex animate-fade-up items-start gap-2.5 rounded-md border px-4 py-3 text-[13px] shadow-overlay ${tone}`}
          >
            <Icon size={15} className="mt-0.5 shrink-0 opacity-80" />
            <span className="flex-1 leading-relaxed">{toast.message}</span>
            <button
              onClick={() => dismissToast(toast.id)}
              className="opacity-50 hover:opacity-100"
              aria-label="Dismiss"
            >
              <X size={13} />
            </button>
          </div>
        )
      })}
    </div>
  )
}

export default function Layout() {
  const { projects, activeId, activeProject, selectProject, theme, setTheme, refreshProjects } = useApp()
  const location = useLocation()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    setMobileOpen(false)
  }, [location.pathname])

  useEffect(() => {
    refreshProjects()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const title = TITLES[location.pathname] || 'DocuFlow AI'
  const stage = STATUS_STAGE[activeProject?.status || 'draft'] ?? 0
  const inPipeline = Boolean(activeProject)

  return (
    <div className="flex min-h-screen bg-ink-950">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[232px] flex-col border-r border-white/[0.07] bg-ink-900 transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center gap-2.5 border-b border-white/[0.06] px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-ink-850 text-gold-400">
            <Film size={16} strokeWidth={2.2} />
          </div>
          <div className="min-w-0">
            <div className="truncate text-[14px] font-semibold tracking-tight text-slate-100">DocuFlow AI</div>
            <div className="text-[10px] uppercase tracking-[0.16em] text-slate-600">Documentary Studio</div>
          </div>
          <button
            className="ml-auto rounded p-1 text-slate-500 hover:text-white lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={17} />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV.map((group) => (
            <div key={group.label} className="mb-4">
              <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-600">
                {group.label}
              </div>
              <div className="space-y-px">
                {group.items.map((item) => {
                  const Icon = item.icon
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/'}
                      className={({ isActive }) =>
                        `relative flex items-center gap-2.5 rounded-md py-1.5 pl-3 pr-2 text-[13px] transition ${
                          isActive
                            ? 'bg-white/[0.05] font-medium text-slate-100'
                            : 'text-slate-400 hover:bg-white/[0.025] hover:text-slate-200'
                        }`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {isActive && (
                            <span className="absolute inset-y-1 left-0 w-0.5 rounded-full bg-gold-400" />
                          )}
                          <Icon size={15} className="shrink-0 opacity-80" />
                          <span className="truncate">{item.label}</span>
                        </>
                      )}
                    </NavLink>
                  )
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-white/[0.06] p-3">
          <div className="flex items-center justify-between text-[10px] uppercase tracking-[0.12em] text-slate-600">
            <span>Active project</span>
            {activeProject && <StatusBadge status={activeProject.status} />}
          </div>
          <div className="mt-1.5 truncate text-[13px] font-medium text-slate-200">
            {activeProject?.title || 'None selected'}
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-500">
            {activeProject ? (
              <>
                <Languages size={11} />
                {activeProject.language === 'hi' ? 'Hindi' : 'English'}
                <span className="text-slate-700">·</span>
                {activeProject.duration_minutes} min
              </>
            ) : (
              'Create a project to begin'
            )}
          </div>
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} />
      )}

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-white/[0.07] bg-ink-950/95 backdrop-blur">
          <div className="flex h-14 items-center gap-3 px-4 lg:px-7">
            <button
              className="rounded p-1.5 text-slate-400 hover:bg-white/5 hover:text-white lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Layers size={18} />
            </button>
            <div className="min-w-0">
              <div className="truncate text-[13px] font-medium text-slate-200">{title}</div>
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-600">
                {new Date().toLocaleDateString(undefined, {
                  weekday: 'short',
                  day: 'numeric',
                  month: 'short',
                })}
              </div>
            </div>

            <div className="ml-auto flex items-center gap-2">
              <label className="sr-only" htmlFor="project-select">
                Active project
              </label>
              <select
                id="project-select"
                value={activeId ?? ''}
                onChange={(event) => {
                  const value = event.target.value
                  selectProject(value ? Number(value) : null)
                }}
                className="hidden max-w-[260px] rounded-md border border-white/10 bg-ink-900 px-2.5 py-1.5 text-[12px] text-slate-300 outline-none focus:border-gold-400/50 sm:block"
              >
                <option value="">Select project…</option>
                {projects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.title}
                  </option>
                ))}
              </select>

              <button
                onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                className="rounded-md border border-white/10 p-1.5 text-slate-400 transition hover:text-white"
                title="Toggle theme"
                aria-label="Toggle theme"
              >
                {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
              </button>

              <Link to="/new" className="btn-primary !px-3 !py-1.5">
                <Plus size={14} /> New
              </Link>
            </div>
          </div>

          {/* Pipeline stepper: real stage from the active project's status */}
          {inPipeline && (
            <div className="flex items-center gap-1 overflow-x-auto border-t border-white/[0.05] px-4 py-1.5 lg:px-7">
              {STEPS.map((step, index) => {
                const done = stage > index
                const current = stage === index
                return (
                  <button
                    key={step.to}
                    onClick={() => navigate(step.to)}
                    className={`flex shrink-0 items-center gap-1.5 rounded px-2 py-1 text-[11px] transition ${
                      current
                        ? 'bg-gold-400/10 text-gold-300'
                        : done
                          ? 'text-slate-400 hover:text-slate-200'
                          : 'text-slate-600 hover:text-slate-400'
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        current ? 'bg-gold-400' : done ? 'bg-emerald-500/70' : 'bg-white/15'
                      }`}
                    />
                    {step.label}
                    {index < STEPS.length - 1 && <span className="pl-1 text-slate-700">/</span>}
                  </button>
                )
              })}
            </div>
          )}
        </header>

        <main className="flex-1 px-4 py-6 lg:px-7 lg:py-7">
          <div className="mx-auto max-w-[1440px]">
            <Outlet />
          </div>
        </main>

        <footer className="border-t border-white/[0.05] px-4 py-2.5 text-[11px] text-slate-600 lg:px-7">
          <span className="flex flex-wrap items-center gap-x-2">
            DocuFlow AI v1.0.0
            <span className="text-slate-700">·</span>
            local-first documentary production
            <span className="text-slate-700">·</span>
            <button className="hover:text-slate-400" onClick={() => navigate('/settings')}>
              system status
            </button>
          </span>
        </footer>
      </div>

      <Toasts />
    </div>
  )
}

export function ProjectGate({ children }: { children: (id: number) => React.ReactNode }) {
  const { activeId, projects, loading } = useApp()
  if (loading) {
    return <div className="card card-pad text-[13px] text-slate-400">Loading your studio…</div>
  }
  if (!activeId) {
    return (
      <div className="card p-6">
        <h2 className="text-[16px] font-semibold text-slate-100">Pick a documentary to work on</h2>
        <p className="mt-1.5 max-w-xl text-[13px] leading-relaxed text-slate-400">
          Every studio module is attached to a project. Create a new one, or choose an existing
          project in the header.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Link to="/new" className="btn-primary">
            <Plus size={15} /> Create documentary
          </Link>
          <Link to="/history" className="btn-ghost">
            <FolderClock size={15} /> Browse projects ({projects.length})
          </Link>
        </div>
      </div>
    )
  }
  return <>{children(activeId)}</>
}

export function LanguageChip({ language }: { language?: string }) {
  return (
    <span className="chip">
      <Languages size={11} />
      {language === 'hi' ? 'हिन्दी' : 'English'}
    </span>
  )
}
