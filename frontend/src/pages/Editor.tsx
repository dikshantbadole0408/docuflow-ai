import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clapperboard,
  Download,
  Film,
  Music4,
  Play,
  RefreshCw,
  Terminal,
} from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import { ProjectGate } from '../components/Layout'
import {
  Badge,
  Button,
  Card,
  ErrorNote,
  Field,
  Input,
  PageHeader,
  Progress,
  SectionTitle,
  Select,
  Spinner,
  StatusBadge,
  Toggle,
} from '../components/ui'
import { fmtBytes, fmtClock, fmtDuration } from '../lib/format'

function EditorBody({ projectId }: { projectId: number }) {
  const { toast, errorText, settings, refreshSettings, activeProject, refreshActive } = useApp()
  const [preflight, setPreflight] = useState<any>(null)
  const [job, setJob] = useState<any>(null)
  const [exports, setExports] = useState<any[]>([])
  const [music, setMusic] = useState<any[]>([])
  const [log, setLog] = useState('')
  const [timeline, setTimeline] = useState<any>(null)
  const [validation, setValidation] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [options, setOptions] = useState({
    resolution: activeProject?.resolution || '720p',
    aspect_ratio: activeProject?.aspect_ratio || '16:9',
    fps: 24,
    burn_subtitles: true,
    add_music: true,
    add_intro_outro: true,
    watermark_text: '',
  })
  const [musicVolume, setMusicVolume] = useState(Number(settings.music_volume ?? 0.1))
  const timer = useRef<number | null>(null)

  const load = async () => {
    try {
      const [pre, exportList, library, status, plan] = await Promise.all([
        endpoints.preflight(projectId),
        endpoints.exports(projectId),
        endpoints.musicLibrary(),
        endpoints.projectRenderStatus(projectId),
        endpoints.timeline(projectId),
      ])
      setPreflight(pre)
      setExports(exportList)
      setMusic(library.items ?? [])
      if (status.job) setJob(status.job)
      setTimeline(plan)
      if (status.job?.validation) {
        try {
          setValidation(JSON.parse(status.job.validation))
        } catch {
          setValidation(null)
        }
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

  const poll = (jobId: number) => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = window.setInterval(async () => {
      try {
        const status = await endpoints.renderStatus(jobId)
        setJob(status)
        if (status.status === 'completed' || status.status === 'failed') {
          if (timer.current) window.clearInterval(timer.current)
          timer.current = null
          const data = await endpoints.exports(projectId)
          setExports(data)
          await refreshActive()
          if (status.status === 'completed') {
            toast(`Render finished · ${fmtDuration(status.total_duration)}`, 'success')
            try {
              setValidation(await endpoints.validateRender(jobId))
            } catch {
              setValidation(null)
            }
          } else {
            toast(`Render failed: ${status.error || 'unknown error'}`, 'error')
          }
        }
      } catch {
        /* transient */
      }
    }, 2000)
  }

  async function startRender() {
    setBusy('render')
    setError('')
    try {
      const result = await endpoints.startRender(projectId, options)
      if (!result.job_id) {
        toast('Render could not start', 'error')
        return
      }
      toast(result.already_running ? 'A render is already running' : 'Render started', 'info')
      setJob({ id: result.job_id, status: 'running', progress: 0, stage: 'prepare', message: 'Starting…' })
      poll(result.job_id)
    } catch (renderError) {
      setError(errorText(renderError))
    } finally {
      setBusy(null)
    }
  }

  async function showLog(jobId: number) {
    try {
      const data = await endpoints.renderLog(jobId)
      setLog(data.log || 'No log output yet.')
    } catch (logError) {
      setError(errorText(logError))
    }
  }

  async function saveMusicVolume() {
    setBusy('volume')
    try {
      await endpoints.saveSettings({ music_volume: musicVolume })
      await refreshSettings()
      toast('Music level saved', 'success')
    } catch (volumeError) {
      setError(errorText(volumeError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Checking render readiness…" />

  const rendering = job?.status === 'running' || job?.status === 'queued'
  const latest = exports[0]

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 08"
        title="Video editor & render engine"
        subtitle="Real FFmpeg work on your CPU: Ken Burns motion, crossfades, narration sync, ducked music, burned subtitles and a finished H.264/AAC MP4."
        actions={
          <>
            <Button onClick={load} icon={<RefreshCw size={15} />}>
              Refresh
            </Button>
            <Button
              variant="primary"
              onClick={startRender}
              loading={busy === 'render'}
              disabled={rendering || !preflight?.can_render}
              icon={<Clapperboard size={15} />}
            >
              {rendering ? 'Rendering…' : 'Render documentary'}
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {/* Preflight */}
      <div className="grid gap-3 md:grid-cols-4">
        <Card className="!p-4">
          <div className="flex items-center gap-2 text-[11px] uppercase tracking-[0.14em] text-slate-500">
            FFmpeg
          </div>
          <div className="mt-1 flex items-center gap-2 text-sm">
            {preflight?.ffmpeg ? (
              <>
                <CheckCircle2 size={14} className="text-emerald-400" />
                <span className="text-slate-200">Ready</span>
              </>
            ) : (
              <>
                <AlertTriangle size={14} className="text-red-400" />
                <span className="text-red-300">Missing</span>
              </>
            )}
          </div>
          <div className="mt-1 truncate text-[10px] text-slate-600">{preflight?.ffmpeg_version}</div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Scenes</div>
          <div className="mt-1 text-sm text-slate-200">{preflight?.scene_count ?? 0} planned</div>
          <div className="mt-1 text-[10px] text-slate-600">
            {preflight?.missing_voice?.length ?? 0} missing narration
          </div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Visuals</div>
          <div className="mt-1 text-sm text-slate-200">
            {(preflight?.scene_count ?? 0) - (preflight?.missing_image?.length ?? 0)}/
            {preflight?.scene_count ?? 0} assigned
          </div>
          <div className="mt-1 text-[10px] text-slate-600">auto-generated when missing</div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Output</div>
          <div className="mt-1 text-sm text-slate-200">
            {options.resolution} · {options.aspect_ratio}
          </div>
          <div className="mt-1 text-[10px] text-slate-600">H.264 + AAC, YouTube ready</div>
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          {/* Render status */}
          <Card>
            <div className="mb-3 flex items-center justify-between">
              <SectionTitle title="Render status" hint={job ? `Job #${job.id}` : 'No job yet'} />
              {job && <StatusBadge status={job.status} />}
            </div>
            {!job && (
              <p className="text-sm text-slate-500">
                Configure the output below and press “Render documentary”. The job runs in the
                background — you can keep working in other modules.
              </p>
            )}
            {job && (
              <>
                <div className="mb-2 flex items-center justify-between text-[11px] text-slate-400">
                  <span className="capitalize">{job.stage}</span>
                  <span>{job.progress}%</span>
                </div>
                <Progress value={job.progress} />
                <p className="mt-2 text-[12px] text-slate-400">{job.message}</p>
                {job.error && <div className="mt-3"><ErrorNote>{job.error}</ErrorNote></div>}
                {validation && (
                  <div className="mt-3 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-2 text-[11px]">
                    <div className="flex items-center gap-2">
                      <Badge tone={validation.ok ? 'good' : 'bad'}>
                        {validation.ok ? 'validated' : 'invalid'}
                      </Badge>
                      <span className="text-slate-400">
                        {validation.duration?.toFixed?.(2)}s · {validation.width}×{validation.height} ·{' '}
                        {validation.video_codec}/{validation.audio_codec}
                      </span>
                    </div>
                    {!!validation.failures?.length && (
                      <p className="mt-1 text-red-400">{validation.failures.join(' · ')}</p>
                    )}
                    {!!validation.warnings?.length && (
                      <p className="mt-1 text-amber-400/80">{validation.warnings.join(' · ')}</p>
                    )}
                  </div>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button onClick={() => showLog(job.id)} icon={<Terminal size={14} />} className="!py-1.5 !text-[11px]">
                    View log
                  </Button>
                  <Button
                    onClick={async () => {
                      setBusy('validate')
                      try {
                        setValidation(await endpoints.validateRender(job.id))
                        toast('Validation refreshed', 'success')
                      } catch (validateError) {
                        setError(errorText(validateError))
                      } finally {
                        setBusy(null)
                      }
                    }}
                    loading={busy === 'validate'}
                    className="!py-1.5 !text-[11px]"
                  >
                    Validate
                  </Button>
                  <Button
                    onClick={async () => {
                      try {
                        const result = await endpoints.openRenderFolder(job.id)
                        toast(result.path || 'Output folder path sent to the server log', 'info')
                      } catch (openError) {
                        setError(errorText(openError))
                      }
                    }}
                    className="!py-1.5 !text-[11px]"
                  >
                    Open folder
                  </Button>
                  {job.status !== 'running' && (
                    <Button
                      variant="primary"
                      onClick={async () => {
                        setBusy('retry')
                        try {
                          const result = await endpoints.retryRender(job.id)
                          toast(`Retrying ${result.retried ?? 'failed'} scenes`, 'info')
                          setJob({ ...job, status: 'running', progress: 0, stage: 'render' })
                          poll(job.id)
                        } catch (retryError) {
                          setError(errorText(retryError))
                        } finally {
                          setBusy(null)
                        }
                      }}
                      loading={busy === 'retry'}
                      className="!py-1.5 !text-[11px]"
                    >
                      Retry failed scenes
                    </Button>
                  )}
                  {job.output_url && (
                    <a href={job.output_url} className="btn-ghost !py-1.5 !text-[11px]" download>
                      <Download size={13} /> Download MP4
                    </a>
                  )}
                </div>
                {log && (
                  <pre className="mt-3 max-h-52 overflow-auto rounded-xl border border-white/[0.06] bg-black/40 p-3 text-[10.5px] leading-relaxed text-slate-400">
                    {log}
                  </pre>
                )}
              </>
            )}
          </Card>

          {/* Timeline */}
          <Card>
            <SectionTitle
              title="Timeline"
              hint={timeline ? `${fmtDuration(timeline.total)} · ${timeline.segments?.length ?? 0} segments` : 'Plan not loaded'}
            />
            <div className="flex h-9 w-full overflow-hidden rounded-lg border border-white/[0.07]">
              {(timeline?.segments ?? []).map((segment: any, index: number) => {
                const seconds = Math.max(0.4, segment.duration ?? 0)
                const colour =
                  segment.kind === 'intro'
                    ? 'bg-gold-400/40'
                    : segment.kind === 'outro'
                      ? 'bg-slate-500/40'
                      : 'bg-sky-400/25'
                return (
                  <div
                    key={`${segment.kind}-${index}`}
                    title={`${segment.kind === 'scene' ? `Scene ${segment.scene?.scene_no ?? ''}: ${segment.scene?.title ?? ''}` : segment.kind} · ${seconds.toFixed(1)}s`}
                    className={`relative h-full border-r border-black/30 ${colour} last:border-r-0`}
                    style={{ width: `${(seconds / Math.max(1, timeline?.total ?? 1)) * 100}%` }}
                  >
                    {seconds > 6 && (
                      <span className="absolute inset-0 flex items-center justify-center truncate px-1 text-[9px] text-slate-200/90">
                        {segment.kind === 'scene' ? `#${segment.scene?.scene_no}` : segment.kind}
                      </span>
                    )}
                  </div>
                )
              })}
            </div>
            <div className="mt-2 flex flex-wrap gap-3 text-[10px] text-slate-500">
              <span className="flex items-center gap-1"><i className="h-2 w-3 rounded-sm bg-gold-400/40" /> intro</span>
              <span className="flex items-center gap-1"><i className="h-2 w-3 rounded-sm bg-sky-400/25" /> scenes</span>
              <span className="flex items-center gap-1"><i className="h-2 w-3 rounded-sm bg-slate-500/40" /> outro</span>
              <span className="ml-auto">{timeline?.fps ?? options.fps} fps</span>
            </div>
          </Card>

          {/* Preview + exports */}
          <Card>
            <SectionTitle
              title="Preview & exports"
              hint={
                latest
                  ? `${fmtDuration(latest.duration_sec)} · ${fmtBytes(latest.size_bytes)}`
                  : 'Nothing rendered yet'
              }
            />
            {latest?.url ? (
              <>
                <video controls src={latest.url} className="w-full rounded-xl border border-white/10" />
                <div className="mt-3 space-y-2">
                  {exports.map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-2 text-[11px]"
                    >
                      <span className="text-slate-300">{fmtDuration(item.duration_sec)}</span>
                      <span className="text-slate-500">
                        {item.width}×{item.height} · {fmtBytes(item.size_bytes)}
                      </span>
                      <span className="text-slate-600">{item.created_at?.slice(0, 16).replace('T', ' ')}</span>
                      <a href={`/api/exports/download/${item.id}`} className="link">
                        download
                      </a>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-white/10 py-12 text-center">
                <Film size={22} className="text-slate-600" />
                <p className="mt-2 text-[12px] text-slate-500">
                  Your rendered documentary will play here.
                </p>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <SectionTitle title="Output settings" hint="Applied to this render only" />
            <div className="grid grid-cols-2 gap-3">
              <Field label="Resolution">
                <Select
                  value={options.resolution}
                  onChange={(event) => setOptions({ ...options, resolution: event.target.value })}
                  options={[
                    { value: '480p', label: '480p — fastest' },
                    { value: '720p', label: '720p — recommended' },
                    { value: '1080p', label: '1080p — slow on 8 GB' },
                  ]}
                />
              </Field>
              <Field label="Frame rate">
                <Select
                  value={String(options.fps)}
                  onChange={(event) => setOptions({ ...options, fps: Number(event.target.value) })}
                  options={[
                    { value: '24', label: '24 fps — cinema' },
                    { value: '25', label: '25 fps — PAL' },
                    { value: '30', label: '30 fps — YouTube' },
                  ]}
                />
              </Field>
              <Field label="Aspect ratio">
                <Select
                  value={options.aspect_ratio}
                  onChange={(event) => setOptions({ ...options, aspect_ratio: event.target.value })}
                  options={[
                    { value: '16:9', label: '16:9 landscape' },
                    { value: '9:16', label: '9:16 shorts' },
                    { value: '1:1', label: '1:1 square' },
                  ]}
                />
              </Field>
            </div>
            <div className="mt-3 space-y-2">
              <Toggle
                label="Burn in subtitles"
                hint="Uses the generated ASS with a Hindi-capable font"
                checked={options.burn_subtitles}
                onChange={(value) => setOptions({ ...options, burn_subtitles: value })}
              />
              <Toggle
                label="Background music"
                hint="Locally synthesised royalty-free bed"
                checked={options.add_music}
                onChange={(value) => setOptions({ ...options, add_music: value })}
              />
              <Toggle
                label="Intro and outro cards"
                hint="Title card at the start, closing card at the end"
                checked={options.add_intro_outro}
                onChange={(value) => setOptions({ ...options, add_intro_outro: value })}
              />
            </div>
            <Field label="Watermark text (optional)" className="mt-3">
              <Input
                value={options.watermark_text}
                onChange={(event) => setOptions({ ...options, watermark_text: event.target.value })}
                placeholder="e.g. DocuFlow AI"
                maxLength={40}
              />
            </Field>
            <Button
              variant="primary"
              className="mt-4 w-full"
              onClick={startRender}
              loading={busy === 'render'}
              disabled={rendering || !preflight?.can_render}
              icon={<Play size={15} />}
            >
              {rendering ? 'Rendering…' : 'Render documentary'}
            </Button>
            <p className="mt-2 text-[10px] leading-relaxed text-slate-500">
              Rendering is CPU-bound. A 5-minute 720p documentary typically takes a few minutes on
              a modest laptop. Progress comes straight from FFmpeg.
            </p>
          </Card>

          <Card>
            <SectionTitle title="Music & sound design" hint="Royalty-free by construction" />
            <div className="space-y-1.5">
              {music.map((bed) => (
                <div key={bed.mood} className="flex items-center gap-2 text-[11px]">
                  <Music4 size={12} className="text-gold-400/70" />
                  <span className="flex-1 capitalize text-slate-300">{bed.label}</span>
                  <span className="text-slate-600">{bed.exists ? 'ready' : 'on demand'}</span>
                </div>
              ))}
            </div>
            <div className="mt-3">
              <label className="label">Music volume ({Math.round(musicVolume * 100)}%)</label>
              <input
                type="range"
                min={0}
                max={0.4}
                step={0.01}
                value={musicVolume}
                onChange={(event) => setMusicVolume(Number(event.target.value))}
                className="w-full accent-gold-400"
              />
              <Button className="mt-2 w-full" onClick={saveMusicVolume} loading={busy === 'volume'}>
                Save music level
              </Button>
              <p className="mt-2 text-[10px] leading-relaxed text-slate-500">
                Narration is normalised to -16 LUFS and the music bed is mixed underneath, so speech
                always stays intelligible.
              </p>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}

export default function Editor() {
  return <ProjectGate>{(projectId) => <EditorBody projectId={projectId} />}</ProjectGate>
}
