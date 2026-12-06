import { useEffect, useState } from 'react'
import { Hash, Save, Sparkles, Tags } from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import { ProjectGate } from '../components/Layout'
import {
  Badge,
  Button,
  Card,
  CopyButton,
  ErrorNote,
  Field,
  Input,
  PageHeader,
  SectionTitle,
  Spinner,
  Textarea,
} from '../components/ui'

function SeoBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive } = useApp()
  const [data, setData] = useState<any>(null)
  const [form, setForm] = useState<any>({
    title: '',
    description: '',
    tags: '',
    hashtags: '',
    thumbnail_text: '',
    pinned_comment: '',
  })
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')

  const hydrate = (seo: any) => {
    setData(seo)
    setForm({
      title: seo?.title ?? '',
      description: seo?.description ?? '',
      tags: (seo?.tags ?? []).join(', '),
      hashtags: seo?.hashtags ?? '',
      thumbnail_text: seo?.thumbnail_text ?? '',
      pinned_comment: seo?.pinned_comment ?? '',
    })
  }

  const load = async () => {
    try {
      hydrate(await endpoints.seo(projectId))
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
    setBusy('generate')
    setError('')
    try {
      hydrate(await endpoints.generateSeo(projectId))
      await refreshActive()
      toast('SEO metadata generated', 'success')
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function save() {
    setBusy('save')
    try {
      const result = await endpoints.saveSeo(projectId, {
        title: form.title,
        description: form.description,
        tags: form.tags.split(',').map((tag: string) => tag.trim()).filter(Boolean),
        hashtags: form.hashtags,
        thumbnail_text: form.thumbnail_text,
        pinned_comment: form.pinned_comment,
      })
      hydrate(result)
      toast('SEO metadata saved', 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading SEO studio…" />

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 12"
        title="YouTube SEO studio"
        subtitle="Titles, description, tags, chapters and pinned comment derived from the actual documentary content and sources."
        actions={
          <>
            <Button onClick={generate} loading={busy === 'generate'} icon={<Sparkles size={15} />}>
              {data?.exists ? 'Regenerate' : 'Generate metadata'}
            </Button>
            <Button variant="primary" onClick={save} loading={busy === 'save'} icon={<Save size={15} />}>
              Save
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <div className="space-y-4">
          <Card>
            <div className="mb-2 flex items-center justify-between">
              <SectionTitle title="Video title" hint={`${form.title.length}/100 characters`} />
              <CopyButton value={form.title} />
            </div>
            <Input
              value={form.title}
              onChange={(event) => setForm({ ...form, title: event.target.value })}
              maxLength={100}
            />
          </Card>

          <Card>
            <div className="mb-2 flex items-center justify-between">
              <SectionTitle title="Description" hint={`${form.description.length}/5000 characters`} />
              <CopyButton value={form.description} />
            </div>
            <Textarea
              rows={16}
              value={form.description}
              onChange={(event) => setForm({ ...form, description: event.target.value })}
              className="text-[12.5px] leading-relaxed"
            />
          </Card>

          <Card>
            <SectionTitle title="Tags" hint="Comma separated · YouTube allows 500 characters" />
            <Textarea
              rows={3}
              value={form.tags}
              onChange={(event) => setForm({ ...form, tags: event.target.value })}
              className="text-[12.5px]"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {String(form.tags)
                .split(',')
                .map((tag: string) => tag.trim())
                .filter(Boolean)
                .slice(0, 24)
                .map((tag: string, index: number) => (
                  <Badge key={`${tag}-${index}`}>
                    <Tags size={10} /> {tag}
                  </Badge>
                ))}
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <SectionTitle title="Chapters" hint="Also used inside the description" />
            <div className="space-y-1.5">
              {(data?.chapters ?? []).map((chapter: any, index: number) => (
                <div key={index} className="flex gap-2 text-[11.5px]">
                  <span className="w-12 shrink-0 text-gold-400/80">{chapter.time}</span>
                  <span className="min-w-0 flex-1 text-slate-400">{chapter.title}</span>
                </div>
              ))}
              {!data?.chapters?.length && (
                <p className="text-[12px] text-slate-500">Generate metadata to create chapters.</p>
              )}
            </div>
          </Card>

          <Card>
            <SectionTitle title="Hashtags" hint="First three appear above the title" />
            <Input
              value={form.hashtags}
              onChange={(event) => setForm({ ...form, hashtags: event.target.value })}
            />
            <div className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-500">
              <Hash size={12} /> {(form.hashtags.match(/#/g) || []).length} hashtags
            </div>
          </Card>

          <Card>
            <SectionTitle title="Thumbnail text suggestion" />
            <Input
              value={form.thumbnail_text}
              onChange={(event) => setForm({ ...form, thumbnail_text: event.target.value })}
              maxLength={60}
            />
          </Card>

          <Card>
            <SectionTitle title="Pinned comment" />
            <Textarea
              rows={4}
              value={form.pinned_comment}
              onChange={(event) => setForm({ ...form, pinned_comment: event.target.value })}
              className="text-[12.5px]"
            />
            <div className="mt-2">
              <CopyButton value={form.pinned_comment} />
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}

export default function Seo() {
  return <ProjectGate>{(projectId) => <SeoBody projectId={projectId} />}</ProjectGate>
}
