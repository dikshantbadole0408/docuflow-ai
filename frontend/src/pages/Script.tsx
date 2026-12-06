import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Download,
  FileText,
  Layers,
  Maximize2,
  Minimize2,
  RefreshCw,
  Save,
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
  Field,
  PageHeader,
  SectionTitle,
  Spinner,
  Textarea,
} from '../components/ui'
import { fmtDuration } from '../lib/format'

function ScriptBody({ projectId }: { projectId: number }) {
  const { toast, errorText, refreshActive, activeProject } = useApp()
  const [script, setScript] = useState<any>(null)
  const [content, setContent] = useState('')
  const [dirty, setDirty] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [sceneNo, setSceneNo] = useState(1)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const load = async () => {
    try {
      const data = await endpoints.script(projectId)
      setScript(data.script)
      setContent(data.script?.content ?? '')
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

  async function generate(regenerate: boolean) {
    if (dirty && !window.confirm('Regenerating replaces the current script. Continue?')) return
    setBusy('generate')
    setError('')
    try {
      const result = await endpoints.generateScript(projectId, regenerate, true)
      setScript(result.script)
      setContent(result.script?.content ?? '')
      setDirty(false)
      await refreshActive()
      toast(
        `${regenerate ? 'Regenerated' : 'Loaded'} script · provider ${result.provider}`,
        'success',
      )
    } catch (generateError) {
      setError(errorText(generateError))
    } finally {
      setBusy(null)
    }
  }

  async function save() {
    setBusy('save')
    try {
      const result = await endpoints.saveScript(projectId, content)
      setScript(result.script)
      setDirty(false)
      toast('Script saved', 'success')
    } catch (saveError) {
      setError(errorText(saveError))
    } finally {
      setBusy(null)
    }
  }

  async function rewrite(instruction: string) {
    setBusy(instruction)
    try {
      const result = await endpoints.rewriteScriptScene(projectId, sceneNo, instruction)
      setContent(result.content)
      setScript((current: any) => ({ ...current, content: result.content }))
      setDirty(false)
      toast(`Scene ${sceneNo} ${instruction}d`, 'success')
    } catch (rewriteError) {
      setError(errorText(rewriteError))
    } finally {
      setBusy(null)
    }
  }

  async function planScenes() {
    if (dirty) {
      toast('Save your edits first', 'error')
      return
    }
    setBusy('scenes')
    setError('')
    try {
      const result = await endpoints.generateScenes(projectId)
      toast(`${result.count} scenes planned`, 'success')
      navigate('/scenes')
    } catch (sceneError) {
      setError(errorText(sceneError))
    } finally {
      setBusy(null)
    }
  }

  if (loading) return <Spinner label="Loading script…" />

  const words = content.trim() ? content.trim().split(/\s+/).length : 0
  const scenes = (content.match(/^\[SCENE\s+\d+\]/gm) || []).length

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Module 04"
        title="Script studio"
        subtitle="Scene-by-scene narration, timed to your target duration. Edit freely — nothing overwrites your text automatically."
        actions={
          <>
            <Button onClick={() => generate(false)} loading={busy === 'generate'} icon={<RefreshCw size={15} />}>
              Reload
            </Button>
            <Button
              variant="primary"
              onClick={() => generate(true)}
              loading={busy === 'generate'}
              icon={<Wand2 size={15} />}
            >
              {script ? 'Regenerate' : 'Generate script'}
            </Button>
          </>
        }
      />

      {error && <ErrorNote>{error}</ErrorNote>}

      {!script && (
        <EmptyState
          icon={<FileText size={26} />}
          title="No script yet"
          description="Generate a script from your research. DocuFlow budgets the word count against the requested duration and splits it into scenes."
          action={
            <Button variant="primary" onClick={() => generate(true)} loading={busy === 'generate'}>
              Generate script
            </Button>
          }
        />
      )}

      {script && (
        <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
          <Card className="flex flex-col">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="gold">{scenes} scenes</Badge>
                <Badge>{words} words</Badge>
                <Badge>{fmtDuration((words / (activeProject?.language === 'hi' ? 128 : 142)) * 60)}</Badge>
                <Badge tone="info">provider: {script.provider}</Badge>
                {dirty && <Badge tone="warn">unsaved changes</Badge>}
              </div>
              <div className="flex gap-2">
                <Button
                  onClick={save}
                  loading={busy === 'save'}
                  disabled={!dirty}
                  icon={<Save size={15} />}
                >
                  Save
                </Button>
              </div>
            </div>
            <Textarea
              value={content}
              onChange={(event) => {
                setContent(event.target.value)
                setDirty(true)
              }}
              rows={28}
              spellCheck={false}
              className="min-h-[540px] flex-1 font-mono text-[12.5px] leading-[1.75]"
            />
            <p className="mt-2 text-[11px] text-slate-500">
              Scene blocks use the format <code className="text-slate-400">[SCENE n] Title</code>{' '}
              followed by the narration. The scene planner reads exactly this format.
            </p>
          </Card>

          <div className="space-y-4">
            <Card>
              <SectionTitle title="Rewrite a scene" hint="Works on the saved script text" />
              <Field label="Scene number">
                <input
                  type="number"
                  min={1}
                  max={scenes || 1}
                  value={sceneNo}
                  onChange={(event) => setSceneNo(Number(event.target.value))}
                  className="input"
                />
              </Field>
              <div className="mt-3 grid gap-2">
                <Button onClick={() => rewrite('rewrite')} loading={busy === 'rewrite'} icon={<RefreshCw size={14} />}>
                  Rewrite scene
                </Button>
                <Button onClick={() => rewrite('expand')} loading={busy === 'expand'} icon={<Maximize2 size={14} />}>
                  Expand scene
                </Button>
                <Button onClick={() => rewrite('shorten')} loading={busy === 'shorten'} icon={<Minimize2 size={14} />}>
                  Shorten scene
                </Button>
              </div>
            </Card>

            <Card>
              <SectionTitle title="Export" hint="TXT for editing, DOCX for review" />
              <div className="grid gap-2">
                <a className="btn-ghost" href={`/api/scripts/${projectId}/export?fmt=txt`}>
                  <Download size={14} /> Export TXT
                </a>
                <a className="btn-ghost" href={`/api/scripts/${projectId}/export?fmt=docx`}>
                  <Download size={14} /> Export DOCX
                </a>
              </div>
            </Card>

            <Card>
              <SectionTitle title="Next step" hint="Turn the script into an editable timeline" />
              <Button
                variant="primary"
                className="w-full"
                onClick={planScenes}
                loading={busy === 'scenes'}
                icon={<Layers size={15} />}
              >
                Plan scenes
              </Button>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                Regenerating the scene plan replaces existing scenes, including any generated audio
                for them.
              </p>
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}

export default function Script() {
  return <ProjectGate>{(projectId) => <ScriptBody projectId={projectId} />}</ProjectGate>
}
