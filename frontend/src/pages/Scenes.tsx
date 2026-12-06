import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowDown,
  ArrowUp,
  AudioLines,
  Image as ImageIcon,
  Layers,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react'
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
  Input,
  PageHeader,
  Select,
  Spinner,
  Textarea,
} from '../components/ui'
import { fmtClock } from '../lib/format'

const TRANSITIONS = ['fade', 'fadeblack', 'dissolve', 'smoothleft', 'wipeleft', 'slideup']
const MOODS = ['dramatic', 'historical', 'mystery', 'educational', 'emotional', 'ambient']

function ScenesBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive, options } = useApp()
  const [scenes, setScenes] = useState<any[]>([])
  const [stats, setStats] = useState<any>({})
  const [drafts, setDrafts] = useState<Record<number, any>>({})
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [newScene, setNewScene] = useState({ title: '', narration: '' })
  const navigate = useNavigate()

  const apply = (data: any) => {
    setScenes(data.scenes ?? [])
    setStats(data.stats ?? {})
    setDrafts({})
  }

  const load = async () => {
    try {
      apply(await endpoints.scenes(projectId))
    } catch (loadError) {
      setError(errorText(loadError))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setLoading(true)
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  const draftOf = (scene: any) => drafts[scene.id] ?? scene
  const patchDraft = (scene: any, patch: any) =>
    setDrafts((current) => ({ ...current, [scene.id]: { ...(current[scene.id] ?? scene), ...patch } }))

  async function saveScene(scene: any) {
    const draft = draftOf(scene)
    setBusy(`save-${scene.id}`)
    try {
      const result = await endpoints.updateScene(scene.id, {
        title: draft.title,
        narration: draft.narration,
        duration_sec: Number(draft.duration_sec),
        transition: draft.transition,
        music_mood: draft.music_mood,
        visual_prompt: draft.visual_prompt,
      })
      apply({ scenes: result.scenes })
      toast(`Scene ${scene.scene_no} saved`, 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function removeScene(scene: any) {
    if (!window.confirm(`Delete scene ${scene.scene_no}? Its audio and image assignments are removed.`)) return
    setBusy(`del-${scene.id}`)
    try {
      const result = await endpoints.deleteScene(scene.id)
      apply({ scenes: result.scenes })
      toast('Scene deleted', 'success')
    } catch (deleteError) {
      setError(errorText(deleteError))
    } finally {
      setBusy(null)
    }
  }

  async function generateAll() {
    setBusy('generate')
    setError('')
    try {
      const result = await endpoints.generateScenes(projectId)
      apply(result)
      await refreshActive()
      toast(`${result.count} scenes planned from the script`, 'success')
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function move(scene: any, direction: -1 | 1) {
    const index = scenes.findIndex((item) => item.id === scene.id)
    const target = index + direction
    if (target < 0 || target >= scenes.length) return
    const reordered = [...scenes]
    ;[reordered[index], reordered[target]] = [reordered[target], reordered[index]]
    setBusy('reorder')
    try {
      const result = await endpoints.reorderScenes(projectId, reordered.map((item) => item.id))
      apply(result)
      toast('Scene order updated', 'success')
    } catch (reorderError) {
      setError(errorText(reorderError))
    } finally {
      setBusy(null)
    }
  }

  async function addScene() {
    if (!newScene.title.trim() || !newScene.narration.trim()) {
      toast('Title and narration are required', 'error')
      return
    }
    setBusy('add')
    try {
      const result = await endpoints.addScene(projectId, {
        ...newScene,
        music_mood: 'dramatic',
        transition: 'fade',
      })
      apply(result)
      setNewScene({ title: '', narration: '' })
      toast('Scene added', 'success')
    } catch (addError) {
      setError(errorText(addError))
    } finally {
      setBusy(null)
    }
  }

  async function rewrite(scene: any, instruction: string) {
    setBusy(`rw-${scene.id}-${instruction}`)
    try {
      const result = await endpoints.rewriteScene(scene.id, instruction)
      apply({ scenes: result.scenes })
      toast(`Scene ${scene.scene_no} ${instruction}d`, 'success')
    } catch (rewriteError) {
      setError(errorText(rewriteError))
    } finally {
      setBusy(null)
    }
  }

  async function voiceScene(scene: any) {
    setBusy(`vo-${scene.id}`)
    try {
      const result = await endpoints.generateVoice(projectId, [scene.id], true)
      await load()
      toast(
        result.errors?.length ? `Narration failed: ${result.errors[0]}` : `Scene ${scene.scene_no} narrated`,
        result.errors?.length ? 'error' : 'success',
      )
    } catch (voiceError) {
      setError(errorText(voiceError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading timeline…" />

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 05"
        title="Scene planner"
        subtitle="An editable timeline. Durations come from the real narration audio once generated, so the final cut matches the voice."
        actions={
          <>
            <Button onClick={generateAll} loading={busy === 'generate'} icon={<Layers size={15} />}>
              Generate from script
            </Button>
            <Button variant="primary" onClick={() => navigate('/voice')} icon={<AudioLines size={15} />}>
              Narrate scenes
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-3 sm:grid-cols-4">
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Scenes</div>
          <div className="mt-1 text-xl font-semibold text-white">{stats.scene_count ?? scenes.length}</div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Timeline</div>
          <div className="mt-1 text-xl font-semibold text-white">{fmtClock(stats.total_duration)}</div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Narrated</div>
          <div className="mt-1 text-xl font-semibold text-white">
            {stats.voiced_scenes ?? 0}/{scenes.length}
          </div>
        </Card>
        <Card className="!p-4">
          <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">With visuals</div>
          <div className="mt-1 text-xl font-semibold text-white">
            {stats.scenes_with_images ?? 0}/{scenes.length}
          </div>
        </Card>
      </div>

      {!scenes.length && (
        <EmptyState
          icon={<Layers size={26} />}
          title="No scenes yet"
          description="Generate the scene plan from your script, or add a scene manually below."
          action={
            <Button variant="primary" onClick={generateAll} loading={busy === 'generate'}>
              Generate scenes
            </Button>
          }
        />
      )}

      <div className="space-y-3">
        {scenes.map((scene) => {
          const draft = draftOf(scene)
          const changed =
            Boolean(drafts[scene.id]) &&
            ['title', 'narration', 'duration_sec', 'transition', 'music_mood', 'visual_prompt'].some(
              (key) => String(draft[key] ?? '') !== String(scene[key] ?? ''),
            )
          return (
            <Card key={scene.id} className="!p-4">
              <div className="grid gap-4 lg:grid-cols-[168px_1fr_220px]">
                <div>
                  <div className="relative aspect-video overflow-hidden rounded-xl border border-white/10 bg-ink-900">
                    {scene.image_path_url ? (
                      <img src={scene.image_path_url} alt="" className="h-full w-full object-cover" />
                    ) : (
                      <div className="flex h-full flex-col items-center justify-center gap-1 text-slate-600">
                        <ImageIcon size={18} />
                        <span className="text-[10px]">no visual</span>
                      </div>
                    )}
                    <span className="absolute left-1.5 top-1.5 rounded-md bg-black/70 px-1.5 py-0.5 text-[10px] font-semibold text-gold-300">
                      #{scene.scene_no}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center gap-1.5">
                    <button
                      onClick={() => move(scene, -1)}
                      className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
                      title="Move up"
                    >
                      <ArrowUp size={12} />
                    </button>
                    <button
                      onClick={() => move(scene, 1)}
                      className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
                      title="Move down"
                    >
                      <ArrowDown size={12} />
                    </button>
                    <button
                      onClick={() => removeScene(scene)}
                      className="rounded-lg border border-red-500/20 p-1.5 text-red-400 hover:bg-red-500/10"
                      title="Delete scene"
                    >
                      <Trash2 size={12} />
                    </button>
                    <Badge>{fmtClock(draft.duration_sec)}</Badge>
                  </div>
                  {scene.voice_path_url && (
                    <audio controls src={scene.voice_path_url} className="mt-2 w-full" preload="none" />
                  )}
                </div>

                <div className="space-y-2.5">
                  <Input
                    value={draft.title ?? ''}
                    onChange={(event) => patchDraft(scene, { title: event.target.value })}
                    placeholder="Scene title"
                  />
                  <Textarea
                    rows={5}
                    value={draft.narration ?? ''}
                    onChange={(event) => patchDraft(scene, { narration: event.target.value })}
                    className="text-[12.5px]"
                  />
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      onClick={() => saveScene(scene)}
                      loading={busy === `save-${scene.id}`}
                      disabled={!changed}
                      icon={<Save size={13} />}
                      className="!px-3 !py-1.5 !text-[11px]"
                    >
                      Save
                    </Button>
                    <Button
                      onClick={() => rewrite(scene, 'rewrite')}
                      loading={busy === `rw-${scene.id}-rewrite`}
                      className="!px-3 !py-1.5 !text-[11px]"
                      icon={<Sparkles size={13} />}
                    >
                      Rewrite
                    </Button>
                    <Button
                      onClick={() => rewrite(scene, 'expand')}
                      loading={busy === `rw-${scene.id}-expand`}
                      className="!px-3 !py-1.5 !text-[11px]"
                    >
                      Expand
                    </Button>
                    <Button
                      onClick={() => rewrite(scene, 'shorten')}
                      loading={busy === `rw-${scene.id}-shorten`}
                      className="!px-3 !py-1.5 !text-[11px]"
                    >
                      Shorten
                    </Button>
                    <Button
                      onClick={() => voiceScene(scene)}
                      loading={busy === `vo-${scene.id}`}
                      className="!px-3 !py-1.5 !text-[11px]"
                      icon={<AudioLines size={13} />}
                    >
                      Narrate
                    </Button>
                  </div>
                </div>

                <div className="space-y-2.5">
                  <Field label="Duration (s)">
                    <Input
                      type="number"
                      step="0.1"
                      min={1}
                      value={draft.duration_sec ?? 0}
                      onChange={(event) => patchDraft(scene, { duration_sec: event.target.value })}
                    />
                  </Field>
                  <Field label="Transition">
                    <Select
                      value={draft.transition ?? 'fade'}
                      onChange={(event) => patchDraft(scene, { transition: event.target.value })}
                      options={TRANSITIONS.map((t) => ({ value: t, label: t }))}
                    />
                  </Field>
                  <Field label="Music mood">
                    <Select
                      value={draft.music_mood ?? 'dramatic'}
                      onChange={(event) => patchDraft(scene, { music_mood: event.target.value })}
                      options={MOODS.map((m) => ({ value: m, label: m }))}
                    />
                  </Field>
                  {scene.source_refs?.length > 0 && (
                    <div className="text-[10px] leading-relaxed text-slate-500">
                      Source: {scene.source_refs[0]?.title}
                    </div>
                  )}
                </div>
              </div>
            </Card>
          )
        })}
      </div>

      <Card>
        <div className="mb-3 text-sm font-semibold uppercase tracking-[0.16em] text-slate-300">
          Add a scene
        </div>
        <div className="grid gap-3 md:grid-cols-[1fr_2fr_auto]">
          <Input
            placeholder="Scene title"
            value={newScene.title}
            onChange={(event) => setNewScene((current) => ({ ...current, title: event.target.value }))}
          />
          <Textarea
            rows={2}
            placeholder="Narration for this scene…"
            value={newScene.narration}
            onChange={(event) =>
              setNewScene((current) => ({ ...current, narration: event.target.value }))
            }
          />
          <Button variant="primary" onClick={addScene} loading={busy === 'add'} icon={<Plus size={15} />}>
            Add
          </Button>
        </div>
      </Card>
    </div>
  )
}

export default function Scenes() {
  return <ProjectGate>{(projectId) => <ScenesBody projectId={projectId} />}</ProjectGate>
}
