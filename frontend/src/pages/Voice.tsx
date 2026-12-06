import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AudioLines,
  Download,
  Info,
  Play,
  RefreshCw,
  Settings2,
  Trash2,
  Volume2,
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
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  Textarea,
} from '../components/ui'
import { fmtClock } from '../lib/format'

function VoiceBody({ projectId }: { projectId: number }) {
  const { toast, errorText, activeProject, refreshActive, options, settings, refreshSettings } = useApp()
  const [summary, setSummary] = useState<any>(null)
  const [pacing, setPacing] = useState<any>(null)
  const [status, setStatus] = useState<any>(null)
  const [voices, setVoices] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [previewText, setPreviewText] = useState(
    'In nineteen forty seven, a discovery beneath the desert sand would change history forever.',
  )
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [selectedVoice, setSelectedVoice] = useState('')
  const [speed, setSpeed] = useState(Number(settings.voice_speed ?? 0))
  const [volume, setVolume] = useState(Number(settings.voice_volume ?? 0))
  const navigate = useNavigate()

  const load = async () => {
    try {
      const [voiceSummary, voiceStatus, voiceList, pacingReport] = await Promise.all([
        endpoints.voiceSummary(projectId),
        endpoints.voiceStatus(),
        endpoints.voices(activeProject?.language ?? 'en'),
        endpoints.pacingReport(projectId),
      ])
      setSummary(voiceSummary)
      setPacing(pacingReport)
      setStatus(voiceStatus)
      setVoices(voiceList.voices ?? [])
      setSelectedVoice(activeProject?.voice || voiceList.voices?.[0]?.id || '')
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
  }, [projectId, activeProject?.language])

  async function saveVoice(voiceId: string) {
    setSelectedVoice(voiceId)
    setBusy('voice')
    try {
      await endpoints.updateProject(projectId, { voice: voiceId })
      await refreshActive()
      toast('Narration voice saved for this project', 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function saveAudioSettings() {
    setBusy('settings')
    try {
      await endpoints.saveSettings({ voice_speed: speed, voice_volume: volume })
      await refreshSettings()
      toast('Voice settings saved', 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function preview() {
    setBusy('preview')
    setError('')
    try {
      const result = await endpoints.voicePreview({
        text: previewText,
        language: activeProject?.language ?? 'en',
        voice: selectedVoice || undefined,
        speed,
      })
      setPreviewUrl(`${result.url}?t=${Date.now()}`)
      toast(`Preview generated with ${result.provider}`, 'success')
    } catch (previewError) {
      setError(errorText(previewError))
    } finally {
      setBusy(null)
    }
  }

  async function generateAll(force: boolean) {
    setBusy('generate')
    setError('')
    try {
      const result = await endpoints.generateVoice(projectId, undefined, force)
      await load()
      await refreshActive()
      if (result.errors?.length) {
        setError(result.errors.join(' · '))
        toast('Some scenes failed to narrate', 'error')
      } else {
        toast(
          `Narration ready: ${result.generated} generated, ${result.cached} cached · ${fmtClock(
            result.total_narration_seconds,
          )}`,
          'success',
        )
      }
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function syncPacing() {
    setBusy('pacing')
    setError('')
    try {
      const result = await endpoints.syncPacing(projectId)
      await load()
      await refreshActive()
      const summaryText = `${result.synced ?? 0} scenes fitted`
      toast(
        result.unresolved?.length
          ? `${summaryText} · ${result.unresolved.length} need a longer scene`
          : summaryText,
        result.unresolved?.length ? 'info' : 'success',
      )
    } catch (pacingError) {
      setError(errorText(pacingError))
    } finally {
      setBusy(null)
    }
  }

  async function applySceneSpeed(sceneId: number, value: number) {
    setBusy(`speed-${sceneId}`)
    setError('')
    try {
      await endpoints.setSceneSpeed(sceneId, value)
      await load()
      toast('Scene speed applied and subtitles recalculated', 'success')
    } catch (speedError) {
      setError(errorText(speedError))
    } finally {
      setBusy(null)
    }
  }

  async function clearScene(sceneId: number) {
    setBusy(`clear-${sceneId}`)
    try {
      await endpoints.clearSceneAudio(sceneId)
      await load()
      toast('Scene audio removed', 'success')
    } catch (clearError) {
      setError(errorText(clearError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading voice studio…" />

  const languages = activeProject?.language === 'hi' ? 'हिन्दी' : 'English'

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 06"
        title="Voiceover studio"
        subtitle={`Natural male documentary narration in ${languages}. Scene audio is generated from the real narration text and measured for exact timing.`}
        actions={
          <>
            <Button onClick={() => generateAll(true)} loading={busy === 'generate'} icon={<RefreshCw size={15} />}>
              Regenerate all
            </Button>
            <Button variant="primary" onClick={() => generateAll(false)} loading={busy === 'generate'} icon={<AudioLines size={15} />}>
              Generate narration
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {status && (
        <Card className="!p-4">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone={status.available ? 'good' : 'bad'}>
              <Volume2 size={11} /> {status.provider}
            </Badge>
            <span className="text-[12px] text-slate-400">{status.detail}</span>
            <span className="ml-auto flex items-center gap-2 text-[11px] text-slate-500">
              <Info size={12} /> {summary?.voiced ?? 0}/{summary?.total ?? 0} scenes narrated ·{' '}
              {fmtClock(summary?.narration_seconds)} total
            </span>
          </div>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div className="space-y-3">
          {!summary?.scenes?.length && (
            <EmptyState
              icon={<AudioLines size={26} />}
              title="No scenes to narrate"
              description="Plan your scenes first, then come back to generate the voiceover."
              action={
                <Button variant="primary" onClick={() => navigate('/scenes')}>
                  Go to scene planner
                </Button>
              }
            />
          )}
          {summary?.scenes?.map((scene: any) => (
            <Card key={scene.id} className="!p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Badge tone="gold">#{scene.scene_no}</Badge>
                    <span className="truncate text-[13px] font-medium text-slate-200">{scene.title}</span>
                    {scene.has_audio ? (
                      <Badge tone="good">{fmtClock(scene.voice_duration)}</Badge>
                    ) : (
                      <Badge tone="warn">no audio</Badge>
                    )}
                  </div>
                  {scene.has_audio ? (
                    <audio controls src={scene.voice_url} className="mt-2.5 w-full" preload="none" />
                  ) : (
                    <p className="mt-1 text-[11px] text-slate-500">
                      Generate narration for this scene to lock its duration.
                    </p>
                  )}
                </div>
                <div className="flex gap-1.5">
                  <Button
                    onClick={async () => {
                      setBusy(`one-${scene.id}`)
                      try {
                        await endpoints.generateVoice(projectId, [scene.id], true)
                        await load()
                        toast(`Scene ${scene.scene_no} narrated`, 'success')
                      } catch (oneError) {
                        setError(errorText(oneError))
                      } finally {
                        setBusy(null)
                      }
                    }}
                    loading={busy === `one-${scene.id}`}
                    className="!px-3 !py-1.5 !text-[11px]"
                    icon={<RefreshCw size={12} />}
                  >
                    Regenerate
                  </Button>
                  {scene.has_audio && (
                    <button
                      onClick={() => clearScene(scene.id)}
                      className="rounded-lg border border-red-500/20 px-2 py-1.5 text-red-400 hover:bg-red-500/10"
                      title="Remove audio"
                    >
                      <Trash2 size={12} />
                    </button>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>

        <div className="space-y-4">
          <Card>
            <SectionTitle
              title="Narration pacing"
              hint={pacing ? `${pacing.mode ?? 'auto'} · limits ${pacing.limits?.min ?? 0.85}–${pacing.limits?.max ?? 1.2}×` : 'Automatic speed fit'}
            />
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] text-slate-500">
                {pacing?.scenes?.length ?? 0} scenes analysed
              </span>
              <Button variant="primary" onClick={syncPacing} loading={busy === 'pacing'}
                className="!px-3 !py-1.5 !text-[11px]">
                Auto-fit to scenes
              </Button>
            </div>
            <div className="mt-3 space-y-2">
              {(pacing?.scenes ?? []).map((scene: any) => (
                <div key={scene.scene_id ?? scene.scene_no} className="rounded-lg border border-white/[0.06] px-2.5 py-2">
                  <div className="flex items-center gap-2 text-[11px]">
                    <span className="text-gold-300">#{scene.scene_no}</span>
                    <span className="min-w-0 flex-1 truncate text-slate-400">{scene.title}</span>
                    <span className="text-slate-500">{scene.speed?.toFixed?.(2) ?? '1.00'}×</span>
                  </div>
                  <input
                    type="range"
                    min={0.85}
                    max={1.2}
                    step={0.01}
                    defaultValue={scene.speed ?? 1}
                    disabled={!scene.has_audio || busy === `speed-${scene.scene_id}`}
                    onMouseUp={(event) => applySceneSpeed(scene.scene_id, Number((event.target as HTMLInputElement).value))}
                    onTouchEnd={(event) => applySceneSpeed(scene.scene_id, Number((event.target as HTMLInputElement).value))}
                    className="mt-1 w-full accent-gold-400 disabled:opacity-40"
                  />
                  {scene.required_speed && Math.abs(scene.required_speed - (scene.speed ?? 1)) > 0.005 && (
                    <p className="mt-0.5 text-[10px] text-amber-400/80">
                      needs {scene.required_speed.toFixed(2)}× · scene may be too short
                    </p>
                  )}
                </div>
              ))}
              {!pacing?.scenes?.length && (
                <p className="text-[11px] text-slate-500">Generate narration first, then fit it to scene durations.</p>
              )}
            </div>
          </Card>

          <Card>
            <SectionTitle title="Voice" hint="Only voices this engine really provides" />
            <Field label="Narration voice">
              <Select
                value={selectedVoice}
                onChange={(event) => saveVoice(event.target.value)}
                options={(voices.length ? voices : [{ id: '', label: 'No voices available' }]).map(
                  (voice: any) => ({ value: voice.id, label: voice.label }),
                )}
              />
            </Field>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <Field label={`Speed ${speed > 0 ? '+' : ''}${speed}%`}>
                <input
                  type="range"
                  min={-30}
                  max={30}
                  step={5}
                  value={speed}
                  onChange={(event) => setSpeed(Number(event.target.value))}
                  className="w-full accent-gold-400"
                />
              </Field>
              <Field label={`Volume ${volume > 0 ? '+' : ''}${volume}%`}>
                <input
                  type="range"
                  min={-30}
                  max={30}
                  step={5}
                  value={volume}
                  onChange={(event) => setVolume(Number(event.target.value))}
                  className="w-full accent-gold-400"
                />
              </Field>
            </div>
            <Button
              className="mt-3 w-full"
              onClick={saveAudioSettings}
              loading={busy === 'settings'}
              icon={<Settings2 size={14} />}
            >
              Save voice settings
            </Button>
          </Card>

          <Card>
            <SectionTitle title="Test the voice" hint="Generate a short preview before committing" />
            <Textarea
              rows={4}
              value={previewText}
              onChange={(event) => setPreviewText(event.target.value)}
              className="text-[12.5px]"
            />
            <Button
              variant="primary"
              className="mt-3 w-full"
              onClick={preview}
              loading={busy === 'preview'}
              icon={<Play size={14} />}
            >
              Generate preview
            </Button>
            {previewUrl && (
              <audio controls src={previewUrl} className="mt-3 w-full" autoPlay preload="none" />
            )}
          </Card>

          <Card>
            <SectionTitle title="Export" hint="Full narration as a single audio file" />
            <a className="btn-ghost w-full" href={`/api/voice/${projectId}/export`}>
              <Download size={14} /> Download narration (MP3)
            </a>
            <Button className="mt-2 w-full" onClick={() => navigate('/visuals')}>
              Next: visuals
            </Button>
          </Card>
        </div>
      </div>
    </div>
  )
}

export default function Voice() {
  return <ProjectGate>{(projectId) => <VoiceBody projectId={projectId} />}</ProjectGate>
}
