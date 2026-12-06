import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Copy, Download, ExternalLink, Film, Search, Trash2 } from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Input,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
} from '../components/ui'
import { fmtBytes, fmtDate, relativeTime } from '../lib/format'

export default function History() {
  const { toast, errorText, projects, refreshProjects, selectProject, activeId } = useApp()
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    ;(async () => {
      await refreshProjects()
      setLoading(false)
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const filtered = useMemo(
    () =>
      projects.filter((project) => {
        const matchesSearch =
          !search ||
          project.title.toLowerCase().includes(search.toLowerCase()) ||
          project.topic.toLowerCase().includes(search.toLowerCase())
        const matchesStatus = !statusFilter || project.status === statusFilter
        return matchesSearch && matchesStatus
      }),
    [projects, search, statusFilter],
  )

  async function open(project: any) {
    selectProject(project.id)
    navigate('/editor')
  }

  async function duplicate(project: any) {
    setBusy(`dup-${project.id}`)
    try {
      const copy = await endpoints.duplicateProject(project.id)
      await refreshProjects()
      toast(`Duplicated as “${copy.title}”`, 'success')
    } catch (duplicateError) {
      setError(errorText(duplicateError))
    } finally {
      setBusy(null)
    }
  }

  async function remove(project: any) {
    if (
      !window.confirm(
        `Delete “${project.title}”? This removes the project, its scenes, audio, exports and thumbnails from disk.`,
      )
    )
      return
    setBusy(`del-${project.id}`)
    try {
      await endpoints.deleteProject(project.id)
      if (activeId === project.id) selectProject(null)
      await refreshProjects()
      toast('Project deleted', 'success')
    } catch (deleteError) {
      setError(errorText(deleteError))
    } finally {
      setBusy(null)
    }
  }

  async function exportData(project: any) {
    setBusy(`exp-${project.id}`)
    try {
      const [detail, overview] = await Promise.all([
        endpoints.project(project.id),
        endpoints.overview(project.id),
      ])
      const payload = {
        exported_at: new Date().toISOString(),
        project: detail,
        pipeline: overview.steps,
        script: overview.script,
      }
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `${project.title.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}-docuflow.json`
      anchor.click()
      URL.revokeObjectURL(url)
      toast('Project data exported', 'success')
    } catch (exportError) {
      setError(errorText(exportError))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 14"
        title="Project history"
        subtitle="Every documentary stays resumable — script, scenes, audio, visuals and exports are all persisted in SQLite."
        actions={
          <Button variant="primary" onClick={() => navigate('/new')}>
            New documentary
          </Button>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <Card className="!p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[240px] flex-1">
            <label className="label">Search</label>
            <div className="relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Title or topic…"
                className="!pl-9"
              />
            </div>
          </div>
          <div className="min-w-[200px]">
            <label className="label">Status</label>
            <Select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              options={[
                { value: '', label: 'All statuses' },
                ...['draft', 'researched', 'scripted', 'scenes_ready', 'narrated', 'visuals_ready',
                  'subtitled', 'rendering', 'rendered', 'published', 'failed'].map((status) => ({
                  value: status,
                  label: status.replace('_', ' '),
                })),
              ]}
            />
          </div>
          <Badge>{filtered.length} of {projects.length}</Badge>
        </div>
      </Card>

      {loading ? (
        <Spinner label="Loading projects…" />
      ) : !filtered.length ? (
        <EmptyState
          icon={<Film size={26} />}
          title="No projects match"
          description="Adjust the filters, or create a new documentary to get started."
          action={
            <Button variant="primary" onClick={() => navigate('/new')}>
              Create documentary
            </Button>
          }
        />
      ) : (
        <Card padded={false}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-[12.5px]">
              <thead>
                <tr className="border-b border-white/[0.06] text-[10.5px] uppercase tracking-[0.14em] text-slate-500">
                  <th className="px-4 py-3 font-medium">Project</th>
                  <th className="px-3 py-3 font-medium">Language</th>
                  <th className="px-3 py-3 font-medium">Duration</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                  <th className="px-3 py-3 font-medium">Updated</th>
                  <th className="px-3 py-3 font-medium">Output</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.04]">
                {filtered.map((project) => (
                  <tr key={project.id} className="transition hover:bg-white/[0.02]">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <div className="h-9 w-14 shrink-0 overflow-hidden rounded-md border border-white/10 bg-ink-900">
                          {project.thumbnail_path_url ? (
                            <img src={project.thumbnail_path_url} alt="" className="h-full w-full object-cover" />
                          ) : (
                            <div className="flex h-full items-center justify-center text-slate-700">
                              <Film size={14} />
                            </div>
                          )}
                        </div>
                        <div className="min-w-0">
                          <div className="truncate font-medium text-slate-200">{project.title}</div>
                          <div className="truncate text-[10.5px] text-slate-500">{project.topic}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-slate-400">
                      {project.language === 'hi' ? 'हिन्दी' : 'English'}
                    </td>
                    <td className="px-3 py-3 text-slate-400">{project.duration_minutes} min</td>
                    <td className="px-3 py-3">
                      <StatusBadge status={project.status} />
                    </td>
                    <td className="px-3 py-3 text-slate-500">{relativeTime(project.updated_at)}</td>
                    <td className="px-3 py-3">
                      {project.final_video_path_url ? (
                        <a
                          href={project.final_video_path_url}
                          target="_blank"
                          rel="noreferrer"
                          className="link inline-flex items-center gap-1 text-[11px]"
                        >
                          <ExternalLink size={11} /> MP4
                        </a>
                      ) : (
                        <span className="text-[11px] text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <Button
                          className="!px-2.5 !py-1.5 !text-[11px]"
                          onClick={() => open(project)}
                        >
                          Open
                        </Button>
                        <button
                          onClick={() => duplicate(project)}
                          className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
                          title="Duplicate"
                        >
                          <Copy size={12} />
                        </button>
                        <button
                          onClick={() => exportData(project)}
                          className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
                          title="Export project JSON"
                        >
                          <Download size={12} />
                        </button>
                        <button
                          onClick={() => remove(project)}
                          className="rounded-lg border border-red-500/20 p-1.5 text-red-400 hover:bg-red-500/10"
                          title="Delete project"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
