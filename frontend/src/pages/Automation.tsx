import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bot, CheckCircle2, Circle, Loader2, Play, RefreshCw, Square, XCircle } from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import { ProjectGate } from '../components/Layout'
import {
  Badge,
  Button,
  Card,
  ErrorNote,
  Field,
  PageHeader,
  Progress,
  SectionTitle,
  Select,
  Spinner,
  Toggle,
} from '../components/ui'
import { fmtDuration } from '../lib/format'

function AutomationBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive, settings } = useApp()
  const [data, setData] = useState<any>(null)
  const [run, setRun] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [options, setOptions] = useState({
    resolution: '720p',
    fps: 24,
    burn_subtitles: true,
    add_music: true,
    add_intro_outro: true,
    refresh_research: false,
    use_llm: true,
  })
  const timer = useRef<number | null>(null)
  const navigate = useNavigate()

  const load = async () => {
    try {
      const result = await endpoints.automationRuns(projectId)
      setData(result)
      const active = (result.runs ?? []).find((item: any) => item.is_active)
      if (active) {
        setRun(active)
        poll(active.id)
      } else if (result.runs?.length) {
        setRun(result.runs[0])
      }
    } catch (loadError) {
      setError(errorText(loadError))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setLoading(true)
    load()
    return () => {
      if (timer.current) window.clearInterval(timer.current)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  const poll = (runId: number) => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = window.setInterval(async () => {
      try {
        const status = await endpoints.automationRun(runId)
        setRun(status)
        if (status.status === 'completed' || status.status === 'failed') {
          if (timer.current) window.clearInterval(timer.current)
          timer.current = null
          await load()
          await refreshActive()
          toast(
            status.status === 'completed'
              ? 'Documentary produced automatically'
              : `Automatic production failed: ${status.error ?? 'unknown'}`,
            status.status === 'completed' ? 'success' : 'error',
          )
        }
      } catch {
        /* transient network error - the next tick retries */
      }
    }, 2500)
  }

  async function start() {
    setBusy('start')
    setError('')
    try {
      const result = await endpoints.startAutomation(projectId, options)
      toast(result.already_running ? 'A run is already in progress' : 'Automatic production started', 'info')
      setRun({ id: result.run_id, status: 'running', stage: 'research', progress: 1, message: 'Starting…' })
      poll(result.run_id)
    } catch (startError) {
      setError(errorText(startError))
    } finally {
      setBusy(null)
    }
  }

  async function cancel() {
    if (!run) return
    setBusy('cancel')
    try {
      await endpoints.cancelAutomation(run.id)
      toast('Cancelling after the current stage', 'info')
    } catch (cancelError) {
      setError(errorText(cancelError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading production runs…" />

  const stages = data?.stages ?? []
  const active = run?.status === 'running' || run?.status === 'queued'

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Mode A"
        title="Automatic documentary"
        subtitle="One button runs the real pipeline: research, script, scenes, narration with automatic pacing, visuals, subtitles, music, render, thumbnail and SEO. Progress comes from the actual jobs."
        actions={
          <>
            <Button onClick={load} icon={<RefreshCw size={15} />}>Refresh</Button>
            {active ? (
              <Button variant="danger" onClick={cancel} loading={busy === 'cancel'} icon={<Square size={14} />}>
                Cancel
              </Button>
            ) : (
              <Button variant="primary" onClick={start} loading={busy === 'start'} icon={<Play size={15} />}>
                Produce documentary
              </Button>
            )}
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <Card>
            <div className="mb-3 flex items-center justify-between">
              <SectionTitle title="Run status" hint={run ? `Run #${run.id}` : 'No run yet'} />
              {run && (
                <Badge tone={run.status === 'completed' ? 'good' : run.status === 'failed' ? 'bad' : 'info'}>
                  {run.status}
                </Badge>
              )}
            </div>
            {!run ? (
              <p className="text-sm text-slate-500">
                Nothing has run yet. Press “Produce documentary” — every stage below is executed for real.
              </p>
            ) : (
              <>
                <Progress value={run.progress ?? 0} />
                <p className="mt-2 text-[12px] text-slate-400">{run.message || run.stage}</p>
                {run.error && <div className="mt-3"><ErrorNote>{run.error}</ErrorNote></div>}
                {run.status === 'completed' && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button onClick={() => navigate('/editor')}>Open video editor</Button>
                    <Button onClick={() => navigate('/thumbnail')}>Thumbnail</Button>
                    <Button onClick={() => navigate('/seo')}>YouTube SEO</Button>
                  </div>
                )}
                {run.result?.duration ? (
                  <p className="mt-3 text-[11px] text-slate-500">
                    Output: {fmtDuration(run.result.duration)} · {run.result.scenes} scenes ·{' '}
                    {run.result.subtitle_cues} cues
                  </p>
                ) : null}
              </>
            )}
          </Card>

          <Card>
            <SectionTitle title="Pipeline" hint="Completed stages are backed by real artefacts" />
            <div className="space-y-1.5">
              {stages.map((stage: any) => {
                const done = (run?.progress ?? 0) >= stage.progress && run?.status !== 'failed'
                const current = run?.stage === stage.key
                return (
                  <div key={stage.key} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[12px] hover:bg-white/[0.02]">
                    {current && active ? (
                      <Loader2 size={14} className="animate-spin text-gold-300" />
                    ) : done ? (
                      <CheckCircle2 size={14} className="text-emerald-400" />
                    ) : (
                      <Circle size={14} className="text-slate-600" />
                    )}
                    <span className={done ? 'text-slate-300' : 'text-slate-500'}>{stage.label}</span>
                    <span className="ml-auto text-[10px] text-slate-600">{stage.progress}%</span>
                  </div>
                )
              })}
            </div>
          </Card>

          {!!data?.runs?.length && (
            <Card>
              <SectionTitle title="History" hint="Every run keeps its own result and errors" />
              <div className="space-y-1.5">
                {data.runs.map((item: any) => (
                  <button
                    key={item.id}
                    onClick={() => setRun(item)}
                    className="flex w-full items-center gap-2 rounded-lg border border-white/[0.05] px-3 py-2 text-left text-[11px] hover:bg-white/[0.03]"
                  >
                    <span className="text-slate-400">#{item.id}</span>
                    <Badge tone={item.status === 'completed' ? 'good' : item.status === 'failed' ? 'bad' : 'info'}>
                      {item.status}
                    </Badge>
                    <span className="text-slate-500">{item.stage}</span>
                    <span className="ml-auto text-slate-600">{item.created_at?.slice(0, 16).replace('T', ' ')}</span>
                  </button>
                ))}
              </div>
            </Card>
          )}
        </div>

        <Card>
          <SectionTitle title="Production settings" hint="Applied to this run" />
          <div className="grid grid-cols-2 gap-3">
            <Field label="Resolution">
              <Select
                value={options.resolution}
                onChange={(event) => setOptions({ ...options, resolution: event.target.value })}
                options={[
                  { value: '480p', label: '480p' },
                  { value: '720p', label: '720p' },
                  { value: '1080p', label: '1080p' },
                ]}
              />
            </Field>
            <Field label="Frame rate">
              <Select
                value={String(options.fps)}
                onChange={(event) => setOptions({ ...options, fps: Number(event.target.value) })}
                options={[
                  { value: '24', label: '24 fps (cinema)' },
                  { value: '25', label: '25 fps' },
                  { value: '30', label: '30 fps' },
                ]}
              />
            </Field>
          </div>
          <div className="mt-3 space-y-2">
            <Toggle label="Burn subtitles" checked={options.burn_subtitles}
              onChange={(value) => setOptions({ ...options, burn_subtitles: value })} />
            <Toggle label="Background music" checked={options.add_music}
              onChange={(value) => setOptions({ ...options, add_music: value })} />
            <Toggle label="Intro and outro cards" checked={options.add_intro_outro}
              onChange={(value) => setOptions({ ...options, add_intro_outro: value })} />
            <Toggle label="Refresh research" hint="Re-query Wikipedia for sources"
              checked={options.refresh_research}
              onChange={(value) => setOptions({ ...options, refresh_research: value })} />
            <Toggle label="Use local LLM if configured" hint={`provider: ${settings.llm_provider ?? 'none'}`}
              checked={options.use_llm}
              onChange={(value) => setOptions({ ...options, use_llm: value })} />
          </div>
          <Button variant="primary" className="mt-4 w-full" onClick={start} loading={busy === 'start'}
            disabled={active} icon={<Bot size={15} />}>
            {active ? 'Running…' : 'Produce documentary'}
          </Button>
          <p className="mt-2 text-[10px] leading-relaxed text-slate-500">
            Existing narration and successful scene renders are reused, so a retry does not start from zero.
          </p>
        </Card>
      </div>
    </div>
  )
}

export default function Automation() {
  return <ProjectGate>{(projectId) => <AutomationBody projectId={projectId} />}</ProjectGate>
}
