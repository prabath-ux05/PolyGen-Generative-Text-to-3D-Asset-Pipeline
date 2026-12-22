import { useState, useRef, useEffect, useCallback } from 'react'
import {
  submitGeneration,
  getGenerationStatus,
  simulateMockGeneration,
  validateAndResolveModelUrl,
  downloadModelAsset,
  GenerationJobStatus,
  isJobActive,
  BadRequestError,
  ValidationError,
  ServiceUnavailableError,
  NetworkError,
} from '../services/generationService.js'
import { useOptionalAssets } from '../context/AssetContext.jsx'
import {
  computeGenerationDurationMs,
  upsertSessionJobRecord,
} from '../utils/sessionHistory.js'

const DEFAULT_POLL_INTERVAL_MS = 2000
const DEFAULT_MAX_TRANSIENT_RETRIES = 3
const DEFAULT_MAX_POLL_ATTEMPTS = 60

/**
 * Controlled generation job submission and status polling hook.
 *
 * Guarantees:
 * - Strictly tracks backend lifecycle statuses: pending, processing, completed, failed
 * - Prevents duplicate polling loops via session token (pollSessionRef)
 * - Prevents overlapping HTTP status requests via sequential setTimeout scheduling + inFlightRef
 * - Cleans up timers and aborts in-flight requests on unmount or cancellation
 * - Handles temporary network failures with bounded retries and manual resume
 * - Handles HTTP 404 (in-memory backend restart) by stopping polling and surfacing recovery actions
 */
