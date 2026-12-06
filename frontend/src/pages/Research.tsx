import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BookOpen,
  CheckCircle2,
  ExternalLink,
  ListChecks,
  RefreshCw,
  ShieldQuestion,
  Wand2,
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
  PageHeader,
  SectionTitle,
  Spinner,
} from '../components/ui'

function ResearchBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive } = useApp()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<'run' | 'script' | null>(null)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const load = async () => {
    try {
      setData(await endpoints.research(projectId))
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

  async function runResearch(refresh: boolean) {
    setBusy('run')
    setError('')
    try {
      const result = await endpoints.generateResearch(projectId, refresh)
      setData(result)
      await refreshActive()
      toast(
        result.source_count
          ? `Collected ${result.source_count} sources and ${result.notes.length} notes`
          : 'Planning notes created — no live sources were reachable',
        result.source_count ? 'success' : 'info',
      )
    } catch (runError) {
      setError(errorText(runError))
    } finally {
      setBusy(null)
    }
  }

  async function writeScript() {
    setBusy('script')
    setError('')
    try {
      const result = await endpoints.generateScript(projectId, true, true)
      toast(`Script written with ${result.scene_count} scenes`, 'success')
      navigate('/script')
    } catch (scriptError) {
      setError(errorText(scriptError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading research…" />

  const groups = data?.groups ?? {}
  const overview = groups.overview ?? []
  const facts = groups.fact ?? []
  const timeline = groups.timeline ?? []
  const angles = groups.angle ?? []
  const sources = data?.sources ?? []

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 03"
        title="Research studio"
        subtitle="Real sources first. Facts are stored with the link they came from; anything generated locally is labelled as planning guidance, never as verified fact."
        actions={
          <>
            <Button onClick={() => runResearch(true)} loading={busy === 'run'} icon={<RefreshCw size={15} />}>
              {sources.length ? 'Refresh research' : 'Run research'}
            </Button>
            <Button
              variant="primary"
              onClick={writeScript}
              loading={busy === 'script'}
              icon={<Wand2 size={15} />}
              disabled={!data?.notes?.length}
            >
              Write script
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {!data?.notes?.length && (
        <EmptyState
          icon={<BookOpen size={26} />}
          title="No research yet"
          description="Run the research engine to pull real encyclopaedic sources, extract dated facts and build a verification checklist."
          action={
            <Button variant="primary" onClick={() => runResearch(false)} loading={busy === 'run'}>
              Run research engine
            </Button>
          }
        />
      )}

      {data?.notes?.length > 0 && (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <Card className="!p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Sources</div>
              <div className="mt-1 text-2xl font-semibold text-white">{sources.length}</div>
              <div className="mt-1 text-[11px] text-slate-500">
                {data.has_live_sources ? 'live, linkable references' : 'offline — planning only'}
              </div>
            </Card>
            <Card className="!p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Verified facts</div>
              <div className="mt-1 text-2xl font-semibold text-white">{facts.length}</div>
              <div className="mt-1 text-[11px] text-slate-500">quoted with their source</div>
            </Card>
            <Card className="!p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Timeline entries</div>
              <div className="mt-1 text-2xl font-semibold text-white">{timeline.length}</div>
              <div className="mt-1 text-[11px] text-slate-500">dated statements</div>
            </Card>
            <Card className="!p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-slate-500">Checklist</div>
              <div className="mt-1 text-2xl font-semibold text-white">{data.checklist?.length ?? 0}</div>
              <div className="mt-1 text-[11px] text-slate-500">items before publishing</div>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
            <div className="space-y-4">
              {overview.length > 0 && (
                <Card>
                  <SectionTitle title="Background from sources" hint="Verbatim extracts — check the link before quoting" />
                  <div className="space-y-3">
                    {overview.map((note: any) => (
                      <div key={note.id} className="rounded-xl border border-white/[0.06] bg-white/[0.015] p-3.5">
                        <div className="mb-1.5 flex items-center gap-2">
                          <Badge tone="good">
                            <CheckCircle2 size={11} /> source-backed
                          </Badge>
                          <span className="text-[11px] text-slate-500">{note.heading}</span>
                        </div>
                        <p className="text-[13px] leading-relaxed text-slate-300">{note.body}</p>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              {facts.length > 0 && (
                <Card>
                  <SectionTitle title="Facts in the script pool" hint="These sentences may be quoted, with attribution" />
                  <ul className="space-y-2.5">
                    {facts.map((fact: any) => (
                      <li key={fact.id} className="flex gap-2.5 text-[13px] leading-relaxed text-slate-300">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-gold-400/70" />
                        <span>
                          {fact.body}
                          <span className="ml-1 text-[11px] text-slate-500">— {fact.heading}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}

              {timeline.length > 0 && (
                <Card>
                  <SectionTitle title="Timeline" hint="Ordered by the year stated in the source" />
                  <ol className="relative space-y-3 border-l border-white/10 pl-5">
                    {timeline.map((item: any) => (
                      <li key={item.id} className="relative">
                        <span className="absolute -left-[26px] top-1 h-2.5 w-2.5 rounded-full border-2 border-ink-850 bg-gold-400" />
                        <div className="text-[11px] font-semibold text-gold-300">{item.heading}</div>
                        <p className="text-[12.5px] leading-relaxed text-slate-400">{item.body}</p>
                      </li>
                    ))}
                  </ol>
                </Card>
              )}

              <Card>
                <SectionTitle
                  title="Verification checklist"
                  hint="DocuFlow never presents uncertain claims as confirmed"
                />
                <ul className="space-y-2">
                  {(data.checklist ?? []).map((item: string, index: number) => (
                    <li key={index} className="flex items-start gap-2 text-[13px] text-slate-300">
                      <ListChecks size={14} className="mt-0.5 shrink-0 text-emerald-400/80" />
                      <span className="leading-relaxed">{item}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            </div>

            <div className="space-y-4">
              <Card>
                <SectionTitle title="Sources" hint={`${sources.length} reference(s)`} />
                {!sources.length && (
                  <p className="text-[13px] leading-relaxed text-slate-500">
                    No live sources were retrieved. Connect to the internet and refresh before
                    publishing anything as fact.
                  </p>
                )}
                <div className="space-y-2.5">
                  {sources.map((source: any) => (
                    <a
                      key={source.id}
                      href={source.url}
                      target="_blank"
                      rel="noreferrer"
                      className="block rounded-xl border border-white/[0.06] bg-white/[0.015] p-3 transition hover:border-gold-400/30"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-[13px] font-medium text-slate-200">{source.title}</span>
                        <ExternalLink size={13} className="mt-0.5 shrink-0 text-slate-500" />
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">{source.publisher}</div>
                      <div className="mt-0.5 text-[10px] text-slate-600">{source.license_note}</div>
                    </a>
                  ))}
                </div>
              </Card>

              <Card>
                <SectionTitle title="Research angles" hint="Generated planning prompts (not facts)" />
                <div className="space-y-3">
                  {angles.map((angle: any) => (
                    <div key={angle.id} className="flex gap-2">
                      <ShieldQuestion size={14} className="mt-0.5 shrink-0 text-violet-300" />
                      <div>
                        <div className="text-[12px] font-medium text-slate-200">{angle.heading}</div>
                        <p className="text-[12px] leading-relaxed text-slate-500">{angle.body}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export default function Research() {
  return <ProjectGate>{(projectId) => <ResearchBody projectId={projectId} />}</ProjectGate>
}
