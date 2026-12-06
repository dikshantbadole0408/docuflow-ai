import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  ArrowUpRight,
  CheckCircle2,
  CircleDashed,
  Clock3,
  Film,
  HardDrive,
  Play,
  Plus,
  Timer,
  TrendingUp,
} from 'lucide-react'
import { endpoints } from '../lib/api'
import { fmtBytes, fmtDate, fmtDuration, relativeTime } from '../lib/format'
import { useApp } from '../lib/store'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Progress,
  SectionTitle,
  Spinner,
  StatCard,
  StatusBadge,
} from '../components/ui'

const STEP_ROUTE: Record<string, string> = {
  research: '/research',
  script: '/script',
  scenes: '/scenes',
  voice: '/voice',
  visuals: '/visuals',
  subtitles: '/subtitles',
  music: '/editor',
  seo: '/seo',
  thumbnail: '/thumbnail',
  render: '/editor',
  publish: '/publishing',
}

export default function Dashboard() {
  const { selectProject, activeProject } = useApp()
  const [data, setData] = useState<any>(null)
  const [overview, setOverview] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const payload = await endpoints.dashboard()
        if (!cancelled) setData(payload)
        if (activeProject?.id) {
          const detail = await endpoints.overview(activeProject.id)
          if (!cancelled) setOverview(detail)
        } else if (!cancelled) {
          setOverview(null)
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [activeProject?.id])

  if (loading && !data) {
    return (
      <div className="py-20">
        <Spinner label="Loading dashboard…" />
      </div>
    )
  }

  const stats = data?.stats ?? {}
  const storage = data?.storage
  const storagePct = storage ? (storage.total_bytes / Math.max(1, storage.disk_total)) * 100 : 0

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Production overview"
        title="Studio dashboard"
        subtitle="Every stage from topic research to the final YouTube upload, tracked in one place."
        actions={
          <>
            <Link to="/history" className="btn-ghost">
              Project history
            </Link>
            <Link to="/new" className="btn-primary">
              <Plus size={16} /> Quick create
            </Link>
          </>
        }
      />

      {/* Hero + active project pipeline */}
      <div className="grid gap-4 lg:grid-cols-[1.35fr_1fr]">
        <div className="card relative overflow-hidden p-6">
          <div className="absolute inset-y-0 left-0 w-px bg-gold-400/40" />
          <div className="relative">
            <div className="chip mb-3">
              <TrendingUp size={12} /> {stats.total_exports || 0} exports ·{' '}
              {fmtDuration(stats.total_video_seconds)} of finished video
            </div>
            <h2 className="max-w-lg text-[26px] font-semibold leading-tight tracking-tight">
              <span className="text-slate-50">From topic to documentary.</span>
              <br />
              <span className="text-slate-400">Automatically.</span>
            </h2>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-400">
              Give DocuFlow a subject. It researches with real sources, writes a timed script,
              narrates it, builds a scene timeline and renders a real MP4 with FFmpeg.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Button variant="primary" onClick={() => navigate('/new')} icon={<Play size={15} />}>
                Start a new documentary
              </Button>
              {activeProject && (
                <Button
                  onClick={() => navigate(STEP_ROUTE[overview?.next_step] || '/editor')}
                  icon={<ArrowUpRight size={15} />}
                >
                  Continue “{activeProject.title.slice(0, 22)}…”
                </Button>
              )}
            </div>
          </div>
        </div>

        <Card>
          <SectionTitle
            title="Active production"
            hint={
              activeProject
                ? `${activeProject.category} · ${activeProject.duration_minutes} min target`
                : 'No project selected'
            }
            right={activeProject ? <StatusBadge status={activeProject.status} /> : undefined}
          />
          {!activeProject && (
            <p className="text-sm text-slate-500">
              Select a project in the top bar, or create one to see the pipeline status here.
            </p>
          )}
          {activeProject && overview && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                {overview.steps.map((step: any) => (
                  <button
                    key={step.key}
                    onClick={() => navigate(STEP_ROUTE[step.key] || '/editor')}
                    className="flex items-start gap-2 rounded-xl border border-white/[0.06] bg-white/[0.015] px-2.5 py-2 text-left transition hover:border-gold-400/30 hover:bg-gold-400/[0.04]"
                  >
                    {step.done ? (
                      <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-emerald-400" />
                    ) : (
                      <CircleDashed size={14} className="mt-0.5 shrink-0 text-slate-600" />
                    )}
                    <span className="min-w-0">
                      <span className="block truncate text-[12px] font-medium text-slate-200">
                        {step.label}
                      </span>
                      <span className="block truncate text-[10px] text-slate-500">{step.detail}</span>
                    </span>
                  </button>
                ))}
              </div>
              <div>
                <div className="mb-1.5 flex justify-between text-[11px] text-slate-500">
                  <span>
                    {overview.steps.filter((s: any) => s.done).length}/{overview.steps.length} stages
                    complete
                  </span>
                  <span>
                    {Math.round(
                      (overview.steps.filter((s: any) => s.done).length / overview.steps.length) * 100,
                    )}
                    %
                  </span>
                </div>
                <Progress
                  value={
                    (overview.steps.filter((s: any) => s.done).length / overview.steps.length) * 100
                  }
                />
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Stats */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <StatCard label="Projects" value={stats.total_projects ?? 0} icon={<Film size={16} />} hint="All time" />
        <StatCard
          label="Completed"
          value={stats.completed_projects ?? 0}
          icon={<CheckCircle2 size={16} />}
          accent="mint"
          hint="Rendered or published"
        />
        <StatCard
          label="In progress"
          value={stats.pending_projects ?? 0}
          icon={<CircleDashed size={16} />}
          accent="violet"
          hint="Unfinished productions"
        />
        <StatCard
          label="Video length"
          value={fmtDuration(stats.total_video_seconds)}
          icon={<Timer size={16} />}
          accent="sky"
          hint={`${stats.total_exports ?? 0} exports`}
        />
        <StatCard
          label="Render time"
          value={fmtDuration(stats.render_time_seconds)}
          icon={<Clock3 size={16} />}
          accent="rose"
          hint="CPU time spent"
        />
        <StatCard
          label="Storage"
          value={fmtBytes(stats.storage_bytes)}
          icon={<HardDrive size={16} />}
          hint={`${fmtBytes(stats.disk_free_bytes)} free`}
        />
      </div>

      {/* Chart + storage */}
      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <Card>
          <SectionTitle title="Production activity" hint="Projects created and videos exported" />
          <div className="h-[230px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.chart ?? []} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="createdFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#f5b942" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#f5b942" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="renderedFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.3} />
                    <stop offset="100%" stopColor="#a78bfa" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 6" stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    background: '#0a101c',
                    border: '1px solid rgba(255,255,255,0.08)',
                    borderRadius: 12,
                    fontSize: 12,
                  }}
                  labelStyle={{ color: '#e2e8f0' }}
                />
                <Area
                  type="monotone"
                  dataKey="created"
                  name="Projects"
                  stroke="#f5b942"
                  strokeWidth={2}
                  fill="url(#createdFill)"
                />
                <Area
                  type="monotone"
                  dataKey="rendered"
                  name="Exports"
                  stroke="#a78bfa"
                  strokeWidth={2}
                  fill="url(#renderedFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <SectionTitle title="Storage usage" hint={storage?.storage_dir} />
          <div className="space-y-2.5">
            {Object.entries(storage?.folders ?? {}).map(([name, info]: [string, any]) => {
              const pct = storage?.total_bytes ? (info.bytes / storage.total_bytes) * 100 : 0
              return (
                <div key={name}>
                  <div className="mb-1 flex justify-between text-[11px]">
                    <span className="capitalize text-slate-400">{name}</span>
                    <span className="text-slate-500">{fmtBytes(info.bytes)}</span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.05]">
                    <div
                      className="h-full rounded-full bg-gold-400/70"
                      style={{ width: `${Math.max(2, pct)}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
          <div className="mt-4 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] text-slate-500">
            <div className="flex justify-between">
              <span>Disk free</span>
              <span className="text-slate-300">{fmtBytes(storage?.disk_free)}</span>
            </div>
            <Progress className="mt-2" value={100 - storagePct} />
          </div>
        </Card>
      </div>

      {/* Recent */}
      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <Card padded={false}>
          <div className="flex items-center justify-between px-5 py-4">
            <SectionTitle title="Recent projects" />
            <Link to="/history" className="text-[12px] text-gold-400 hover:underline">
              View all
            </Link>
          </div>
          {!data?.recent_projects?.length && (
            <div className="px-5 pb-6">
              <EmptyState
                title="No documentaries yet"
                description="Create your first project and DocuFlow will handle the research, script and render."
                action={
                  <Link to="/new" className="btn-primary">
                    <Plus size={16} /> Create documentary
                  </Link>
                }
              />
            </div>
          )}
          <div className="divide-y divide-white/[0.04]">
            {data?.recent_projects?.map((project: any) => (
              <button
                key={project.id}
                onClick={() => {
                  selectProject(project.id)
                  navigate(STEP_ROUTE[project.status === 'draft' ? 'research' : 'editor'] || '/editor')
                }}
                className="flex w-full items-center gap-3 px-5 py-3 text-left transition hover:bg-white/[0.02]"
              >
                <div className="h-11 w-16 shrink-0 overflow-hidden rounded-lg border border-white/10 bg-ink-900">
                  {project.thumbnail_path_url ? (
                    <img src={project.thumbnail_path_url} alt="" className="h-full w-full object-cover" />
                  ) : (
                    <div className="flex h-full items-center justify-center text-slate-700">
                      <Film size={16} />
                    </div>
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[13px] font-medium text-slate-200">{project.title}</div>
                  <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-500">
                    <span>{project.language === 'hi' ? 'हिन्दी' : 'English'}</span>
                    <span>·</span>
                    <span>{project.duration_minutes} min</span>
                    <span>·</span>
                    <span>{relativeTime(project.updated_at)}</span>
                  </div>
                </div>
                <StatusBadge status={project.status} />
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle title="Recent activity" />
          <div className="space-y-3">
            {!data?.activity?.length && <p className="text-sm text-slate-500">Nothing logged yet.</p>}
            {data?.activity?.slice(0, 8).map((item: any) => (
              <div key={item.id} className="flex gap-2.5">
                <div className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-gold-400/70" />
                <div className="min-w-0">
                  <div className="text-[12px] leading-relaxed text-slate-300">{item.message}</div>
                  <div className="text-[10px] text-slate-600">
                    {item.project_title ? `${item.project_title} · ` : ''}
                    {relativeTime(item.created_at)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {data?.recent_exports?.length > 0 && (
        <Card>
          <SectionTitle title="Recent exports" hint="Finished MP4 files ready to publish" />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {data.recent_exports.map((item: any) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3.5 py-3"
              >
                <div className="min-w-0">
                  <div className="truncate text-[12px] font-medium text-slate-200">
                    {item.project_title}
                  </div>
                  <div className="text-[10px] text-slate-500">
                    {fmtDuration(item.duration_sec)} · {fmtBytes(item.size_bytes)} ·{' '}
                    {fmtDate(item.created_at)}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge tone={item.exists ? 'good' : 'bad'}>{item.exists ? 'On disk' : 'Missing'}</Badge>
                  <a
                    href={`/api/exports/download/${item.id}`}
                    className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
                    title="Download"
                  >
                    <ArrowUpRight size={13} />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}