export function useGenerationMonitor({
  pollIntervalMs = DEFAULT_POLL_INTERVAL_MS,
  maxTransientRetries = DEFAULT_MAX_TRANSIENT_RETRIES,
  maxPollAttempts = DEFAULT_MAX_POLL_ATTEMPTS,
  onCompleted,
  onFailed,
  onJobMissing,
  onToast,
} = {}) {
  const [currentJob, setCurrentJob] = useState(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isPolling, setIsPolling] = useState(false)
  const [isSimulating, setIsSimulating] = useState(false)
  const [pollingNotice, setPollingNotice] = useState(null)
  const [pollingError, setPollingError] = useState(null)
  const [isDownloading, setIsDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState(null)

  const isMountedRef = useRef(true)
  const pollSessionRef = useRef(0)
  const pollTimerRef = useRef(null)
  const inFlightRef = useRef(false)
  const abortControllerRef = useRef(null)
  const isSubmittingRef = useRef(false)
  const isPollingRef = useRef(false)
  const isSimulatingRef = useRef(false)
  const isDownloadingRef = useRef(false)
  const currentJobRef = useRef(null)

  useEffect(() => {
    currentJobRef.current = currentJob
  }, [currentJob])

  const assetContext = useOptionalAssets()
  const recordSessionJobFn = assetContext?.recordSessionJob

  const syncSessionHistory = useCallback(
    (jobSnapshot) => {
      if (!jobSnapshot?.job_id) return
      if (recordSessionJobFn) {
        recordSessionJobFn(jobSnapshot)
      } else {
        upsertSessionJobRecord(jobSnapshot)
      }
    },
    [recordSessionJobFn]
  )

  const finalizeCompletedJob = useCallback((jobObj) => {
    const resolved = validateAndResolveModelUrl(jobObj?.model_url)
    const prev = currentJobRef.current
    const durationMs = computeGenerationDurationMs(
      jobObj?.created_at || prev?.created_at,
      jobObj?.updated_at,
      GenerationJobStatus.COMPLETED
    )
    const finalizedJob = {
      ...prev,
      ...jobObj,
      prompt: jobObj?.prompt || prev?.prompt,
      output_format: jobObj?.output_format || prev?.output_format,
      created_at: jobObj?.created_at || prev?.created_at,
      resolved_model_url: resolved.valid ? resolved.url : null,
      model_url_error: resolved.valid ? null : resolved.error,
      ...(typeof durationMs === 'number' ? { generationDurationMs: durationMs } : {}),
    }

    setCurrentJob(finalizedJob)
    syncSessionHistory(finalizedJob)

    callbacksRef.current.onCompleted?.(finalizedJob)

    if (resolved.valid) {
      callbacksRef.current.onToast?.({
        title: '3D Model Generation Complete!',
        message: 'Generated GLB asset loaded into the interactive 3D viewer.',
        type: 'success',
      })
    } else {
      callbacksRef.current.onToast?.({
        title: 'Asset URL Unavailable',
        message: resolved.error || 'Completed generation did not return a valid model_url.',
        type: 'error',
        duration: 6000,
      })
    }

    return finalizedJob
  }, [syncSessionHistory])

  // Keep latest callbacks in refs to avoid recreating polling loops
  const callbacksRef = useRef({ onCompleted, onFailed, onJobMissing, onToast })
  useEffect(() => {
    callbacksRef.current = { onCompleted, onFailed, onJobMissing, onToast }
  }, [onCompleted, onFailed, onJobMissing, onToast])

  const clearScheduledPoll = useCallback(() => {
    if (pollTimerRef.current !== null) {
      clearTimeout(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }, [])

  const stopPolling = useCallback(() => {
    pollSessionRef.current += 1
    clearScheduledPoll()
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }
    inFlightRef.current = false
    isPollingRef.current = false
    if (isMountedRef.current) {
      setIsPolling(false)
    }
  }, [clearScheduledPoll])

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
      pollSessionRef.current += 1
      clearScheduledPoll()
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
        abortControllerRef.current = null
      }
      inFlightRef.current = false
      isPollingRef.current = false
    }
  }, [clearScheduledPoll])

  const startPolling = useCallback(
    (jobId) => {
      if (!jobId) return

      // Cancel any existing loop or request to prevent duplicate polling loops
      clearScheduledPoll()
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
        abortControllerRef.current = null
      }
      inFlightRef.current = false

      const sessionId = pollSessionRef.current + 1
      pollSessionRef.current = sessionId
      isPollingRef.current = true

      if (isMountedRef.current) {
        setIsPolling(true)
        setPollingNotice(null)
        setPollingError(null)
      }

      let attempts = 0
      let transientErrors = 0

      const scheduleNext = (delayMs) => {
        if (!isMountedRef.current || pollSessionRef.current !== sessionId) return
        clearScheduledPoll()
        pollTimerRef.current = setTimeout(executePoll, delayMs)
      }

      const executePoll = async () => {
        if (!isMountedRef.current || pollSessionRef.current !== sessionId) return
        if (inFlightRef.current) return

        attempts += 1
        if (attempts > maxPollAttempts) {
          stopPolling()
          if (isMountedRef.current) {
            setPollingNotice(null)
            setPollingError(
              'Status monitoring paused after maximum polling duration. Click "Retry Status Check" to continue monitoring.'
            )
          }
          return
        }

        const controller = new AbortController()
        abortControllerRef.current = controller
        inFlightRef.current = true

        let result
        try {
          result = await getGenerationStatus(jobId, { signal: controller.signal })
        } catch (err) {
          inFlightRef.current = false
          if (err.name === 'AbortError' || !isMountedRef.current || pollSessionRef.current !== sessionId) {
            return
          }
          result = {
            available: false,
            transient: true,
            status: 0,
            message: err.message || 'Temporary network failure while checking status.',
          }
        } finally {
          inFlightRef.current = false
        }

        // Verify session is still active after async await
        if (!isMountedRef.current || pollSessionRef.current !== sessionId) return

        if (result?.available && result.data) {
          transientErrors = 0
          setPollingNotice(null)
          setPollingError(null)

          const jobData = result.data
          const normalizedJob = {
            job_id: jobData.job_id || jobId,
            prompt: jobData.prompt,
            output_format: jobData.output_format || 'glb',
            status: jobData.status,
            created_at: jobData.created_at,
            updated_at: jobData.updated_at || jobData.created_at,
            error_message: jobData.error_message || null,
            model_url: jobData.model_url || null,
            ...(jobData.quality_mode ? { quality_mode: jobData.quality_mode } : {}),
            ...(jobData.generation_engine ? { generation_engine: jobData.generation_engine } : {}),
            ...(typeof jobData.is_synthetic === 'boolean' ? { is_synthetic: jobData.is_synthetic } : {}),
            ...(jobData.stage_message ? { stage_message: jobData.stage_message } : {}),
            ...(typeof jobData.progress === 'number' ? { progress: jobData.progress } : {}),
            is_mock: false,
            jobMissing: false,
          }

          setCurrentJob((prev) => ({
            ...prev,
            ...normalizedJob,
            prompt: normalizedJob.prompt || prev?.prompt,
            output_format: normalizedJob.output_format || prev?.output_format,
            created_at: normalizedJob.created_at || prev?.created_at,
          }))

          if (jobData.status === GenerationJobStatus.COMPLETED) {
            stopPolling()
            finalizeCompletedJob(normalizedJob)
            return
          }

          if (jobData.status === GenerationJobStatus.FAILED) {
            stopPolling()
            syncSessionHistory({ ...currentJobRef.current, ...normalizedJob })
            callbacksRef.current.onFailed?.(normalizedJob)
            callbacksRef.current.onToast?.({
              title: 'Generation Failed',
              message: jobData.error_message || 'Pipeline execution failed.',
              type: 'error',
            })
            return
          }

          if (isJobActive(jobData.status)) {
            syncSessionHistory({ ...currentJobRef.current, ...normalizedJob })
            scheduleNext(pollIntervalMs)
          } else {
            stopPolling()
          }
          return
        }

        // Backend Restart / Missing Job (HTTP 404)
        if (result?.notFound) {
          stopPolling()
          const missingMsg =
            result.message ||
            `Generation job '${jobId}' is no longer available on the backend (HTTP 404). The server uses in-memory storage and may have restarted.`

          setPollingNotice(null)
          setPollingError(null)
          const expiredJob = {
            ...currentJobRef.current,
            job_id: currentJobRef.current?.job_id || jobId,
            status: GenerationJobStatus.FAILED,
            updated_at: new Date().toISOString(),
            error_message: missingMsg,
            jobMissing: true,
            expired: true,
            is_mock: false,
          }
          setCurrentJob(expiredJob)
          syncSessionHistory(expiredJob)
          callbacksRef.current.onJobMissing?.(jobId, missingMsg)
          callbacksRef.current.onToast?.({
            title: 'Job Not Found (Backend Restarted)',
            message: 'In-memory job was cleared on the server. You can resubmit the prompt.',
            type: 'warning',
            duration: 6000,
          })
          return
        }

        // Non-retryable validation or client error (HTTP 400 / 422)
        if (result?.fatal) {
          stopPolling()
          setPollingNotice(null)
          setCurrentJob((prev) => ({
            ...prev,
            status: GenerationJobStatus.FAILED,
            updated_at: new Date().toISOString(),
            error_message: result.message || 'Unable to retrieve generation status.',
          }))
          return
        }

        // Temporary Network or Transient 5xx Failure
        transientErrors += 1
        if (transientErrors <= maxTransientRetries) {
          setPollingNotice(
            `Temporary connection issue checking status (retrying ${transientErrors}/${maxTransientRetries})…`
          )
          // Gentle backoff while staying responsive
          scheduleNext(pollIntervalMs * Math.min(transientErrors + 1, 3))
        } else {
          stopPolling()
          const errMsg =
            result?.message ||
            'Lost connection while checking generation status. Check backend availability and retry.'
          setPollingNotice(null)
          setPollingError(errMsg)
          callbacksRef.current.onToast?.({
            title: 'Status Check Interrupted',
            message: 'Temporary network failures persisted. Use Retry Status Check to resume.',
            type: 'warning',
            duration: 6000,
          })
        }
      }

      // Start first poll after configured interval
      scheduleNext(pollIntervalMs)
    },
    [clearScheduledPoll, finalizeCompletedJob, maxPollAttempts, maxTransientRetries, pollIntervalMs, stopPolling, syncSessionHistory]
  )

  const submitGenerationRequest = useCallback(
    async (promptText, outputFormat = 'glb', qualityMode = null) => {
      if (isSubmittingRef.current || isPollingRef.current || isSimulatingRef.current) {
        return null
      }

      stopPolling()
      const controller = new AbortController()
      abortControllerRef.current = controller

      isSubmittingRef.current = true
      setIsSubmitting(true)
      setPollingNotice(null)
      setPollingError(null)

      callbacksRef.current.onToast?.({
        title: 'Submitting to Backend',
        message: `POST /api/v1/generations (${String(outputFormat).toUpperCase()})`,
        type: 'info',
      })

      try {
        const response = await submitGeneration({
          prompt: promptText,
          outputFormat,
          qualityMode,
          signal: controller.signal,
        })

        if (!isMountedRef.current) return null

        isSubmittingRef.current = false
        setIsSubmitting(false)

        const normalizedStatus = String(response.status || GenerationJobStatus.PENDING).toLowerCase()
        const jobResponse = {
          job_id: response.job_id,
          prompt: response.prompt || promptText,
          output_format: response.output_format || outputFormat,
          status: normalizedStatus,
          created_at: response.created_at || new Date().toISOString(),
          updated_at: response.updated_at || response.created_at || new Date().toISOString(),
          error_message: response.error_message || null,
          model_url: response.model_url || null,
          ...(response.quality_mode ? { quality_mode: response.quality_mode } : (qualityMode ? { quality_mode: qualityMode } : {})),
          ...(response.generation_engine ? { generation_engine: response.generation_engine } : {}),
          ...(typeof response.is_synthetic === 'boolean' ? { is_synthetic: response.is_synthetic } : {}),
          ...(response.stage_message ? { stage_message: response.stage_message } : {}),
          ...(typeof response.progress === 'number' ? { progress: response.progress } : {}),
          is_mock: false,
          jobMissing: false,
        }

        setCurrentJob(jobResponse)
        if (jobResponse.job_id) {
          syncSessionHistory(jobResponse)
        }

        if (jobResponse.job_id && isJobActive(jobResponse.status)) {
          callbacksRef.current.onToast?.({
            title: 'Backend Request Accepted (202)',
            message: `Monitoring job ${jobResponse.job_id}`,
            type: 'success',
          })
          startPolling(jobResponse.job_id)
        } else if (jobResponse.status === GenerationJobStatus.COMPLETED) {
          finalizeCompletedJob(jobResponse)
        } else if (jobResponse.status === GenerationJobStatus.FAILED) {
          callbacksRef.current.onFailed?.(jobResponse)
        }

        return jobResponse
      } catch (err) {
        isSubmittingRef.current = false
        if (!isMountedRef.current) return null
        setIsSubmitting(false)

        if (err.name === 'AbortError') return null

        const now = new Date().toISOString()
        let failedPayload = null
        if (err instanceof ServiceUnavailableError || err.status === 503) {
          failedPayload = {
            job_id: 'FastAPI (HTTP 503)',
            prompt: promptText,
            output_format: outputFormat,
            status: GenerationJobStatus.FAILED,
            isServiceUnavailable: true,
            created_at: now,
            updated_at: now,
            error_message: err.message,
            is_mock: false,
          }
          setCurrentJob(failedPayload)
          callbacksRef.current.onToast?.({
            title: 'Backend Service Notice (503)',
            message: 'Text-to-3D generation engine is not yet integrated.',
            type: 'warning',
            duration: 6000,
          })
        } else if (err instanceof BadRequestError) {
          failedPayload = {
            job_id: 'Bad Request (HTTP 400)',
            prompt: promptText,
            output_format: outputFormat,
            status: GenerationJobStatus.FAILED,
            created_at: now,
            updated_at: now,
            error_message: err.message,
            is_mock: false,
          }
          setCurrentJob(failedPayload)
          callbacksRef.current.onToast?.({
            title: 'Bad Request (400)',
            message: err.message,
            type: 'error',
          })
        } else if (err instanceof ValidationError) {
          failedPayload = {
            job_id: 'Validation Error (HTTP 422)',
            prompt: promptText,
            output_format: outputFormat,
            status: GenerationJobStatus.FAILED,
            created_at: now,
            updated_at: now,
            error_message: err.message,
            is_mock: false,
          }
          setCurrentJob(failedPayload)
          callbacksRef.current.onToast?.({
            title: 'Request Validation Failed',
            message: err.message,
            type: 'error',
          })
        } else if (err instanceof NetworkError) {
          failedPayload = {
            job_id: 'Connection Failed',
            prompt: promptText,
            output_format: outputFormat,
            status: GenerationJobStatus.FAILED,
            created_at: now,
            updated_at: now,
            error_message: err.message,
            is_mock: false,
          }
          setCurrentJob(failedPayload)
          callbacksRef.current.onToast?.({
            title: 'Backend Offline',
            message: 'Unable to reach FastAPI backend.',
            type: 'error',
            duration: 6000,
          })
        } else {
          failedPayload = {
            job_id: 'API Error',
            prompt: promptText,
            output_format: outputFormat,
            status: GenerationJobStatus.FAILED,
            created_at: now,
            updated_at: now,
            error_message: err.message || 'An unexpected error occurred.',
            is_mock: false,
          }
          setCurrentJob(failedPayload)
          callbacksRef.current.onToast?.({
            title: 'Generation Error',
            message: err.message || 'Error communicating with backend.',
            type: 'error',
          })
        }
        if (failedPayload) {
          callbacksRef.current.onFailed?.(failedPayload)
        }
        return null
      }
    },
    [finalizeCompletedJob, startPolling, stopPolling, syncSessionHistory]
  )

  const retryPolling = useCallback(() => {
    if (!currentJob?.job_id || isPollingRef.current) return
    startPolling(currentJob.job_id)
  }, [currentJob?.job_id, startPolling])

  const runSimulatedDemo = useCallback(() => {
    if (!currentJob?.prompt || isSimulatingRef.current) return
    stopPolling()
    setPollingNotice(null)
    setPollingError(null)
    isSimulatingRef.current = true
    setIsSimulating(true)

    const controller = new AbortController()
    abortControllerRef.current = controller

    callbacksRef.current.onToast?.({
      title: 'Starting Pipeline Simulation',
      message: 'Running mock generation lifecycle (pending → processing → completed)…',
      type: 'info',
    })

    simulateMockGeneration({
      prompt: currentJob.prompt,
      outputFormat: currentJob.output_format || 'glb',
      signal: controller.signal,
      onStatusChange: (updatedJob) => {
        if (!isMountedRef.current) return
        setCurrentJob(updatedJob)
        if (updatedJob.status === GenerationJobStatus.COMPLETED) {
          isSimulatingRef.current = false
          setIsSimulating(false)
          callbacksRef.current.onCompleted?.({
            ...updatedJob,
            resolved_model_url: updatedJob.model_url,
          })
          callbacksRef.current.onToast?.({
            title: '3D Asset Synthesized (Demo Mode)',
            message: 'Model loaded into the interactive 3D viewer.',
            type: 'success',
          })
        }
      },
    }).catch((err) => {
      isSimulatingRef.current = false
      if (!isMountedRef.current) return
      setIsSimulating(false)
      if (err.name !== 'AbortError') {
        callbacksRef.current.onToast?.({
          title: 'Simulation Error',
          message: err.message,
          type: 'error',
        })
      }
    })
  }, [currentJob?.output_format, currentJob?.prompt, stopPolling])

  const downloadGeneratedAsset = useCallback(async (overrideUrl, overrideName, overrideFormat) => {
    if (isDownloadingRef.current) return null

    const job = currentJobRef.current
    const isCompletedJob = job?.status === GenerationJobStatus.COMPLETED

    if (!isCompletedJob && !overrideUrl) {
      const msg = 'Download is only available after a generation completes successfully.'
      setDownloadError(msg)
      callbacksRef.current.onToast?.({
        title: 'Download Unavailable',
        message: msg,
        type: 'warning',
      })
      return null
    }

    const targetUrl = overrideUrl || job?.resolved_model_url || job?.model_url
    const targetFormat = overrideFormat || job?.output_format || 'glb'
    const targetPrompt = overrideName || job?.prompt

    isDownloadingRef.current = true
    setIsDownloading(true)
    setDownloadError(null)

    callbacksRef.current.onToast?.({
      title: 'Downloading 3D Asset…',
      message: `Retrieving ${String(targetFormat).toUpperCase()} model from server…`,
      type: 'info',
    })

    try {
      const result = await downloadModelAsset({
        modelUrl: targetUrl,
        prompt: targetPrompt,
        jobId: job?.job_id,
        format: targetFormat,
      })

      if (!isMountedRef.current) return result
      isDownloadingRef.current = false
      setIsDownloading(false)

      callbacksRef.current.onToast?.({
        title: '3D Model Downloaded',
        message: `Saved ${result.filename} (${Math.max(1, Math.round(result.sizeBytes / 1024))} KB)`,
        type: 'success',
      })
      return result
    } catch (err) {
      isDownloadingRef.current = false
      if (!isMountedRef.current) return null
      setIsDownloading(false)
      if (err.name === 'AbortError') return null

      const msg = err.message || 'Failed to download generated 3D model.'
      setDownloadError(msg)
      callbacksRef.current.onToast?.({
        title: 'Download Failed',
        message: msg,
        type: 'error',
        duration: 6000,
      })
      return null
    }
  }, [])

  const dismissJob = useCallback(() => {
    stopPolling()
    isSubmittingRef.current = false
    isSimulatingRef.current = false
    isDownloadingRef.current = false
    setIsSubmitting(false)
    setIsSimulating(false)
    setIsDownloading(false)
    setPollingNotice(null)
    setPollingError(null)
    setDownloadError(null)
    setCurrentJob(null)
  }, [stopPolling])

  const canDownloadGenerated = Boolean(
    currentJob?.status === GenerationJobStatus.COMPLETED &&
      currentJob?.resolved_model_url &&
      !currentJob?.model_url_error
  )

  return {
    currentJob,
    setCurrentJob,
    isSubmitting,
    isPolling,
    isSimulating,
    isDownloading,
    isGenerating: isSubmitting || isPolling || isSimulating,
    canDownloadGenerated,
    pollingNotice,
    pollingError,
    downloadError,
    submitGenerationRequest,
    startPolling,
    retryPolling,
    stopPolling,
    runSimulatedDemo,
    downloadGeneratedAsset,
    dismissJob,
  }
}

export default useGenerationMonitor
