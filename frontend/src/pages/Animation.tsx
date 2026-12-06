import { useCallback, useEffect, useRef, useState } from 'react'
import { Box, Clapperboard, Loader2, Move3d, RefreshCw, Sparkles, Trash2, TriangleAlert } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import { ProjectGate } from '../components/Layout'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Field,
  PageHeader,
  Progress,
  SectionTitle,
  Select,
  Spinner,
} from '../components/ui'

const MOTIONS = [
  ['in', 'Zoom in'], ['out', 'Zoom out'], ['pan_right', 'Pan right'], ['pan_left', 'Pan left'],
  ['up', 'Tilt up'], ['down', 'Tilt down'], ['push', 'Push in'], ['pull', 'Pull out'], ['drift', 'Drift'],
]
const EFFECTS = ['grain', 'vignette', 'warm', 'cool', 'letterbox', 'leak', 'fog', 'dust']
const TRANSITIONS = ['fade', 'fadeblack', 'dissolve', 'smoothleft', 'wipeleft', 'slideup', 'circleopen']
const CHARACTERS = [
  ['academic', 'Scholar / lecturer'],
  ['space', 'Astronaut / explorer'],
  ['historical', 'Historical figure'],
  ['scientific', 'Researcher'],
  ['generic', 'Presenter'],
]
const ENVIRONMENTS = [
  ['academic', 'University / lecture hall'],
  ['space', 'Space / planetary'],
  ['historical', 'Battlefield / ruins'],
  ['scientific', 'Laboratory'],
  ['generic', 'Neutral studio'],
]
const CAMERAS = [
  ['orbit', 'Orbit'],
  ['push_in', 'Push in'],
  ['pull_out', 'Pull out'],
  ['pan_left', 'Pan left'],
  ['pan_right', 'Pan right'],
  ['static', 'Locked off'],
]

