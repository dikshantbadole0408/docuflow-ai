import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Image as ImageIcon, RefreshCw, Upload, Wand2 } from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import { ProjectGate } from '../components/Layout'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
} from '../components/ui'

function VisualsBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive } = useApp()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [strategy, setStrategy] = useState('auto')
  const fileInputs = useRef<Record<number, HTMLInputElement | null>>({})
  const navigate = useNavigate()

  const load = async () => {
    try {
      setData(await endpoints.visuals(projectId))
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

  async function generate(force: boolean, sceneIds?: number[]) {
    setBusy(force ? 'force' : 'generate')
    setError('')
    try {
      const result = await endpoints.generateVisuals(projectId, strategy, force)
      await load()
      await refreshActive()
      toast(
        `${result.stock} stock image(s), ${result.generated} generated, ${result.kept} kept`,
        'success',
      )
      if (result.failures?.length) {
        toast('Some stock searches failed — generated visuals were used instead', 'info')
      }
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function upload(sceneId: number, file: File) {
    setBusy(`upload-${sceneId}`)
    try {
      await endpoints.uploadSceneImage(projectId, sceneId, file)
      await load()
      toast('Image uploaded and assigned', 'success')
    } catch (uploadError) {
      setError(errorText(uploadError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading visual library…" />

  const scenes = data?.scenes ?? []

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 07 / 10"
        title="Visual library"
        subtitle="Licensed stock imagery from Wikimedia Commons first, locally generated title art as the always-available fallback. Every asset stores its licence and credit."
        actions={
          <>
            <Button onClick={() => generate(true)} loading={busy === 'force'} icon={<RefreshCw size={15} />}>
              Rebuild all
            </Button>
            <Button variant="primary" onClick={() => generate(false)} loading={busy === 'generate'} icon={<Wand2 size={15} />}>
              Assign visuals
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <Card className="!p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[220px]">
            <label className="label">Source strategy</label>
            <Select
              value={strategy}
              onChange={(event) => setStrategy(event.target.value)}
              options={[
                { value: 'auto', label: 'Auto — Wikimedia, then generated' },
                { value: 'stock', label: 'Stock only — Wikimedia Commons' },
                { value: 'generated', label: 'Generated only — no downloads' },
              ]}
            />
          </div>
          <div className="text-[11px] leading-relaxed text-slate-500">
            <div>
              Assigned: <span className="text-slate-300">{data?.assigned ?? 0}</span> / {data?.total ?? 0}
            </div>
            <div>
              Wikimedia licensing is stored per asset. Generated art is produced locally, so it is
              free to use.
            </div>
          </div>
        </div>
      </Card>

      {!scenes.length && (
        <EmptyState
          icon={<ImageIcon size={26} />}
          title="No scenes yet"
          description="Plan your scenes first — visuals are assigned per scene."
          action={
            <Button variant="primary" onClick={() => navigate('/scenes')}>
              Go to scene planner
            </Button>
          }
        />
      )}

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {scenes.map((scene: any) => (
          <Card key={scene.id} className="!p-3">
            <div className="relative aspect-video overflow-hidden rounded-xl border border-white/10 bg-ink-900">
              {scene.image_url ? (
                <img src={scene.image_url} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-1 text-slate-600">
                  <ImageIcon size={20} />
                  <span className="text-[10px]">no visual assigned</span>
                </div>
              )}
              <span className="absolute left-1.5 top-1.5 rounded-md bg-black/70 px-1.5 py-0.5 text-[10px] font-semibold text-gold-300">
                #{scene.scene_no}
              </span>
              {busy === `upload-${scene.id}` && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/60 text-[11px] text-white">
                  uploading…
                </div>
              )}
            </div>
            <div className="mt-2 flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="truncate text-[12.5px] font-medium text-slate-200">{scene.title}</div>
                <div className="mt-0.5 truncate text-[10px] text-slate-500">{scene.visual_prompt || '—'}</div>
              </div>
              {scene.has_image ? <Badge tone="good">ready</Badge> : <Badge tone="warn">missing</Badge>}
            </div>
            <div className="mt-2.5 flex gap-1.5">
              <input
                type="file"
                accept="image/*"
                className="hidden"
                ref={(element) => {
                  fileInputs.current[scene.id] = element
                }}
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  if (file) upload(scene.id, file)
                  event.target.value = ''
                }}
              />
              <Button
                className="flex-1 !px-2 !py-1.5 !text-[11px]"
                onClick={() => fileInputs.current[scene.id]?.click()}
                icon={<Upload size={12} />}
              >
                Upload
              </Button>
              <Button
                className="flex-1 !px-2 !py-1.5 !text-[11px]"
                onClick={() => generate(true, [scene.id])}
                loading={busy === 'force'}
                icon={<RefreshCw size={12} />}
              >
                Replace
              </Button>
            </div>
          </Card>
        ))}
      </div>

      {data?.assets?.length > 0 && (
        <Card>
          <SectionTitle
            title="Asset register"
            hint="Sources, licences and credits — keep this with your published video"
          />
          <div className="max-h-[320px] space-y-2 overflow-y-auto pr-1">
            {data.assets.slice(0, 40).map((asset: any) => (
              <div
                key={asset.id}
                className="flex flex-wrap items-center gap-2 rounded-lg border border-white/[0.05] bg-white/[0.015] px-3 py-2 text-[11px]"
              >
                <Badge tone={asset.source === 'generated' ? 'info' : 'good'}>{asset.source}</Badge>
                <span className="text-slate-400">{asset.license}</span>
                {asset.credit && (
                  <span className="min-w-0 flex-1 truncate text-slate-600">{asset.credit}</span>
                )}
                <span className="text-slate-600">
                  {asset.width}×{asset.height}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}

export default function Visuals() {
  return <ProjectGate>{(projectId) => <VisualsBody projectId={projectId} />}</ProjectGate>
}
