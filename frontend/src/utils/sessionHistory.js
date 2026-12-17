/**
 * Session-scoped generation history persistence helper.
 *
 * IMPORTANT: The PolyGen backend uses in-memory job storage; jobs expire if the
 * backend server restarts. This module stores recent job snapshots strictly in
 * browser sessionStorage for the active client session only.
 */

const SESSION_HISTORY_KEY = 'polygen_session_generation_history'
const MAX_SESSION_JOBS = 25

export function formatDurationMs(durationMs) {
  if (typeof durationMs !== 'number' || !Number.isFinite(durationMs) || durationMs < 0) {
    return null
  }
  if (durationMs < 1000) {
    return `${Math.round(durationMs)}ms`
  }
  const seconds = durationMs / 1000
  if (seconds < 60) {
    return `${seconds.toFixed(1)}s`
  }
  const mins = Math.floor(seconds / 60)
  const remSecs = Math.round(seconds % 60)
  return `${mins}m ${remSecs}s`
}

export function formatFileSize(bytes) {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes <= 0) {
    return null
  }
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function computeGenerationDurationMs(createdAt, updatedAt, status) {
  if (String(status || '').toLowerCase() !== 'completed') return null
  if (!createdAt || !updatedAt) return null
  const start = new Date(createdAt).getTime()
  const end = new Date(updatedAt).getTime()
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) return null
  return end - start
}

export function deriveModelAvailability(job) {
  if (!job) return 'Unavailable'
  const status = String(job.status || '').toLowerCase()
  if (job.expired || job.jobMissing) return 'Expired / Missing (404)'
  if (status === 'completed') {
    if (job.model_url_error) return 'URL Unavailable'
    return job.resolved_model_url || job.model_url ? 'Available in Session' : 'URL Unavailable'
  }
  if (status === 'processing') return 'Generating…'
  if (status === 'pending') return 'Queued'
  if (status === 'failed') return 'Unavailable (Failed)'
  return 'Unavailable'
}

export function readSessionJobs() {
  try {
    const raw = sessionStorage.getItem(SESSION_HISTORY_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function writeSessionJobs(jobs) {
  try {
    sessionStorage.setItem(
      SESSION_HISTORY_KEY,
      JSON.stringify((jobs || []).slice(0, MAX_SESSION_JOBS))
    )
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

export function upsertSessionJobRecord(job) {
  if (!job || !job.job_id) return readSessionJobs()
  const existing = readSessionJobs()
  const prev = existing.find((item) => item.job_id === job.job_id)

  const createdAt = job.created_at || prev?.created_at || new Date().toISOString()
  const updatedAt = job.updated_at || prev?.updated_at || createdAt
  const status = String(job.status || prev?.status || 'pending').toLowerCase()
  const durationMs =
    typeof job.generationDurationMs === 'number'
      ? job.generationDurationMs
      : computeGenerationDurationMs(createdAt, updatedAt, status) ?? prev?.generationDurationMs ?? null

  const normalizedRecord = {
    job_id: job.job_id,
    prompt: job.prompt || prev?.prompt || '',
    status,
    output_format: String(job.output_format || prev?.output_format || 'glb').toLowerCase(),
    created_at: createdAt,
    updated_at: updatedAt,
    model_url: job.model_url ?? prev?.model_url ?? null,
    resolved_model_url: job.resolved_model_url ?? prev?.resolved_model_url ?? null,
    model_url_error: job.model_url_error ?? null,
    error_message: job.error_message ?? prev?.error_message ?? null,
    expired: Boolean(job.expired || job.jobMissing),
    is_mock: Boolean(job.is_mock ?? prev?.is_mock),
    generationDurationMs: durationMs,
    modelAvailable:
      status === 'completed' &&
      !job.expired &&
      !job.jobMissing &&
      !job.model_url_error &&
      Boolean(job.resolved_model_url || job.model_url || prev?.resolved_model_url || prev?.model_url),
  }

  const next = [
    normalizedRecord,
    ...existing.filter((item) => item.job_id !== job.job_id),
  ].slice(0, MAX_SESSION_JOBS)

  writeSessionJobs(next)
  return next
}

export function markSessionJobExpiredRecord(jobId, errorMessage) {
  if (!jobId) return readSessionJobs()
  const existing = readSessionJobs()
  const next = existing.map((item) =>
    item.job_id === jobId
      ? {
          ...item,
          expired: true,
          modelAvailable: false,
          error_message:
            errorMessage ||
            'Job record expired or no longer exists on the backend (in-memory storage cleared).',
          updated_at: new Date().toISOString(),
        }
      : item
  )
  writeSessionJobs(next)
  return next
}

export function clearSessionJobRecords() {
  try {
    sessionStorage.removeItem(SESSION_HISTORY_KEY)
  } catch {
    // Ignore
  }
  return []
}
