import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Captions, Download, Save, Sparkles } from 'lucide-react'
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
  SectionTitle,
  Select,
  Spinner,
  Textarea,
  Toggle,
} from '../components/ui'
import { fmtClock } from '../lib/format'

function SubtitlesBody({ projectId }: { projectId: number }) {
  const { toast, errorText, activeProject, refreshActive } = useApp()
  const [data, setData] = useState<any>(null)
  const [content, setContent] = useState('')
  const [dirty, setDirty] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [fontSize, setFontSize] = useState(44)
  const [fontName, setFontName] = useState('Noto Sans Devanagari')
  const [highlight, setHighlight] = useState(false)
  const navigate = useNavigate()

  const load = async () => {
    try {
      const result = await endpoints.subtitles(projectId)
      setData(result)
      setContent(result.srt ?? '')
      setDirty(false)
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
      const result = await endpoints.generateSubtitles(projectId, {
        language: activeProject?.language,
        font_size: fontSize,
        font_name: fontName,
        highlight_words: highlight,
      })
      setContent(result.srt)
      setData(await endpoints.subtitles(projectId))
      await refreshActive()
      toast(`${result.cues} subtitle cues generated`, 'success')
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function save() {
    setBusy('save')
    try {
      const result = await endpoints.saveSubtitles(projectId, content)
      setDirty(false)
      toast(`Saved ${result.cues} cues — the renderer will burn this version`, 'success')
      setData(await endpoints.subtitles(projectId))
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading subtitles…" />

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 09"
        title="Subtitle studio"
        subtitle="Cue timing comes from the measured narration audio. Devanagari renders correctly because the burn-in uses an explicit Noto font."
        actions={
          <>
            <Button onClick={generate} loading={busy === 'generate'} icon={<Sparkles size={15} />}>
              {data?.exists ? 'Regenerate' : 'Generate subtitles'}
            </Button>
            <Button variant="primary" onClick={save} loading={busy === 'save'} disabled={!dirty} icon={<Save size={15} />}>
              Save edits
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {!data?.exists && (
        <EmptyState
          icon={<Captions size={26} />}
          title="No subtitles yet"
          description="Generate subtitles after the narration exists so the timing matches the voice track exactly."
          action={
            <Button variant="primary" onClick={generate} loading={busy === 'generate'}>
              Generate subtitles
            </Button>
          }
        />
      )}

      {data?.exists && (
        <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="good">{data.cues?.length ?? 0} cues</Badge>
                <Badge>{data.language === 'hi' ? 'हिन्दी' : 'English'}</Badge>
                {dirty && <Badge tone="warn">unsaved</Badge>}
              </div>
              <div className="flex gap-2">
                <a className="btn-ghost !px-3 !py-1.5 !text-[11px]" href={`/api/subtitles/${projectId}/export?fmt=srt`}>
                  <Download size={12} /> SRT
                </a>
                <a className="btn-ghost !px-3 !py-1.5 !text-[11px]" href={`/api/subtitles/${projectId}/export?fmt=vtt`}>
                  <Download size={12} /> VTT
                </a>
              </div>
            </div>
            <Textarea
              value={content}
              onChange={(event) => {
                setContent(event.target.value)
                setDirty(true)
              }}
              rows={22}
              spellCheck={false}
              className="min-h-[420px] font-mono text-[12px] leading-[1.7]"
            />
            <p className="mt-2 text-[11px] text-slate-500">
              Timings are relative to the narration. When an intro card is enabled the renderer
              shifts every cue automatically.
            </p>
          </Card>

          <div className="space-y-4">
            <Card>
              <SectionTitle title="Burn-in style" hint="Used for the next render" />
              <Field label="Font family">
                <Select
                  value={fontName}
                  onChange={(event) => setFontName(event.target.value)}
                  options={[
                    { value: 'Noto Sans Devanagari', label: 'Noto Sans Devanagari (Hindi + Latin)' },
                    { value: 'Noto Sans', label: 'Noto Sans (Latin)' },
                    { value: 'Noto Serif Display', label: 'Noto Serif Display' },
                  ]}
                />
              </Field>
              <Field label="Font size" className="mt-3">
                <Input
                  type="number"
                  min={16}
                  max={96}
                  value={fontSize}
                  onChange={(event) => setFontSize(Number(event.target.value))}
                />
              </Field>
              <div className="mt-3">
                <Toggle
                  label="Highlight caption colour"
                  hint="Tints captions with the accent colour"
                  checked={highlight}
                  onChange={setHighlight}
                />
              </div>
              <Button className="mt-3 w-full" onClick={generate} loading={busy === 'generate'}>
                Rebuild with this style
              </Button>
            </Card>

            <Card>
              <SectionTitle title="Cue preview" hint="First 8 cues" />
              <div className="space-y-1.5">
                {(data.cues ?? []).slice(0, 8).map((cue: any) => (
                  <div key={cue.index} className="flex gap-2 text-[11px]">
                    <span className="w-14 shrink-0 text-gold-400/80">{fmtClock(cue.start)}</span>
                    <span className="min-w-0 flex-1 text-slate-400">{cue.text}</span>
                  </div>
                ))}
              </div>
            </Card>

            <Button variant="primary" className="w-full" onClick={() => navigate('/editor')}>
              Continue to render
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function SubtitlesPage() {
  return <ProjectGate>{(projectId) => <SubtitlesBody projectId={projectId} />}</ProjectGate>
}
