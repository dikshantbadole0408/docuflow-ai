import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Clapperboard, Search, Sparkles } from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import {
  Button,
  Card,
  ErrorNote,
  Field,
  Input,
  PageHeader,
  Select,
  Textarea,
} from '../components/ui'

const CATEGORY_HINTS: Record<string, string> = {
  'Ancient History': 'Lost cities, empires, archaeological finds',
  'Indian History': 'Dynasties, freedom movement, regional kingdoms',
  'World History': 'Wars, revolutions, treaties, turning points',
  Science: 'Discoveries, experiments, scientific debates',
  Technology: 'Inventions, infrastructure, digital history',
  Mystery: 'Unsolved cases, disappearances, disputed evidence',
  Biography: 'Life stories, decisions, private archives',
  'Crime History': 'Investigations, trials, forensics',
  Geography: 'Landscapes, rivers, borders, migration',
  Space: 'Missions, astronomy, exploration',
  Mythology: 'Epics, belief systems, comparative myth',
  Educational: 'Explainers, concepts, how things work',
  Custom: 'Anything else you want to document',
}

export default function NewProject() {
  const { options, settings, toast, refreshProjects, selectProject, errorText } = useApp()
  const navigate = useNavigate()
  const [step, setStep] = useState(0)
  const [busy, setBusy] = useState<'create' | 'research' | null>(null)
  const [error, setError] = useState('')

  const [form, setForm] = useState({
    title: '',
    topic: '',
    language: settings.default_language || 'en',
    duration_minutes: 5,
    category: 'Ancient History',
    target_audience: 'curious adults',
    tone: 'Deep documentary',
    narration_style: 'Deep documentary',
    script_complexity: 'standard',
    visual_style: 'cinematic',
    aspect_ratio: settings.default_aspect_ratio || '16:9',
    resolution: settings.default_resolution || '720p',
    voice: '',
  })

  const update = (key: string, value: any) => setForm((current) => ({ ...current, [key]: value }))

  const categories = (options.categories ?? []).map((c: string) => ({ value: c, label: c }))
  const styles = (options.narration_styles ?? []).map((s: string) => ({ value: s, label: s }))
  const durations = (options.durations ?? [5, 10, 15, 20, 30]).map((d: number) => ({
    value: d,
    label: `${d} minutes`,
  }))
  const voices = (options.voices?.[form.language === 'hi' ? 'hi' : 'en'] ?? []).map((v: any) => ({
    value: v.id,
    label: v.label,
  }))

  const canContinue = form.title.trim().length >= 2 && form.topic.trim().length >= 3

  async function create(runResearch: boolean) {
    if (!canContinue) return
    setBusy(runResearch ? 'research' : 'create')
    setError('')
    try {
      const project = await endpoints.createProject({ ...form, voice: form.voice || null })
      selectProject(project.id)
      await refreshProjects()
      if (runResearch) {
        try {
          await endpoints.generateResearch(project.id, true)
        } catch (researchError) {
          toast(`Project created, but research failed: ${errorText(researchError)}`, 'error')
          navigate('/research')
          return
        }
        toast('Project created and research collected', 'success')
      } else {
        toast('Project created', 'success')
      }
      navigate(runResearch ? '/research' : '/script')
    } catch (createError) {
      setError(errorText(createError))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader
        eyebrow="New production"
        title="Create a documentary"
        subtitle="Set the brief once. Every studio module uses it — length, language, tone and output format."
      />

      <div className="mb-5 flex items-center gap-2">
        {['Brief', 'Production settings', 'Narration & output'].map((label, index) => (
          <button
            key={label}
            onClick={() => setStep(index)}
            className={`flex flex-1 items-center gap-2 rounded-xl border px-3 py-2 text-left text-[12px] transition ${
              step === index
                ? 'border-gold-400/40 bg-gold-400/[0.07] text-gold-200'
                : 'border-white/[0.07] bg-white/[0.015] text-slate-500 hover:text-slate-300'
            }`}
          >
            <span
              className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-semibold ${
                step === index ? 'bg-gold-400 text-ink-950' : 'bg-white/10 text-slate-400'
              }`}
            >
              {index + 1}
            </span>
            {label}
          </button>
        ))}
      </div>

      <Card className="space-y-5">
        {step === 0 && (
          <>
            <Field label="Documentary title" hint="Shown on the intro card and the YouTube upload.">
              <Input
                value={form.title}
                onChange={(event) => update('title', event.target.value)}
                placeholder="The Lost City of Mohenjo Daro"
                maxLength={160}
              />
            </Field>
            <Field
              label="Topic / subject"
              hint="Be specific: the research engine searches for this exact phrase."
            >
              <Textarea
                rows={3}
                value={form.topic}
                onChange={(event) => update('topic', event.target.value)}
                placeholder="Mohenjo Daro and the Indus Valley Civilisation"
              />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Category" hint={CATEGORY_HINTS[form.category]}>
                <Select
                  value={form.category}
                  onChange={(event) => update('category', event.target.value)}
                  options={categories}
                />
              </Field>
              <Field label="Target audience">
                <Input
                  value={form.target_audience}
                  onChange={(event) => update('target_audience', event.target.value)}
                  placeholder="curious adults"
                />
              </Field>
            </div>
          </>
        )}

        {step === 1 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Language">
                <Select
                  value={form.language}
                  onChange={(event) => update('language', event.target.value)}
                  options={(options.languages ?? []).map((l: any) => ({
                    value: l.code,
                    label: l.label,
                  }))}
                />
              </Field>
              <Field label="Duration">
                <Select
                  value={form.duration_minutes}
                  onChange={(event) => update('duration_minutes', Number(event.target.value))}
                  options={durations}
                />
              </Field>
              <Field label="Documentary tone">
                <Input value={form.tone} onChange={(event) => update('tone', event.target.value)} />
              </Field>
              <Field label="Script complexity">
                <Select
                  value={form.script_complexity}
                  onChange={(event) => update('script_complexity', event.target.value)}
                  options={[
                    { value: 'simple', label: 'Simple — broad audience' },
                    { value: 'standard', label: 'Standard — balanced' },
                    { value: 'detailed', label: 'Detailed — dense, source heavy' },
                  ]}
                />
              </Field>
              <Field label="Visual style">
                <Select
                  value={form.visual_style}
                  onChange={(event) => update('visual_style', event.target.value)}
                  options={[
                    { value: 'cinematic', label: 'Cinematic' },
                    { value: 'archival', label: 'Archival / documentary' },
                    { value: 'dark and moody', label: 'Dark and moody' },
                    { value: 'warm and nostalgic', label: 'Warm and nostalgic' },
                  ]}
                />
              </Field>
              <Field label="Aspect ratio">
                <Select
                  value={form.aspect_ratio}
                  onChange={(event) => update('aspect_ratio', event.target.value)}
                  options={(options.aspect_ratios ?? ['16:9']).map((a: string) => ({
                    value: a,
                    label: a === '16:9' ? '16:9 — YouTube landscape' : a === '9:16' ? '9:16 — Shorts' : '1:1 — Square',
                  }))}
                />
              </Field>
            </div>
            <p className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-3 text-[12px] leading-relaxed text-slate-500">
              Script length is budgeted automatically: English ≈ 142 words per minute, Hindi ≈ 128.
              Scene count is derived from the target duration so the final render lands close to
              {` ${form.duration_minutes}`} minutes.
            </p>
          </>
        )}

        {step === 2 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Narration style">
                <Select
                  value={form.narration_style}
                  onChange={(event) => update('narration_style', event.target.value)}
                  options={styles}
                />
              </Field>
              <Field label="Narration voice" hint="Only voices the configured engine actually provides.">
                <Select
                  value={form.voice}
                  onChange={(event) => update('voice', event.target.value)}
                  options={[{ value: '', label: 'Automatic (recommended)' }, ...voices]}
                />
              </Field>
              <Field label="Output resolution">
                <Select
                  value={form.resolution}
                  onChange={(event) => update('resolution', event.target.value)}
                  options={(options.resolutions ?? ['720p']).map((r: string) => ({
                    value: r,
                    label: r === '720p' ? '720p — recommended for 8 GB RAM' : r,
                  }))}
                />
              </Field>
            </div>

            <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4">
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                Review
              </div>
              <dl className="grid gap-1.5 text-[13px] sm:grid-cols-2">
                {[
                  ['Title', form.title || '—'],
                  ['Topic', form.topic || '—'],
                  ['Category', form.category],
                  ['Language', form.language === 'hi' ? 'Hindi' : 'English'],
                  ['Duration', `${form.duration_minutes} min`],
                  ['Style', form.narration_style],
                  ['Output', `${form.resolution} · ${form.aspect_ratio}`],
                  ['Voice', form.voice || 'Automatic'],
                ].map(([label, value]) => (
                  <div key={label} className="flex gap-2">
                    <dt className="w-24 shrink-0 text-slate-500">{label}</dt>
                    <dd className="min-w-0 truncate text-slate-200">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </>
        )}

        {error && <ErrorNote>{error}</ErrorNote>}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-4">
          <Button
            onClick={() => setStep((current) => Math.max(0, current - 1))}
            disabled={step === 0}
            icon={<ArrowLeft size={15} />}
          >
            Back
          </Button>
          <div className="flex flex-wrap gap-2">
            {step < 2 ? (
              <Button
                variant="primary"
                disabled={!canContinue}
                onClick={() => setStep((current) => current + 1)}
                icon={<ArrowRight size={15} />}
              >
                Continue
              </Button>
            ) : (
              <>
                <Button
                  onClick={() => create(false)}
                  loading={busy === 'create'}
                  icon={<Clapperboard size={15} />}
                >
                  Create only
                </Button>
                <Button
                  variant="primary"
                  onClick={() => create(true)}
                  loading={busy === 'research'}
                  icon={<Search size={15} />}
                >
                  Create & research
                </Button>
              </>
            )}
          </div>
        </div>
      </Card>

      <div className="mt-4 flex items-start gap-2 rounded-xl border border-gold-400/20 bg-gold-400/[0.05] px-4 py-3 text-[12px] leading-relaxed text-gold-200/80">
        <Sparkles size={14} className="mt-0.5 shrink-0" />
        <span>
          Free by default: research uses Wikipedia/Wikimedia, narration uses Edge TTS, music is
          synthesised locally and rendering runs on your own CPU with FFmpeg. No paid API is
          required anywhere in this flow.
        </span>
      </div>
    </div>
  )
}
