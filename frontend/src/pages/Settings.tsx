import { useEffect, useState } from 'react'
import {
  Box,
  Brush,
  CheckCircle2,
  Cpu,
  Database,
  HardDrive,
  RefreshCw,
  Save,
  Trash2,
  Volume2,
  XCircle,
} from 'lucide-react'
import { endpoints } from '../lib/api'
import { useApp } from '../lib/store'
import {
  Badge,
  Button,
  Card,
  ErrorNote,
  Field,
  Input,
  PageHeader,
  Progress,
  SectionTitle,
  Select,
  Spinner,
  Toggle,
} from '../components/ui'
import { fmtBytes } from '../lib/format'

export default function Settings() {
  const { settings, refreshSettings, toast, errorText, theme, setTheme, options } = useApp()
  const [environment, setEnvironment] = useState<any>(null)
  const [storage, setStorage] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState<Record<string, any>>({})

  const load = async () => {
    try {
      const [env, usage] = await Promise.all([endpoints.environment(), endpoints.storage()])
      setEnvironment(env)
      setStorage(usage)
      setForm({ ...settings })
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
  }, [])

  useEffect(() => {
    if (!Object.keys(form).length && Object.keys(settings).length) setForm({ ...settings })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings])

  async function save() {
    setBusy('save')
    setError('')
    try {
      await endpoints.saveSettings({
        default_language: form.default_language,
        default_voice_en: form.default_voice_en,
        default_voice_hi: form.default_voice_hi,
        default_resolution: form.default_resolution,
        default_aspect_ratio: form.default_aspect_ratio,
        default_narration_style: form.default_narration_style,
        music_volume: Number(form.music_volume),
        temp_retention_hours: Number(form.temp_retention_hours),
        burn_subtitles: Boolean(form.burn_subtitles),
        add_intro_outro: Boolean(form.add_intro_outro),
        wikipedia_enabled: Boolean(form.wikipedia_enabled),
        use_wikimedia: Boolean(form.use_wikimedia),
        tts_provider: form.tts_provider,
        llm_provider: form.llm_provider,
        llm_base_url: form.llm_base_url,
        llm_model: form.llm_model,
      })
      await refreshSettings()
      toast('Settings saved', 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function cleanup(scope: string, confirm = false) {
    setBusy(scope)
    setError('')
    try {
      const result = await endpoints.cleanup(scope, confirm)
      setStorage(result.usage)
      toast(`Cleanup finished — ${fmtBytes((result.temp?.freed_bytes || 0) + (result.orphans?.freed_bytes || 0))} freed`, 'success')
    } catch (cleanupError) {
      setError(errorText(cleanupError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Reading environment…" />

  const voices = (options.voices ?? {}) as Record<string, any[]>
  const env = environment ?? {}

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 15"
        title="Settings"
        subtitle="Defaults for new projects, provider configuration and storage management. Nothing here requires a paid service."
        actions={
          <Button variant="primary" onClick={save} loading={busy === 'save'} icon={<Save size={15} />}>
            Save settings
          </Button>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle
            title="System status"
            hint="Checked live against the running backend"
            right={<Badge tone={env.ffmpeg_ready ? 'good' : 'bad'}>{env.ffmpeg_ready ? 'render ready' : 'ffmpeg missing'}</Badge>}
          />
          <div className="space-y-2 text-[12px]">
            {[
              ['Python', env.python],
              ['Platform', env.platform],
              ['FFmpeg', env.ffmpeg_version || 'not found'],
              ['FFmpeg path', env.ffmpeg_path || '—'],
              ['Storage folder', env.storage_dir],
              ['Hindi font', env.fonts?.hindi || 'missing'],
              ['TTS provider', `${env.tts?.provider} — ${env.tts?.detail}`],
              ['Piper models', env.tts?.piper?.models?.length
                ? `${env.tts.piper.models.length} model(s) in ${env.tts.piper.models_dir}`
                : `none found (${env.tts?.piper?.models_dir || 'storage/models/piper'})`],
              ['Blender', env.blender?.installed
                ? `${env.blender.version || 'installed'} — ${env.blender.path}`
                : env.blender?.error || 'not installed'],
              ['LLM provider', `${env.llm?.provider} — ${env.llm?.detail}`],
              ['YouTube', env.youtube?.connected ? 'connected' : env.youtube?.configured ? 'configured' : 'not configured'],
            ].map(([label, value]) => (
              <div key={label} className="flex gap-2">
                <span className="w-28 shrink-0 text-slate-500">{label}</span>
                <span className="min-w-0 flex-1 break-words text-slate-300">{value}</span>
              </div>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Badge tone={env.fonts?.hindi_ready ? 'good' : 'bad'}>
              {env.fonts?.hindi_ready ? <CheckCircle2 size={10} /> : <XCircle size={10} />} Devanagari
            </Badge>
            <Badge tone={env.tts?.available ? 'good' : 'warn'}>
              <Volume2 size={10} /> {env.tts?.provider}
            </Badge>
            <Badge tone={env.blender?.installed ? 'good' : 'neutral'}>
              <Box size={10} /> Blender {env.blender?.installed ? 'ready' : 'not found'}
            </Badge>
            <Badge tone={env.llm?.enabled ? 'info' : 'neutral'}>
              <Cpu size={10} /> LLM {env.llm?.enabled ? 'enabled' : 'off'}
            </Badge>
          </div>
        </Card>

        <Card>
          <SectionTitle title="Storage" hint={storage?.storage_dir} />
          <div className="space-y-2">
            {Object.entries(storage?.folders ?? {}).map(([name, info]: [string, any]) => {
              const pct = storage?.total_bytes ? (info.bytes / storage.total_bytes) * 100 : 0
              return (
                <div key={name}>
                  <div className="mb-1 flex justify-between text-[11px]">
                    <span className="capitalize text-slate-400">{name}</span>
                    <span className="text-slate-500">
                      {fmtBytes(info.bytes)} · {info.files} files
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.05]">
                    <div className="h-full rounded-full bg-gold-400/70" style={{ width: `${Math.max(2, pct)}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
          <div className="mt-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] text-slate-500">
            <div className="flex justify-between">
              <span className="flex items-center gap-1.5">
                <Database size={11} /> SQLite database
              </span>
              <span className="text-slate-300">{fmtBytes(storage?.database_bytes)}</span>
            </div>
            <div className="mt-1.5 flex justify-between">
              <span className="flex items-center gap-1.5">
                <HardDrive size={11} /> Disk free
              </span>
              <span className="text-slate-300">{fmtBytes(storage?.disk_free)}</span>
            </div>
            <Progress
              className="mt-2"
              value={storage ? (storage.total_bytes / Math.max(1, storage.disk_total)) * 100 : 0}
            />
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button onClick={() => cleanup('temp')} loading={busy === 'temp'} icon={<RefreshCw size={13} />}>
              Clear temp files
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                if (window.confirm('Remove generated files no project references? Final exports and active projects are kept.'))
                  cleanup('orphans', true)
              }}
              loading={busy === 'orphans'}
              icon={<Trash2 size={13} />}
            >
              Remove orphans
            </Button>
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle title="Project defaults" hint="Applied to new documentaries" />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Default language">
              <Select
                value={form.default_language ?? 'en'}
                onChange={(event) => setForm({ ...form, default_language: event.target.value })}
                options={[
                  { value: 'en', label: 'English' },
                  { value: 'hi', label: 'Hindi' },
                ]}
              />
            </Field>
            <Field label="Default resolution">
              <Select
                value={form.default_resolution ?? '720p'}
                onChange={(event) => setForm({ ...form, default_resolution: event.target.value })}
                options={['480p', '720p', '1080p'].map((r) => ({ value: r, label: r }))}
              />
            </Field>
            <Field label="Default aspect ratio">
              <Select
                value={form.default_aspect_ratio ?? '16:9'}
                onChange={(event) => setForm({ ...form, default_aspect_ratio: event.target.value })}
                options={['16:9', '9:16', '1:1'].map((a) => ({ value: a, label: a }))}
              />
            </Field>
            <Field label="Narration style">
              <Select
                value={form.default_narration_style ?? 'Deep documentary'}
                onChange={(event) => setForm({ ...form, default_narration_style: event.target.value })}
                options={(options.narration_styles ?? []).map((style: string) => ({
                  value: style,
                  label: style,
                }))}
              />
            </Field>
            <Field label="English voice">
              <Select
                value={form.default_voice_en ?? ''}
                onChange={(event) => setForm({ ...form, default_voice_en: event.target.value })}
                options={(voices.en ?? []).map((voice: any) => ({ value: voice.id, label: voice.label }))}
              />
            </Field>
            <Field label="Hindi voice">
              <Select
                value={form.default_voice_hi ?? ''}
                onChange={(event) => setForm({ ...form, default_voice_hi: event.target.value })}
                options={(voices.hi ?? []).map((voice: any) => ({ value: voice.id, label: voice.label }))}
              />
            </Field>
          </div>
        </Card>

        <Card>
          <SectionTitle title="Pipeline behaviour" hint="Rendering and research toggles" />
          <div className="space-y-2">
            <Toggle
              label="Burn subtitles into the video"
              checked={Boolean(form.burn_subtitles)}
              onChange={(value) => setForm({ ...form, burn_subtitles: value })}
            />
            <Toggle
              label="Add intro and outro cards"
              checked={Boolean(form.add_intro_outro)}
              onChange={(value) => setForm({ ...form, add_intro_outro: value })}
            />
            <Toggle
              label="Use Wikipedia for research"
              hint="Real, citable references; needs internet"
              checked={Boolean(form.wikipedia_enabled)}
              onChange={(value) => setForm({ ...form, wikipedia_enabled: value })}
            />
            <Toggle
              label="Use Wikimedia Commons for stock visuals"
              checked={Boolean(form.use_wikimedia)}
              onChange={(value) => setForm({ ...form, use_wikimedia: value })}
            />
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Field label="Music volume">
              <Input
                type="number"
                step="0.01"
                min={0}
                max={0.5}
                value={form.music_volume ?? 0.1}
                onChange={(event) => setForm({ ...form, music_volume: event.target.value })}
              />
            </Field>
            <Field label="Temp retention (hours)">
              <Input
                type="number"
                min={1}
                max={720}
                value={form.temp_retention_hours ?? 48}
                onChange={(event) => setForm({ ...form, temp_retention_hours: event.target.value })}
              />
            </Field>
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle title="Providers" hint="All optional — the deterministic engines work without them" />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="TTS provider">
              <Select
                value={form.tts_provider ?? 'edge'}
                onChange={(event) => setForm({ ...form, tts_provider: event.target.value })}
                options={[
                  { value: 'edge', label: 'Edge TTS (online, best quality)' },
                  { value: 'piper', label: 'Piper (offline neural, needs models)' },
                  { value: 'espeak', label: 'eSpeak NG (offline, robotic)' },
                  { value: 'silent', label: 'Silent (safety mode)' },
                ]}
              />
            </Field>
            <Field label="LLM provider">
              <Select
                value={form.llm_provider ?? 'none'}
                onChange={(event) => setForm({ ...form, llm_provider: event.target.value })}
                options={[
                  { value: 'none', label: 'None — built-in writer' },
                  { value: 'ollama', label: 'Ollama (local)' },
                  { value: 'openai', label: 'OpenAI-compatible endpoint' },
                ]}
              />
            </Field>
            <Field label="LLM base URL">
              <Input
                value={form.llm_base_url ?? ''}
                onChange={(event) => setForm({ ...form, llm_base_url: event.target.value })}
                placeholder="http://127.0.0.1:11434/v1"
              />
            </Field>
            <Field label="LLM model">
              <Input
                value={form.llm_model ?? ''}
                onChange={(event) => setForm({ ...form, llm_model: event.target.value })}
                placeholder="llama3.2"
              />
            </Field>
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
            API keys are never stored in the database. Put <code>DOCUFLOW_LLM_API_KEY</code> in{' '}
            <code>.env</code> instead.
          </p>
        </Card>

        <Card>
          <SectionTitle title="Appearance" hint="Dark is the studio default" />
          <div className="flex gap-2">
            <Button
              variant={theme === 'dark' ? 'primary' : 'ghost'}
              onClick={() => setTheme('dark')}
              icon={<Brush size={14} />}
            >
              Dark studio
            </Button>
            <Button
              variant={theme === 'light' ? 'primary' : 'ghost'}
              onClick={() => setTheme('light')}
              icon={<Brush size={14} />}
            >
              Light
            </Button>
          </div>
          <div className="mt-4 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-[11px] leading-relaxed text-slate-500">
            <div className="mb-1 font-semibold text-slate-400">Storage locations</div>
            Media, exports and the database live under{' '}
            <code className="text-slate-300">{env.storage_dir}</code>. On Windows the app defaults
            to <code>D:/DocuFlowAI/storage</code> when a D: drive exists, so large renders never
            touch the system drive. Override with <code>DOCUFLOW_STORAGE_DIR</code> in{' '}
            <code>.env</code>, then restart the backend.
          </div>
        </Card>
      </div>
    </div>
  )
}
