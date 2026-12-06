import { useEffect, useState } from 'react'
import { Download, Image as ImageIcon, Sparkles } from 'lucide-react'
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
  SectionTitle,
  Select,
  Spinner,
  Toggle,
} from '../components/ui'

function ThumbnailBody({ projectId }: { projectId: number }) {
  const { toast, errorText, activeProject, refreshActive } = useApp()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [form, setForm] = useState({
    text: '',
    subtext: '',
    font_size: 86,
    text_color: '#FFFFFF',
    accent_color: '#F5B942',
    position: 'bottom',
    use_scene_image: 1,
  })

  const load = async () => {
    try {
      const result = await endpoints.thumbnail(projectId)
      setData(result)
      setForm((current) => ({
        ...current,
        text: current.text || result.thumbnail?.text || activeProject?.title || '',
        subtext:
          current.subtext ||
          result.thumbnail?.subtext ||
          `${activeProject?.duration_minutes ?? 5} MIN DOCUMENTARY`,
      }))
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

  async function generate() {
    setBusy(true)
    setError('')
    try {
      await endpoints.generateThumbnail(projectId, {
        ...form,
        use_scene_image: Number(form.use_scene_image) || null,
      })
      await load()
      await refreshActive()
      toast('Thumbnail rendered at 1280×720', 'success')
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading thumbnail studio…" />

  const latest = data?.thumbnail

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 11"
        title="Thumbnail studio"
        subtitle="1280×720 YouTube thumbnails built from your own scene imagery or uploads — no unlicensed posters, no celebrity stills."
        actions={
          <Button variant="primary" onClick={generate} loading={busy} icon={<Sparkles size={15} />}>
            Render thumbnail
          </Button>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <Card>
          <SectionTitle
            title="Preview"
            hint={latest ? 'Rendered on the backend with Pillow' : 'No thumbnail yet'}
            right={latest ? <Badge tone="good">1280 × 720</Badge> : undefined}
          />
          <div className="overflow-hidden rounded-xl border border-white/10 bg-ink-900">
            {latest?.url ? (
              <img src={`${latest.url}?t=${latest.id}`} alt="thumbnail" className="w-full" />
            ) : (
              <div className="flex aspect-video flex-col items-center justify-center gap-2 text-slate-600">
                <ImageIcon size={26} />
                <span className="text-[12px]">Configure the text and render a thumbnail</span>
              </div>
            )}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {latest?.url && (
              <a href={latest.url} className="btn-ghost !py-1.5 !text-[11px]" download>
                <Download size={13} /> Download JPG
              </a>
            )}
            {latest?.png_url && (
              <a href={latest.png_url} className="btn-ghost !py-1.5 !text-[11px]" download>
                <Download size={13} /> Download PNG
              </a>
            )}
          </div>

          {data?.history?.length > 1 && (
            <div className="mt-4">
              <div className="label">Earlier versions</div>
              <div className="grid grid-cols-3 gap-2">
                {data.history.slice(1, 7).map((item: any) => (
                  <div key={item.id} className="overflow-hidden rounded-lg border border-white/10">
                    {item.url ? (
                      <img src={item.url} alt="" className="aspect-video w-full object-cover" />
                    ) : (
                      <div className="aspect-video bg-ink-900" />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>

        <Card>
          <SectionTitle title="Layout" hint="Text is auto-fitted to the safe area" />
          <Field label="Headline">
            <Input
              value={form.text}
              onChange={(event) => setForm({ ...form, text: event.target.value })}
              maxLength={60}
            />
          </Field>
          <Field label="Subtext" className="mt-3">
            <Input
              value={form.subtext}
              onChange={(event) => setForm({ ...form, subtext: event.target.value })}
              maxLength={70}
            />
          </Field>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Field label="Font size">
              <Input
                type="number"
                min={28}
                max={180}
                value={form.font_size}
                onChange={(event) => setForm({ ...form, font_size: Number(event.target.value) })}
              />
            </Field>
            <Field label="Position">
              <Select
                value={form.position}
                onChange={(event) => setForm({ ...form, position: event.target.value })}
                options={[
                  { value: 'top', label: 'Top' },
                  { value: 'center', label: 'Center' },
                  { value: 'bottom', label: 'Bottom' },
                ]}
              />
            </Field>
            <Field label="Text colour">
              <Input
                type="color"
                value={form.text_color}
                onChange={(event) => setForm({ ...form, text_color: event.target.value })}
                className="h-10 !p-1"
              />
            </Field>
            <Field label="Accent colour">
              <Input
                type="color"
                value={form.accent_color}
                onChange={(event) => setForm({ ...form, accent_color: event.target.value })}
                className="h-10 !p-1"
              />
            </Field>
          </div>
          <Field label="Background from scene" className="mt-3" hint="Uses that scene's assigned image">
            <Input
              type="number"
              min={1}
              value={form.use_scene_image}
              onChange={(event) => setForm({ ...form, use_scene_image: Number(event.target.value) })}
            />
          </Field>
          <Button variant="primary" className="mt-4 w-full" onClick={generate} loading={busy}>
            Render thumbnail
          </Button>
        </Card>
      </div>
    </div>
  )
}

export default function Thumbnail() {
  return <ProjectGate>{(projectId) => <ThumbnailBody projectId={projectId} />}</ProjectGate>
}
