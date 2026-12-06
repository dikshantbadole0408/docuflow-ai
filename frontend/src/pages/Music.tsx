import { useEffect, useState } from 'react'
import { Music4, RefreshCw, Shuffle } from 'lucide-react'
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
  SectionTitle,
  Select,
  Spinner,
} from '../components/ui'

const MOODS = ['dramatic', 'historical', 'mystery', 'educational', 'emotional', 'ambient']

function MusicBody({ projectId }: { projectId: number }) {
  const { toast, errorText, settings, refreshSettings } = useApp()
  const [library, setLibrary] = useState<any[]>([])
  const [scenes, setScenes] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [volume, setVolume] = useState(Number(settings.music_volume ?? 0.1))

  const load = async () => {
    try {
      const [music, sceneData] = await Promise.all([
        endpoints.musicLibrary(),
        endpoints.scenes(projectId),
      ])
      setLibrary(music.items ?? [])
      setScenes(sceneData.scenes ?? [])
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

  async function prepareAll() {
    setBusy('prepare')
    try {
      await endpoints.prepareMusic(projectId)
      await load()
      toast('Soundtrack beds prepared', 'success')
    } catch (prepareError) {
      setError(errorText(prepareError))
    } finally {
      setBusy(null)
    }
  }

  async function setMood(sceneId: number, mood: string) {
    setBusy(`mood-${sceneId}`)
    try {
      await endpoints.updateScene(sceneId, { music_mood: mood })
      setScenes((current) => current.map((scene) => (scene.id === sceneId ? { ...scene, music_mood: mood } : scene)))
      toast('Scene mood updated', 'success')
    } catch (moodError) {
      setError(errorText(moodError))
    } finally {
      setBusy(null)
    }
  }

  async function saveVolume() {
    setBusy('volume')
    try {
      await endpoints.saveSettings({ music_volume: volume })
      await refreshSettings()
      toast('Music level saved', 'success')
    } catch (volumeError) {
      setError(errorText(volumeError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading soundtrack…" />

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 11"
        title="Music studio"
        subtitle="Royalty-free beds synthesised locally with FFmpeg. The renderer ducks them under narration, fades them in and out and keeps them below speech."
        actions={<Button variant="primary" onClick={prepareAll} loading={busy === 'prepare'} icon={<Shuffle size={15} />}>
          Prepare beds
        </Button>}
      />
      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <Card>
          <SectionTitle title="Soundtrack library" hint="Generated on demand from FFmpeg lavfi sources" />
          <div className="space-y-2">
            {library.map((bed: any) => (
              <div key={bed.mood} className="rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-2">
                <div className="flex items-center gap-2">
                  <Music4 size={13} className="text-gold-400/80" />
                  <span className="text-[12.5px] capitalize text-slate-200">{bed.label ?? bed.mood}</span>
                  <Badge tone={bed.exists ? 'good' : 'warn'}>{bed.exists ? 'ready' : 'on demand'}</Badge>
                  <span className="ml-auto text-[10px] text-slate-600">{bed.mood}</span>
                </div>
                {bed.url && <audio controls src={bed.url} className="mt-2 w-full" preload="none" />}
              </div>
            ))}
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <SectionTitle title="Mix" hint="Narration is normalised to -16 LUFS" />
            <label className="label">Music level ({Math.round(volume * 100)}%)</label>
            <input type="range" min={0} max={0.4} step={0.01} value={volume}
              onChange={(event) => setVolume(Number(event.target.value))}
              className="w-full accent-gold-400" />
            <Button className="mt-2 w-full" onClick={saveVolume} loading={busy === 'volume'} icon={<RefreshCw size={14} />}>
              Save level
            </Button>
          </Card>
        </div>
      </div>

      <Card>
        <SectionTitle title="Scene moods" hint="Each scene can use a different bed; the renderer picks the dominant mood" />
        <div className="grid gap-2 md:grid-cols-2">
          {scenes.map((scene) => (
            <div key={scene.id} className="flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-2">
              <Badge tone="gold">#{scene.scene_no}</Badge>
              <span className="min-w-0 flex-1 truncate text-[12px] text-slate-300">{scene.title}</span>
              <div className="w-[130px]">
                <Field label="">
                  <Select
                    value={scene.music_mood ?? 'dramatic'}
                    onChange={(event) => setMood(scene.id, event.target.value)}
                    options={MOODS.map((mood) => ({ value: mood, label: mood }))}
                  />
                </Field>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}

export default function Music() {
  return <ProjectGate>{(projectId) => <MusicBody projectId={projectId} />}</ProjectGate>
}
