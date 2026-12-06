/** Thin typed fetch wrapper around the DocuFlow AI backend. */

export class ApiError extends Error {
  status: number
  detail: string
  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers:
      init?.body instanceof FormData
        ? undefined
        : { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })

  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') detail = data.detail
      else if (Array.isArray(data?.detail)) {
        detail = data.detail
          .map((d: any) => `${(d.loc || []).slice(-1)[0] ?? 'field'}: ${d.msg}`)
          .join(', ')
      }
    } catch {
      /* keep default */
    }
    throw new ApiError(response.status, detail)
  }

  if (response.status === 204) return undefined as T
  const text = await response.text()
  return (text ? JSON.parse(text) : undefined) as T
}

const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  })
  const query = search.toString()
  return query ? `?${query}` : ''
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'PUT', body: body === undefined ? undefined : JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
  upload: <T>(path: string, form: FormData) => request<T>(path, { method: 'POST', body: form }),
}

// ---------------------------------------------------------------------------
// Domain wrappers (keeps pages short and consistent)
// ---------------------------------------------------------------------------
export const endpoints = {
  dashboard: () => api.get<any>('/api/dashboard'),
  projects: (search?: string) => api.get<any>(`/api/projects${qs({ search })}`),
  project: (id: number) => api.get<any>(`/api/projects/${id}`),
  overview: (id: number) => api.get<any>(`/api/projects/${id}/overview`),
  createProject: (body: any) => api.post<any>('/api/projects', body),
  updateProject: (id: number, body: any) => api.put<any>(`/api/projects/${id}`, body),
  deleteProject: (id: number) => api.del<any>(`/api/projects/${id}`),
  duplicateProject: (id: number) => api.post<any>(`/api/projects/${id}/duplicate`, {}),
  activity: (id: number) => api.get<any[]>(`/api/projects/${id}/activity`),

  research: (id: number) => api.get<any>(`/api/research/${id}`),
  generateResearch: (id: number, refresh: boolean) =>
    api.post<any>(`/api/research/generate${qs({ project_id: id })}`, { refresh }),

  script: (id: number) => api.get<any>(`/api/scripts/${id}`),
  generateScript: (id: number, regenerate = true, useLlm = true) =>
    api.post<any>(`/api/scripts/generate${qs({ project_id: id })}`, { regenerate, use_llm: useLlm }),
  saveScript: (id: number, content: string) => api.put<any>(`/api/scripts/${id}`, { content }),
  rewriteScriptScene: (id: number, sceneNo: number, instruction: string) =>
    api.post<any>(`/api/scripts/${id}/rewrite-scene${qs({ scene_no: sceneNo })}`, { instruction }),

  scenes: (id: number) => api.get<any>(`/api/scenes/${id}`),
  generateScenes: (id: number) => api.post<any>(`/api/scenes/generate${qs({ project_id: id })}`),
  addScene: (id: number, body: any) => api.post<any>(`/api/scenes${qs({ project_id: id })}`, body),
  updateScene: (sceneId: number, body: any) => api.put<any>(`/api/scenes/${sceneId}`, body),
  deleteScene: (sceneId: number) => api.del<any>(`/api/scenes/${sceneId}`),
  reorderScenes: (id: number, sceneIds: number[]) =>
    api.post<any>(`/api/scenes/reorder${qs({ project_id: id })}`, { scene_ids: sceneIds }),
  rewriteScene: (sceneId: number, instruction: string) =>
    api.post<any>(`/api/scenes/${sceneId}/rewrite`, { instruction }),

  voiceStatus: () => api.get<any>('/api/voice/status'),
  voices: (language: string) => api.get<any>(`/api/voice/voices${qs({ language })}`),
  voicePreview: (body: { text: string; language: string; voice?: string; speed?: number }) =>
    api.post<any>('/api/voice/preview', body),
  generateVoice: (id: number, sceneIds?: number[], force = false) =>
    api.post<any>(`/api/voice/generate${qs({ project_id: id })}`, {
      scene_ids: sceneIds ?? null,
      force,
    }),
  voiceSummary: (id: number) => api.get<any>(`/api/voice/${id}`),
  clearSceneAudio: (sceneId: number) => api.del<any>(`/api/voice/scene/${sceneId}`),
  pacingReport: (id: number) => api.get<any>(`/api/voice/${id}/pacing`),
  syncPacing: (id: number, sceneIds?: number[]) =>
    api.post<any>(`/api/voice/${id}/pacing`, {
      scene_ids: sceneIds ?? null,
      rebuild_subtitles: true,
    }),
  setSceneSpeed: (sceneId: number, speed: number) =>
    api.put<any>(`/api/voice/scene/${sceneId}/speed`, { speed, apply: true }),
  waveform: (sceneId: number) => api.get<any>(`/api/voice/scene/${sceneId}/waveform`),

  visuals: (id: number) => api.get<any>(`/api/media/visuals/${id}`),
  generateVisuals: (id: number, strategy: string, force = false) =>
    api.post<any>(`/api/media/visuals${qs({ project_id: id })}`, { strategy, force }),
  uploadSceneImage: (projectId: number, sceneId: number, file: File) => {
    const form = new FormData()
    form.append('project_id', String(projectId))
    form.append('scene_id', String(sceneId))
    form.append('file', file)
    return api.upload<any>('/api/media/scene-image', form)
  },
  musicLibrary: () => api.get<any>('/api/media/music/library'),
  prepareMusic: (id: number, mood?: string) =>
    api.post<any>(`/api/media/music${qs({ project_id: id })}`, { mood: mood ?? null }),
  projectMusic: (id: number) => api.get<any[]>(`/api/media/music/${id}`),

  shots: (id: number) => api.get<any>(`/api/media/shots/${id}`),
  setSceneLook: (sceneId: number, body: any) =>
    api.put<any>(`/api/media/scene/${sceneId}/look`, body),

  animationStatus: () => api.get<any>('/api/animation/status'),
  animationProject: (id: number) => api.get<any>(`/api/animation/project/${id}`),
  renderSceneAnimation: (sceneId: number, body: any) =>
    api.post<any>(`/api/animation/scene/${sceneId}`, body),
  renderProjectAnimation: (id: number, body: any) =>
    api.post<any>(`/api/animation/project/${id}`, body),
  animationJob: (jobId: number) => api.get<any>(`/api/animation/job/${jobId}`),
  clearSceneAnimation: (sceneId: number) => api.del<any>(`/api/animation/scene/${sceneId}`),
  voiceModels: () => api.get<any>('/api/voice/models'),

  timeline: (id: number) => api.get<any>(`/api/render/timeline/${id}`),
  retryRender: (jobId: number, sceneNo?: number) =>
    api.post<any>(`/api/render/${jobId}/retry`, { scene_no: sceneNo ?? null }),
  validateRender: (jobId: number) => api.get<any>(`/api/render/${jobId}/validate`),
  openRenderFolder: (jobId: number) =>
    api.post<any>(`/api/render/${jobId}/open-folder`, {}),

  automationRuns: (id: number) => api.get<any>(`/api/automation/project/${id}`),
  startAutomation: (id: number, body: any) =>
    api.post<any>(`/api/automation/start${qs({ project_id: id })}`, body),
  automationRun: (runId: number) => api.get<any>(`/api/automation/${runId}`),
  cancelAutomation: (runId: number) => api.post<any>(`/api/automation/${runId}/cancel`, {}),

  subtitles: (id: number) => api.get<any>(`/api/subtitles/${id}`),
  generateSubtitles: (id: number, body: any) =>
    api.post<any>(`/api/subtitles/generate${qs({ project_id: id })}`, body),
  saveSubtitles: (id: number, content: string) => api.put<any>(`/api/subtitles/${id}`, { content }),

  preflight: (id: number) => api.get<any>(`/api/render/preflight/${id}`),
  startRender: (id: number, options: any) =>
    api.post<any>(`/api/video/render${qs({ project_id: id })}`, options),
  renderStatus: (jobId: number) => api.get<any>(`/api/render/${jobId}/status`),
  projectRenderStatus: (id: number) => api.get<any>(`/api/render/status/${id}`),
  renderLog: (jobId: number) => api.get<any>(`/api/render/${jobId}/log`),
  exports: (id: number) => api.get<any[]>(`/api/exports/${id}`),

  thumbnail: (id: number) => api.get<any>(`/api/thumbnail/${id}`),
  generateThumbnail: (id: number, body: any) =>
    api.post<any>(`/api/thumbnail/generate${qs({ project_id: id })}`, body),

  seo: (id: number) => api.get<any>(`/api/seo/${id}`),
  generateSeo: (id: number) => api.post<any>(`/api/seo/generate${qs({ project_id: id })}`, { use_llm: true }),
  saveSeo: (id: number, body: any) => api.put<any>(`/api/seo/${id}`, body),

  youtubeStatus: () => api.get<any>('/api/youtube/status'),
  youtubeConnect: () => api.post<any>('/api/youtube/connect'),
  youtubeUpload: (id: number, body: any) =>
    api.post<any>(`/api/youtube/upload${qs({ project_id: id })}`, body),
  youtubeUploads: (id: number) => api.get<any[]>(`/api/youtube/uploads/${id}`),

  settings: () => api.get<any>('/api/settings'),
  options: () => api.get<any>('/api/settings/options'),
  saveSettings: (values: Record<string, unknown>) => api.put<any>('/api/settings', { values }),
  environment: () => api.get<any>('/api/settings/environment'),
  storage: () => api.get<any>('/api/settings/storage'),
  cleanup: (scope: string, confirm = false) =>
    api.post<any>('/api/settings/storage/cleanup', { scope, confirm }),
}


