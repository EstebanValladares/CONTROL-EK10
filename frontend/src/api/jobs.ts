const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface JobStatus {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: number
  message: string
  result: Record<string, unknown> | null
  error: string | null
  updated_at: string
}

export async function createJob(taskType: string, payload: Record<string, unknown>) {
  const res = await fetch(`${API_BASE}/jobs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_type: taskType, payload }),
  })
  if (!res.ok) {
    throw new Error(`Error al crear tarea: ${res.status}`)
  }
  return (await res.json()) as { job_id: string; status: string; cached: boolean }
}

export function subscribeJobProgress(
  jobId: string,
  onUpdate: (data: JobStatus) => void,
  onError?: (err: Event) => void,
): EventSource {
  const source = new EventSource(`${API_BASE}/jobs/${jobId}/stream`)
  source.onmessage = (event) => {
    const parsed = JSON.parse(event.data) as JobStatus
    onUpdate(parsed)
    if (parsed.status === 'done' || parsed.status === 'error') {
      source.close()
    }
  }
  source.onerror = (err) => {
    onError?.(err)
    source.close()
  }
  return source
}
