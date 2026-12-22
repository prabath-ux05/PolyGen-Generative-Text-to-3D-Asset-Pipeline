/**
 * PolyGen Generation API Service
 *
 * Implements client-side communication with the FastAPI backend API contract.
 *
 * Backend endpoints:
 *   - GET  /health                         -> Health check
 *   - POST /api/v1/generations             -> Submit Text-to-3D generation job (202 Accepted)
 *   - GET  /api/v1/generations/{job_id}    -> Retrieve generation job lifecycle status
 *   - GET  /api/v1/generations/{job_id}/asset -> Stream binary 3D GLB asset
 */

export const MIN_PROMPT_LENGTH = 1
export const MAX_PROMPT_LENGTH = 1000

export const OutputFormat = Object.freeze({
  OBJ: 'obj',
  GLB: 'glb',
})

export const QualityMode = Object.freeze({
  PREVIEW: 'preview',
  HIGH: 'high',
})

export const GenerationJobStatus = Object.freeze({
  PENDING: 'pending',
  PROCESSING: 'processing',
  COMPLETED: 'completed',
  FAILED: 'failed',
})

export const ACTIVE_JOB_STATUSES = Object.freeze([
  GenerationJobStatus.PENDING,
  GenerationJobStatus.PROCESSING,
])

export const TERMINAL_JOB_STATUSES = Object.freeze([
  GenerationJobStatus.COMPLETED,
  GenerationJobStatus.FAILED,
])

export function isJobActive(status) {
  return ACTIVE_JOB_STATUSES.includes(String(status || '').toLowerCase())
}

export function isJobTerminal(status) {
  return TERMINAL_JOB_STATUSES.includes(String(status || '').toLowerCase())
}

// Custom Error Classes
export class GenerationApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message)
    this.name = 'GenerationApiError'
    this.status = status
    this.detail = detail
  }
}

export class BadRequestError extends GenerationApiError {
  constructor(detail = 'Bad request (HTTP 400).', status = 400) {
    const message = Array.isArray(detail)
      ? detail.map((e) => e.msg || e.message).join('; ')
      : typeof detail === 'string'
      ? detail
      : 'Invalid generation request parameters.'
    super(message, status, detail)
    this.name = 'BadRequestError'
  }
}

export class ValidationError extends GenerationApiError {
  constructor(detail, status = 422) {
    const message = Array.isArray(detail)
      ? detail.map((e) => e.msg || e.message).join('; ')
      : typeof detail === 'string'
      ? detail
      : 'Invalid generation request parameters.'
    super(message, status, detail)
    this.name = 'ValidationError'
  }
}

export class ServiceUnavailableError extends GenerationApiError {
  constructor(detail = 'Text-to-3D generation engine is not yet integrated.', status = 503) {
    super(detail, status, detail)
    this.name = 'ServiceUnavailableError'
  }
}

export class NetworkError extends GenerationApiError {
  constructor(originalError, targetUrl) {
    const message = `Unable to connect to PolyGen backend API at ${targetUrl}. Ensure the FastAPI server is running.`
    super(message, 0, originalError?.message)
    this.name = 'NetworkError'
  }
}

export class JobNotFoundError extends GenerationApiError {
  constructor(detail = 'Generation job not found on backend (HTTP 404).', status = 404) {
    super(detail, status, detail)
    this.name = 'JobNotFoundError'
  }
}

/**
 * Resolves the API base URL from Vite environment variables or defaults to http://localhost:8000.
 */
export function getApiBaseUrl() {
  const envUrl = import.meta.env.VITE_API_BASE_URL
  if (envUrl && typeof envUrl === 'string') {
    return envUrl.replace(/\/$/, '')
  }
  return 'http://127.0.0.1:8000'
}

/**
 * Resolves the binary model asset download/stream URL for a given job ID.
 */
export function getAssetUrl(jobId) {
  const baseUrl = getApiBaseUrl()
  return `${baseUrl}/api/v1/generations/${jobId}/asset`
}

/**
 * Removes any accidental server-side filesystem paths from client-facing error messages.
 */