function AnimationBody({ projectId }: { projectId: number }) {
  const { toast, errorText } = useApp()
  const navigate = useNavigate()
  const [scenes, setScenes] = useState<any[]>([])
  const [clips, setClips] = useState<Record<number, any>>({})
  const [engine, setEngine] = useState<any>(null)
  const [shots, setShots] = useState<Record<number, any[]>>({})
  const [job, setJob] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<number | 'all' | null>(null)
  const [error, setError] = useState('')
  const [options, setOptions] = useState({
    character: '',
    environment: '',
    camera: 'orbit',
    samples: 24,
    resolution_percentage: 100,
  })
  const pollRef = useRef<number | null>(null)

  const load = useCallback(async () => {
    try {
      const [sceneData, shotData, animation] = await Promise.all([
        endpoints.scenes(projectId),
        endpoints.shots(projectId),
        endpoints.animationProject(projectId),
      ])
      setScenes(sceneData.scenes ?? [])
      setEngine(animation.status)
      const grouped: Record<number, any[]> = {}
      for (const shot of shotData.shots ?? []) {
        grouped[shot.scene_id] = [...(grouped[shot.scene_id] ?? []), shot]
      }
      setShots(grouped)
      const map: Record<number, any> = {}
      for (const clip of animation.clips ?? []) map[clip.scene_id] = clip
      setClips(map)
      const active = (animation.jobs ?? []).find((item: any) => item.is_active)
      if (active) setJob(active)
    } catch (loadError) {
      setError(errorText(loadError))
    } finally {
      setLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  useEffect(() => {
    setLoading(true)
    load()
  }, [load])

  // Poll only while a Blender job is actually running.
  useEffect(() => {
    if (!job?.is_active) return
    pollRef.current = window.setInterval(async () => {
      try {
        const fresh = await endpoints.animationJob(job.id)
        setJob(fresh)
        if (!fresh.is_active) {
          window.clearInterval(pollRef.current!)
          pollRef.current = null
          await load()
          if (fresh.status === 'completed') toast(fresh.message || 'Blender render finished', 'success')
          else if (fresh.status === 'failed') toast(fresh.error || 'Blender render failed', 'error')
        }
      } catch {
        /* transient polling error; the next tick retries */
      }
    }, 2000)
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current)
      pollRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id, job?.is_active])

  async function saveLook(scene: any, body: any) {
    setBusy(scene.id)
    setError('')
    try {
      await endpoints.setSceneLook(scene.id, body)
      setScenes((current) => current.map((item) => (item.id === scene.id ? { ...item, ...body } : item)))
      toast(`Scene ${scene.scene_no} look updated — re-render to apply`, 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function renderScene(scene: any) {
    setBusy(scene.id)
    setError('')
    try {
      const started = await endpoints.renderSceneAnimation(scene.id, options)
      setJob({ id: started.job_id, is_active: true, progress: 0, message: 'Queued' })
      toast(`Scene ${scene.scene_no} queued for Blender`, 'info')
    } catch (renderError) {
      setError(errorText(renderError))
    } finally {
      setBusy(null)
    }
  }

  async function renderAll() {
    setBusy('all')
    setError('')
    try {
      const started = await endpoints.renderProjectAnimation(projectId, options)
      setJob({ id: started.job_id, is_active: true, progress: 0, message: 'Queued' })
      toast(`${started.scene_count} scenes queued for Blender`, 'info')
    } catch (renderError) {
      setError(errorText(renderError))
    } finally {
      setBusy(null)
    }
  }

  async function clearScene(scene: any) {
    setBusy(scene.id)
    try {
      await endpoints.clearSceneAnimation(scene.id)
      await load()
      toast(`Scene ${scene.scene_no} back to the FFmpeg look`, 'success')
    } catch (clearError) {
      setError(errorText(clearError))
    } finally {
      setBusy(null)
    }
  }

  function effectsOf(scene: any): string[] {
    try {
      const parsed = JSON.parse(scene.effects || '[]')
      return Array.isArray(parsed) ? parsed : []
    } catch {
      return []
    }
  }

  if (loading) return <Spinner label="Checking Blender and loading scenes…" />

  const installed = Boolean(engine?.installed)
  const rendered = Object.values(clips).filter((clip) => clip.engine === 'blender').length

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Produce"
        title="Blender Animation"
        subtitle="Real 3D scenes rendered by Blender: a procedural set, a character with keyframed gesture, an animated camera and a three-point light rig. Scenes without a 3D clip render with FFmpeg motion graphics."
        actions={
          <>
            <Button icon={<RefreshCw size={14} />} onClick={load}>
              Refresh
            </Button>
            <Button
              variant="primary"
              icon={<Move3d size={15} />}
              loading={busy === 'all'}
              disabled={!installed || !scenes.length || Boolean(job?.is_active)}
              onClick={renderAll}
            >
              Render all scenes
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {/* Engine status: never claims Blender works without proof */}
      {!installed ? (
        <div className="flex flex-col gap-3 rounded-lg border border-amber-500/25 bg-amber-500/[0.05] p-4 sm:flex-row sm:items-start">
          <TriangleAlert size={18} className="mt-0.5 shrink-0 text-amber-400" />
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-medium text-amber-100">Blender is not available on this machine</div>
            <p className="mt-1 text-[12px] leading-relaxed text-slate-400">
              {engine?.error || 'Blender was not found.'} Scenes will keep rendering with FFmpeg motion
              graphics, so the documentary still completes — no 3D shots.
            </p>
            <p className="mt-2 font-mono text-[11px] text-slate-500">
              winget install --id BlenderFoundation.Blender &nbsp;·&nbsp; or set BLENDER_PATH in .env
            </p>
          </div>
        </div>
      ) : (
        <Card className="!p-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]">
            <span className="flex items-center gap-1.5 text-emerald-300">
              <Box size={14} /> Blender detected
            </span>
            <span className="truncate text-slate-400">{engine.version}</span>
            <span className="truncate font-mono text-[11px] text-slate-600">{engine.path}</span>
            <span className="ml-auto text-slate-400">
              {rendered} of {scenes.length} scenes have a 3D clip
            </span>
          </div>
        </Card>
      )}

      {/* Running job: real percentage from the Blender process lifecycle */}
      {job && (
        <Card className="!p-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2 text-[12px] text-slate-300">
              {job.is_active && <Loader2 size={13} className="animate-spin text-gold-400" />}
              <span className="truncate">{job.message || job.status}</span>
            </div>
            <span className="mono-num text-[12px] text-slate-400">{job.progress ?? 0}%</span>
          </div>
          <Progress value={job.progress ?? 0} className="mt-2" />
          {job.error && <p className="mt-2 text-[11px] text-red-300">{job.error}</p>}
        </Card>
      )}

      {/* Scene parameters */}
      <Card>
        <SectionTitle
          title="3D scene setup"
          hint="These settings apply to the next Blender render. Auto uses the topic and scene title."
        />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Character">
            <Select
              value={options.character}
              onChange={(event) => setOptions({ ...options, character: event.target.value })}
              options={[{ value: '', label: 'Auto from topic' }, ...CHARACTERS.map(([value, label]) => ({ value, label }))]}
            />
          </Field>
          <Field label="Environment">
            <Select
              value={options.environment}
              onChange={(event) => setOptions({ ...options, environment: event.target.value })}
              options={[{ value: '', label: 'Auto from topic' }, ...ENVIRONMENTS.map(([value, label]) => ({ value, label }))]}
            />
          </Field>
          <Field label="Camera move">
            <Select
              value={options.camera}
              onChange={(event) => setOptions({ ...options, camera: event.target.value })}
              options={CAMERAS.map(([value, label]) => ({ value, label }))}
            />
          </Field>
          <Field label="Samples">
            <Select
              value={String(options.samples)}
              onChange={(event) => setOptions({ ...options, samples: Number(event.target.value) })}
              options={[16, 24, 32, 48].map((value) => ({ value, label: `${value} samples` }))}
            />
          </Field>
          <Field label="Resolution">
            <Select
              value={String(options.resolution_percentage)}
              onChange={(event) =>
                setOptions({ ...options, resolution_percentage: Number(event.target.value) })
              }
              options={[
                { value: '50', label: '50% (fastest)' },
                { value: '75', label: '75%' },
                { value: '100', label: '100% (final)' },
              ]}
            />
          </Field>
        </div>
        <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
          A 3D render takes minutes per scene on CPU. Progress below is driven by Blender actually
          running: preparing the set, rendering frames, then probing the finished MP4.
        </p>
      </Card>

      {!scenes.length && (
        <EmptyState
          icon={<Clapperboard size={18} />}
          title="No scenes to animate yet"
          description="Plan the scene timeline first, then come back to render 3D scenes."
          action={
            <Button variant="primary" onClick={() => navigate('/scenes')}>
              Open Scene Planner
            </Button>
          }
        />
      )}

      <div className="grid gap-3 lg:grid-cols-2">
        {scenes.map((scene) => {
          const sceneShots = shots[scene.id] ?? []
          const activeEffects = effectsOf(scene)
          const clip = clips[scene.id]
          const is3d = clip?.engine === 'blender'
          return (
            <Card key={scene.id} className="!p-4">
              <div className="flex items-center gap-2">
                <Badge tone="neutral">#{scene.scene_no}</Badge>
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-slate-200">
                  {scene.title}
                </span>
                <Badge tone={is3d ? 'good' : 'neutral'}>{is3d ? '3D clip' : 'Ken Burns'}</Badge>
                <span className="mono-num text-[11px] text-slate-500">
                  {Math.round(Number(clip?.duration ?? scene.duration_sec ?? 0))}s
                </span>
              </div>

              {is3d && clip?.clip_url ? (
                <video
                  src={clip.clip_url}
                  className="mt-2.5 aspect-video w-full rounded-md border border-white/10 bg-black"
                  controls
                  preload="metadata"
                />
              ) : (
                <div className="mt-2.5 flex gap-1.5 overflow-x-auto">
                  {sceneShots.slice(0, 4).map((shot) => (
                    <div key={shot.id} className="relative h-16 w-28 shrink-0 overflow-hidden rounded border border-white/10">
                      {shot.url ? <img src={shot.url} alt="" className="h-full w-full object-cover" /> : null}
                      <span className="absolute bottom-0 left-0 bg-black/70 px-1 text-[9px] text-gold-300">
                        {shot.motion}
                      </span>
                    </div>
                  ))}
                  {!sceneShots.length && (
                    <div className="flex h-16 w-28 items-center justify-center rounded border border-dashed border-white/10 text-[10px] text-slate-600">
                      no visuals
                    </div>
                  )}
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button
                  icon={<Move3d size={14} />}
                  loading={busy === scene.id}
                  disabled={!installed || Boolean(job?.is_active)}
                  onClick={() => renderScene(scene)}
                >
                  {is3d ? 'Re-render 3D' : 'Render 3D'}
                </Button>
                {is3d && (
                  <Button variant="danger" icon={<Trash2 size={13} />} onClick={() => clearScene(scene)}>
                    Remove 3D
                  </Button>
                )}
                {busy === scene.id && (
                  <span className="flex items-center gap-1 text-[11px] text-gold-300">
                    <Sparkles size={11} /> saving…
                  </span>
                )}
              </div>

              <div className="mt-3 border-t border-white/[0.06] pt-3">
                <div className="mb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-600">
                  FFmpeg look (used when no 3D clip)
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Field label="Camera motion">
                    <Select
                      value={scene.ken_burns ?? 'in'}
                      onChange={(event) => saveLook(scene, { motion: event.target.value })}
                      options={MOTIONS.map(([value, label]) => ({ value, label }))}
                    />
                  </Field>
                  <Field label="Transition in">
                    <Select
                      value={scene.transition ?? 'fade'}
                      onChange={(event) => saveLook(scene, { transition: event.target.value })}
                      options={TRANSITIONS.map((value) => ({ value, label: value }))}
                    />
                  </Field>
                </div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {EFFECTS.map((effect) => {
                    const on = activeEffects.includes(effect)
                    return (
                      <button
                        key={effect}
                        onClick={() => {
                          const next = on
                            ? activeEffects.filter((item) => item !== effect)
                            : [...activeEffects, effect]
                          saveLook(scene, { effects: next })
                        }}
                        disabled={busy === scene.id}
                        className={`rounded border px-2 py-0.5 text-[10px] transition ${
                          on
                            ? 'border-gold-400/40 bg-gold-400/10 text-gold-200'
                            : 'border-white/10 text-slate-500 hover:text-slate-300'
                        }`}
                      >
                        {effect}
                      </button>
                    )
                  })}
                </div>
              </div>
            </Card>
          )
        })}
      </div>
    </div>
  )
}

export default function Animation() {
  return <ProjectGate>{(projectId) => <AnimationBody projectId={projectId} />}</ProjectGate>
}
