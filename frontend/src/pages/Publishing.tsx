import { useEffect, useState } from 'react'
import { CheckCircle2, ExternalLink, Plug, UploadCloud, Youtube } from 'lucide-react'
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
  StatusBadge,
  Textarea,
  Toggle,
} from '../components/ui'
import { relativeTime } from '../lib/format'

function PublishingBody({ projectId }: { projectId: number }) {
  const { toast, errorText, activeProject } = useApp()
  const [status, setStatus] = useState<any>(null)
  const [seo, setSeo] = useState<any>(null)
  const [uploads, setUploads] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState({
    title: '',
    description: '',
    privacy: 'private',
    category_id: '27',
    approved: false,
  })

  const load = async () => {
    try {
      const [youtubeStatus, seoData, uploadList] = await Promise.all([
        endpoints.youtubeStatus(),
        endpoints.seo(projectId),
        endpoints.youtubeUploads(projectId),
      ])
      setStatus(youtubeStatus)
      setSeo(seoData)
      setUploads(uploadList)
      setForm((current) => ({
        ...current,
        title: current.title || seoData?.title || activeProject?.title || '',
        description: current.description || seoData?.description || '',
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

  async function connect() {
    setBusy('connect')
    setError('')
    try {
      const result = await endpoints.youtubeConnect()
      window.open(result.authorization_url, '_blank', 'noopener')
      toast('Complete the Google consent screen, then refresh this page', 'info')
    } catch (connectError) {
      setError(errorText(connectError))
    } finally {
      setBusy(null)
    }
  }

  async function upload() {
    if (!form.approved) {
      toast('Tick the approval checkbox first', 'error')
      return
    }
    setBusy('upload')
    setError('')
    try {
      const result = await endpoints.youtubeUpload(projectId, {
        title: form.title,
        description: form.description,
        privacy: form.privacy,
        category_id: form.category_id,
        approved: true,
      })
      toast(`Uploaded: ${result.video_url || result.video_id}`, 'success')
      await load()
    } catch (uploadError) {
      setError(errorText(uploadError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Checking YouTube connection…" />

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 13"
        title="YouTube publishing"
        subtitle="Upload only after you approve it. Tokens are encrypted at rest and the app never stores your Google password."
        actions={
          status?.connected ? (
            <Badge tone="good">
              <CheckCircle2 size={11} /> Connected
            </Badge>
          ) : (
            <Button variant="primary" onClick={connect} loading={busy === 'connect'} icon={<Plug size={15} />}>
              Connect channel
            </Button>
          )
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          <Card>
            <SectionTitle
              title="Channel"
              hint={status?.connected ? status.channel?.title : 'No channel connected'}
              right={<Badge tone={status?.configured ? 'good' : 'warn'}>{status?.configured ? 'API configured' : 'API not configured'}</Badge>}
            />
            {status?.connected ? (
              <div className="flex items-center gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                {status.channel?.thumbnail && (
                  <img src={status.channel.thumbnail} alt="" className="h-10 w-10 rounded-full" />
                )}
                <div>
                  <div className="text-[13px] font-medium text-slate-200">{status.channel?.title}</div>
                  <div className="text-[11px] text-slate-500">{status.channel?.id}</div>
                </div>
                <a
                  href={`https://youtube.com/channel/${status.channel?.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-auto text-slate-400 hover:text-white"
                >
                  <ExternalLink size={15} />
                </a>
              </div>
            ) : (
              <>
                <p className="text-[13px] leading-relaxed text-slate-400">
                  {status?.configured
                    ? 'API credentials found. Click Connect channel to authorise DocuFlow for uploads only.'
                    : 'YouTube publishing needs your own Google Cloud OAuth client. Everything else in DocuFlow works without it.'}
                </p>
                <ol className="mt-3 space-y-1.5 text-[12px] text-slate-500">
                  {(status?.setup_steps ?? []).map((step: string, index: number) => (
                    <li key={index} className="flex gap-2">
                      <span className="text-gold-400/70">{index + 1}.</span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ol>
                {status?.libraries_installed === false && (
                  <div className="mt-3 rounded-xl border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
                    Google libraries are not installed. Run{' '}
                    <code>pip install -r backend/requirements-youtube.txt</code>.
                  </div>
                )}
              </>
            )}
            <div className="mt-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2.5 text-[11px] leading-relaxed text-slate-500">
              <Youtube size={12} className="mr-1 inline" />
              {status?.quota_note}
            </div>
          </Card>

          <Card>
            <SectionTitle title="Upload details" hint="Prefilled from the SEO studio — edit anything" />
            <Field label="Title">
              <Input
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
                maxLength={100}
              />
            </Field>
            <Field label="Description" className="mt-3">
              <Textarea
                rows={8}
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
                className="text-[12.5px]"
              />
            </Field>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <Field label="Privacy">
                <Select
                  value={form.privacy}
                  onChange={(event) => setForm({ ...form, privacy: event.target.value })}
                  options={[
                    { value: 'private', label: 'Private' },
                    { value: 'unlisted', label: 'Unlisted' },
                    { value: 'public', label: 'Public' },
                  ]}
                />
              </Field>
              <Field label="Category">
                <Select
                  value={form.category_id}
                  onChange={(event) => setForm({ ...form, category_id: event.target.value })}
                  options={[
                    { value: '27', label: 'Education' },
                    { value: '28', label: 'Science & Technology' },
                    { value: '24', label: 'Entertainment' },
                    { value: '22', label: 'People & Blogs' },
                    { value: '19', label: 'Travel & Events' },
                  ]}
                />
              </Field>
            </div>

            <div className="mt-3">
              <Toggle
                label="I approve this upload"
                hint="Required. Nothing is published to YouTube without this."
                checked={form.approved}
                onChange={(value) => setForm({ ...form, approved: value })}
              />
            </div>

            <Button
              variant="primary"
              className="mt-4 w-full"
              onClick={upload}
              loading={busy === 'upload'}
              disabled={!status?.connected || !form.approved}
              icon={<UploadCloud size={15} />}
            >
              Upload final MP4
            </Button>
            {!status?.connected && (
              <p className="mt-2 text-[11px] text-slate-500">
                Connect a channel first. The rendered MP4 stays on disk until you do.
              </p>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <SectionTitle title="Upload history" hint="Every attempt is logged" />
            {!uploads.length && <p className="text-[12px] text-slate-500">No uploads yet.</p>}
            <div className="space-y-2">
              {uploads.map((item) => (
                <div key={item.id} className="rounded-xl border border-white/[0.06] bg-white/[0.015] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-[12px] text-slate-200">{item.title}</span>
                    <StatusBadge status={item.status} />
                  </div>
                  <div className="mt-1 text-[10.5px] text-slate-500">
                    {item.privacy} · {relativeTime(item.updated_at)}
                  </div>
                  {item.message && (
                    <div className="mt-1 text-[10.5px] leading-relaxed text-slate-600">{item.message}</div>
                  )}
                  {item.video_url && (
                    <a href={item.video_url} target="_blank" rel="noreferrer" className="link mt-1 inline-block text-[11px]">
                      Open on YouTube
                    </a>
                  )}
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <SectionTitle title="Guardrails" />
            <ul className="space-y-2 text-[12px] leading-relaxed text-slate-400">
              <li>· Upload requires explicit approval every single time.</li>
              <li>· Only the final MP4 is uploaded — never source media.</li>
              <li>· OAuth tokens are encrypted with a local key (chmod 600).</li>
              <li>· Minimum scopes: upload + read-only channel info.</li>
              <li>· Thumbnail upload is attempted, and reported if the API refuses.</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}

export default function Publishing() {
  return <ProjectGate>{(projectId) => <PublishingBody projectId={projectId} />}</ProjectGate>
}