export function sanitizeClientMessage(message, fallback = 'An unexpected error occurred.') {
  if (!message || typeof message !== 'string') return fallback
  const sanitized = message
    .replace(/file:\/\/[^\s'"]+/gi, '[restricted-path]')
    .replace(/[A-Za-z]:\\[^\s'"]+/g, '[server-path]')
    .replace(/\\\\[^\s'"]+/g, '[server-path]')
    .replace(/\/(?:Users|home|var|tmp|app|srv|opt|etc|root|artifacts)\/[^\s'"]*/gi, '[server-path]')
    .trim()
  return sanitized || fallback
}

/**
 * Validates and resolves a backend-provided model_url against the configured API base URL.
 * Never fabricates a URL when model_url is missing and never permits server filesystem paths.
 */
export function validateAndResolveModelUrl(modelUrl) {
  if (!modelUrl || typeof modelUrl !== 'string' || !modelUrl.trim()) {
    return {
      valid: false,
      reason: 'missing',
      url: null,
      error: 'Generation completed, but backend did not return a model_url.',
    }
  }

  const trimmed = modelUrl.trim()

  // Reject filesystem paths, directory traversal, whitespace, or non-HTTP schemes
  if (
    /^[a-zA-Z]:[\\/]/.test(trimmed) ||
    trimmed.startsWith('\\\\') ||
    /^(file|javascript|vbscript|data):/i.test(trimmed) ||
    /^\/(users|home|var|tmp|app|srv|opt|etc|root|artifacts)(\/|$)/i.test(trimmed) ||
    trimmed.includes('..') ||
    /\s/.test(trimmed)
  ) {
    return {
      valid: false,
      reason: 'invalid',
      url: null,
      error: 'Invalid or unsafe model URL received from backend.',
    }
  }

  if (/^https?:\/\//i.test(trimmed)) {
    try {
      const parsed = new URL(trimmed)
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
        return {
          valid: false,
          reason: 'invalid',
          url: null,
          error: 'Unsupported URL protocol for 3D model asset.',
        }
      }
      return { valid: true, reason: null, url: parsed.toString(), error: null }
    } catch {
      return {
        valid: false,
        reason: 'invalid',
        url: null,
        error: 'Malformed model_url returned by backend.',
      }
    }
  }

  if (trimmed.startsWith('/models/')) {
    return { valid: true, reason: null, url: trimmed, error: null }
  }

  if (trimmed.startsWith('/')) {
    const baseUrl = getApiBaseUrl()
    const resolved = `${baseUrl}${trimmed}`
    try {
      new URL(resolved)
      return { valid: true, reason: null, url: resolved, error: null }
    } catch {
      return {
        valid: false,
        reason: 'invalid',
        url: null,
        error: 'Unable to resolve relative model_url against backend base URL.',
      }
    }
  }

  return {
    valid: false,
    reason: 'invalid',
    url: null,
    error: 'Invalid model_url format: expected an HTTP(S) URL or relative API path.',
  }
}

/**
 * Resolves a backend-supplied model_url without inventing fallback URLs when missing.
 */
export function resolveModelUrl(modelUrl) {
  const result = validateAndResolveModelUrl(modelUrl)
  return result.valid ? result.url : null
}

/**
 * Generates a meaningful, filesystem-safe filename preserving the .glb (or requested) extension.
 */
export function buildDownloadFilename(prompt, jobId, format = 'glb') {
  const normalizedFormat = String(format || 'glb').toLowerCase()
  const ext = normalizedFormat === 'obj' ? 'obj' : normalizedFormat === 'gltf' ? 'gltf' : 'glb'

  const slug = String(prompt || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 36)

  const shortId = jobId ? String(jobId).replace(/[^a-zA-Z0-9]/g, '').slice(0, 8) : ''
  const baseName = slug || (shortId ? `polygen-${shortId}` : 'polygen-model')
  return `${baseName}.${ext}`
}

/**
 * Downloads the generated 3D asset using the backend-provided model_url,
 * validating the response and preserving the .glb extension.
 */
export async function downloadModelAsset({ modelUrl, prompt, jobId, format = 'glb', signal }) {
  const resolved = validateAndResolveModelUrl(modelUrl)
  if (!resolved.valid || !resolved.url) {
    throw new GenerationApiError(
      resolved.error || 'No valid model_url is available for download.',
      0
    )
  }

  let response
  try {
    response = await fetch(resolved.url, {
      method: 'GET',
      headers: {
        Accept: 'model/gltf-binary, application/octet-stream, */*',
      },
      signal,
    })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new NetworkError(err, resolved.url)
  }

  if (!response.ok) {
    let detailMsg = `Failed to download 3D asset (HTTP ${response.status}).`
    try {
      const errorJson = await response.json()
      if (errorJson?.detail) {
        detailMsg = sanitizeClientMessage(errorJson.detail, detailMsg)
      }
    } catch {
      if (response.status === 404) {
        detailMsg = 'Generated 3D asset was not found on the server (HTTP 404).'
      } else if (response.status === 409) {
        detailMsg = 'Generated 3D asset is not ready or failed on the backend (HTTP 409).'
      }
    }
    throw new GenerationApiError(detailMsg, response.status)
  }

  const blob = await response.blob()
  if (!blob || blob.size === 0) {
    throw new GenerationApiError('Downloaded 3D asset file is empty (0 bytes).', response.status)
  }

  // Ensure downloaded asset is not an unexpected HTML/JSON error payload
  const contentType = String(response.headers?.get?.('content-type') || blob.type || '').toLowerCase()
  if (contentType.includes('text/html')) {
    throw new GenerationApiError('Server returned an unexpected HTML page instead of a GLB asset.', response.status)
  }

  const filename = buildDownloadFilename(prompt, jobId, format)
  const objectUrl = URL.createObjectURL(blob)

  try {
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  } finally {
    setTimeout(() => {
      if (typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(objectUrl)
      }
    }, 1000)
  }

  return {
    filename,
    sizeBytes: blob.size,
    contentType: contentType || 'model/gltf-binary',
  }
}

/**
 * Validates prompt input strictly according to backend constraints:
 * - 1 to 1,000 characters
 * - Non-empty and not composed solely of whitespace
 */
export function validatePrompt(prompt) {
  if (prompt === null || prompt === undefined) {
    return { valid: false, error: 'Prompt is required.' }
  }
  const trimmed = String(prompt).trim()
  if (trimmed.length < MIN_PROMPT_LENGTH) {
    return { valid: false, error: 'Prompt cannot be empty or contain only whitespace.' }
  }
  if (trimmed.length > MAX_PROMPT_LENGTH) {
    return {
      valid: false,
      error: `Prompt exceeds maximum allowed length of ${MAX_PROMPT_LENGTH} characters.`,
    }
  }
  return { valid: true, sanitized: trimmed }
}

/**
 * Checks backend health status via GET /health.
 */
export async function checkBackendHealth(options = {}) {
  const { signal, timeout = 5000 } = options
  const baseUrl = getApiBaseUrl()
  const url = `${baseUrl}/health`

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  const combinedSignal = signal || controller.signal

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: combinedSignal,
    })
    clearTimeout(timer)

    if (!response.ok) {
      return {
        isOnline: false,
        status: response.status,
        error: `Backend returned HTTP ${response.status}`,
      }
    }

    const data = await response.json()
    return { isOnline: true, status: response.status, data }
  } catch (err) {
    clearTimeout(timer)
    return {
      isOnline: false,
      status: 0,
      error: err.name === 'AbortError' ? 'Health check timed out' : err.message,
    }
  }
}

/**
 * Submits a Text-to-3D generation request to POST /api/v1/generations.
 *
 * @param {Object} params
 * @param {string} params.prompt - Natural language description (1–1000 characters).
 * @param {string} [params.outputFormat='glb'] - Target 3D format ('glb' or 'obj').
 * @param {AbortSignal} [params.signal] - Optional abort signal for cancellation.
 * @returns {Promise<Object>} Backend generation job response or throws typed error.
 */
export async function submitGeneration({ prompt, outputFormat = OutputFormat.GLB, qualityMode = null, signal }) {
  // 1. Client-side validation against backend constraints
  const validation = validatePrompt(prompt)
  if (!validation.valid) {
    throw new ValidationError(validation.error)
  }

  // 2. Format validation
  const normalizedFormat = String(outputFormat).toLowerCase()
  if (normalizedFormat !== OutputFormat.OBJ && normalizedFormat !== OutputFormat.GLB) {
    throw new ValidationError(
      `Unsupported output format '${outputFormat}'. Must be 'glb' or 'obj'.`
    )
  }

  const payload = {
    prompt: validation.sanitized,
    output_format: normalizedFormat,
  }
  if (qualityMode) {
    const normalizedMode = String(qualityMode).toLowerCase()
    if (normalizedMode !== QualityMode.PREVIEW && normalizedMode !== QualityMode.HIGH) {
      throw new ValidationError(
        `Unsupported quality mode '${qualityMode}'. Must be 'preview' or 'high'.`
      )
    }
    payload.quality_mode = normalizedMode
  }

  const baseUrl = getApiBaseUrl()
  const targetUrl = `${baseUrl}/api/v1/generations`

  let response
  try {
    response = await fetch(targetUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (err) {
    if (err.name === 'AbortError') {
      throw err
    }
    throw new NetworkError(err, targetUrl || 'http://127.0.0.1:8000')
  }

  // Handle Response Status Codes
  if (response.status === 400) {
    let errorDetail = 'Bad request (HTTP 400)'
    try {
      const errorJson = await response.json()
      if (errorJson?.detail) errorDetail = errorJson.detail
    } catch {
      // Use default
    }
    throw new BadRequestError(errorDetail, 400)
  }

  if (response.status === 503) {
    let detailMsg = 'Text-to-3D generation engine is not yet integrated.'
    try {
      const errorJson = await response.json()
      if (errorJson?.detail) detailMsg = errorJson.detail
    } catch {
      // Use default message
    }
    throw new ServiceUnavailableError(detailMsg, 503)
  }

  if (response.status === 422) {
    let errorDetail = 'Validation error'
    try {
      const errorJson = await response.json()
      errorDetail = errorJson.detail || errorDetail
    } catch {
      // Use default
    }
    throw new ValidationError(errorDetail, 422)
  }

  if (!response.ok) {
    let errorMsg = `Server error (HTTP ${response.status})`
    try {
      const errorJson = await response.json()
      if (errorJson.detail) errorMsg = errorJson.detail
    } catch {
      // Use default
    }
    throw new GenerationApiError(errorMsg, response.status)
  }

  // HTTP 200/201/202 (Future Day 6+ behavior)
  try {
    const data = await response.json()
    return data
  } catch (err) {
    throw new GenerationApiError('Invalid JSON response returned by backend.', response.status)
  }
}

/**
 * Retrieves the lifecycle status of a generation job from GET /api/v1/generations/{job_id}.
 *
 * Returns a structured result object so polling callers can distinguish:
 * - { available: true, data } -> Valid job payload (pending, processing, completed, failed)
 * - { available: false, notFound: true, status: 404, message } -> Job missing (e.g. backend restart)
 * - { available: false, fatal: true, status: 422, message } -> Invalid job ID
 * - { available: false, transient: true, status, message } -> Temporary network or 5xx error
 */
export async function getGenerationStatus(jobId, options = {}) {
  if (!jobId) {
    return {
      available: false,
      fatal: true,
      status: 400,
      message: 'Generation job ID is required to check status.',
    }
  }

  const { signal } = options
  const baseUrl = getApiBaseUrl()
  const targetUrl = `${baseUrl}/api/v1/generations/${encodeURIComponent(jobId)}`

  try {
    const response = await fetch(targetUrl, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    })

    if (response.status === 404) {
      let detailMsg = ''
      try {
        const errorJson = await response.json()
        if (errorJson?.detail) detailMsg = errorJson.detail
      } catch {
        // Response body may be empty in mocked tests or proxies
      }
      return {
        available: false,
        notFound: true,
        status: 404,
        message:
          detailMsg ||
          `Generation job '${jobId}' was not found on the server. The backend may have restarted and cleared in-memory job storage.`,
      }
    }

    if (response.status === 422 || response.status === 400) {
      let detailMsg = `Invalid generation job ID (HTTP ${response.status}).`
      try {
        const errorJson = await response.json()
        if (typeof errorJson?.detail === 'string') {
          detailMsg = errorJson.detail
        } else if (Array.isArray(errorJson?.detail)) {
          detailMsg = errorJson.detail.map((e) => e.msg || e.message).join('; ')
        }
      } catch {
        // Ignore parse error
      }
      return {
        available: false,
        fatal: true,
        status: response.status,
        message: detailMsg,
      }
    }

    if (response.status >= 500) {
      let detailMsg = `Backend temporarily unavailable (HTTP ${response.status}).`
      try {
        const errorJson = await response.json()
        if (errorJson?.detail) detailMsg = errorJson.detail
      } catch {
        // Use default
      }
      return {
        available: false,
        transient: true,
        status: response.status,
        message: detailMsg,
      }
    }

    if (!response.ok) {
      return {
        available: false,
        transient: true,
        status: response.status,
        message: `Unexpected status response (HTTP ${response.status}).`,
      }
    }

    const rawData = await response.json()
    const normalizedStatus = String(rawData?.status || '').trim().toLowerCase()
    const supportedStatuses = Object.values(GenerationJobStatus)
    if (!supportedStatuses.includes(normalizedStatus)) {
      return {
        available: false,
        fatal: true,
        status: response.status,
        message: `Unsupported job status '${rawData?.status}' received from backend.`,
      }
    }

    const normalizedData = {
      ...rawData,
      status: normalizedStatus,
    }
    return { available: true, data: normalizedData }
  } catch (err) {
    if (err.name === 'AbortError') throw err
    return {
      available: false,
      transient: true,
      status: 0,
      error: err.message,
      message: 'Temporary network failure while checking generation status. Ensure the FastAPI server is reachable.',
    }
  }
}

/**
 * Simulated Generation Pipeline for offline and UI demonstration.
 *
 * Emits strictly backend-supported GenerationJobStatus values:
 * pending -> processing -> completed
 *
 * Clearly marked with is_mock: true to ensure full transparency.
 */
export function simulateMockGeneration({
  prompt,
  outputFormat = OutputFormat.GLB,
  onStatusChange,
  signal,
}) {
  return new Promise((resolve, reject) => {
    const validation = validatePrompt(prompt)
    if (!validation.valid) {
      reject(new ValidationError(validation.error))
      return
    }

    const jobId =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : '550e8400-e29b-41d4-a716-' + Math.random().toString(36).substring(2, 10)

    const now = new Date().toISOString()
    const jobState = {
      job_id: jobId,
      prompt: validation.sanitized,
      output_format: outputFormat.toLowerCase(),
      status: GenerationJobStatus.PENDING,
      created_at: now,
      updated_at: now,
      error_message: null,
      is_mock: true,
      model_url: null,
    }

    if (signal?.aborted) {
      reject(new DOMException('Simulation aborted', 'AbortError'))
      return
    }

    // 1. Initial pending state
    if (onStatusChange) onStatusChange({ ...jobState })

    // 2. Transition to processing after 1.2s
    const timer1 = setTimeout(() => {
      if (signal?.aborted) return
      jobState.status = GenerationJobStatus.PROCESSING
      jobState.updated_at = new Date().toISOString()
      if (onStatusChange) onStatusChange({ ...jobState })

      // 3. Transition to completed after 2.0s
      const timer2 = setTimeout(() => {
        if (signal?.aborted) return
        jobState.status = GenerationJobStatus.COMPLETED
        jobState.updated_at = new Date().toISOString()
        jobState.model_url =
          outputFormat.toLowerCase() === 'obj'
            ? '/models/sample-crystal.obj'
            : '/models/sample-polygen.glb'
        if (onStatusChange) onStatusChange({ ...jobState })
        resolve(jobState)
      }, 2000)

      if (signal) {
        signal.addEventListener('abort', () => clearTimeout(timer2))
      }
    }, 1200)

    if (signal) {
      signal.addEventListener('abort', () => {
        clearTimeout(timer1)
        reject(new DOMException('Simulation aborted', 'AbortError'))
      })
    }
  })
}
