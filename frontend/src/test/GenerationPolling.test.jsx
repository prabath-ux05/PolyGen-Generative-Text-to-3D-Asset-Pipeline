import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { renderHook, act } from '@testing-library/react'
import { useGenerationMonitor } from '../hooks/useGenerationMonitor.js'
import { GenerationJobStatus } from '../services/generationService.js'

function jsonResponse(body, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  })
}

describe('useGenerationMonitor – Controlled Automatic Polling', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.useFakeTimers()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.useRealTimers()
    globalThis.fetch = originalFetch
  })

  it('polls pending -> processing -> completed and stops polling on completion', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440001'
    const baseTime = '2026-12-01T12:00:00Z'
    const onCompleted = vi.fn()

    globalThis.fetch = vi
      .fn()
      // 1. POST /api/v1/generations -> 202 Accepted (pending)
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Cyberpunk hoverbike',
            output_format: 'glb',
            status: 'pending',
            created_at: baseTime,
            updated_at: baseTime,
            model_url: null,
            error_message: null,
          },
          202
        )
      )
      // 2. First poll -> still pending
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Cyberpunk hoverbike',
          output_format: 'glb',
          status: 'pending',
          created_at: baseTime,
          updated_at: '2026-12-01T12:00:02Z',
        })
      )
      // 3. Second poll -> processing
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Cyberpunk hoverbike',
          output_format: 'glb',
          status: 'processing',
          created_at: baseTime,
          updated_at: '2026-12-01T12:00:04Z',
        })
      )
      // 4. Third poll -> completed
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Cyberpunk hoverbike',
          output_format: 'glb',
          status: 'completed',
          created_at: baseTime,
          updated_at: '2026-12-01T12:00:06Z',
          model_url: `/api/v1/generations/${jobId}/asset`,
        })
      )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
        onCompleted,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Cyberpunk hoverbike', 'glb')
    })

    expect(result.current.currentJob.status).toBe(GenerationJobStatus.PENDING)
    expect(result.current.isPolling).toBe(true)
    expect(globalThis.fetch).toHaveBeenCalledTimes(1)

    // Poll 1 -> pending
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.PENDING)
    expect(result.current.isPolling).toBe(true)
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)

    // Poll 2 -> processing
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.PROCESSING)
    expect(result.current.isPolling).toBe(true)
    expect(globalThis.fetch).toHaveBeenCalledTimes(3)

    // Poll 3 -> completed
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.COMPLETED)
    expect(result.current.isPolling).toBe(false)
    expect(result.current.isGenerating).toBe(false)
    expect(onCompleted).toHaveBeenCalledTimes(1)
    expect(onCompleted.mock.calls[0][0].resolved_model_url).toContain(`/api/v1/generations/${jobId}/asset`)
    expect(globalThis.fetch).toHaveBeenCalledTimes(4)

    // Advance additional time and verify no more polling requests occur
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(4)
  })

  it('stops polling immediately when status becomes failed', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440002'
    const onFailed = vi.fn()

    globalThis.fetch = vi
      .fn()
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Broken geometry test',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-01T12:00:00Z',
            updated_at: '2026-12-01T12:00:00Z',
          },
          202
        )
      )
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Broken geometry test',
          output_format: 'glb',
          status: 'failed',
          created_at: '2026-12-01T12:00:00Z',
          updated_at: '2026-12-01T12:00:03Z',
          error_message: 'Mesh synthesis failed due to timeout.',
        })
      )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
        onFailed,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Broken geometry test', 'glb')
    })

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })

    expect(result.current.currentJob.status).toBe(GenerationJobStatus.FAILED)
    expect(result.current.currentJob.error_message).toBe('Mesh synthesis failed due to timeout.')
    expect(result.current.isPolling).toBe(false)
    expect(onFailed).toHaveBeenCalledTimes(1)

    // Verify polling does not continue after failure
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)
  })

  it('stops polling gracefully on HTTP 404 when backend restarts and clears in-memory storage', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440003'
    const onJobMissing = vi.fn()

    globalThis.fetch = vi
      .fn()
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Ancient temple',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-01T12:00:00Z',
            updated_at: '2026-12-01T12:00:00Z',
          },
          202
        )
      )
      .mockImplementationOnce(() =>
        jsonResponse({ detail: `Generation job with ID '${jobId}' not found.` }, 404)
      )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
        onJobMissing,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Ancient temple', 'glb')
    })

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })

    expect(result.current.isPolling).toBe(false)
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.FAILED)
    expect(result.current.currentJob.jobMissing).toBe(true)
    expect(result.current.currentJob.error_message).toContain('not found')
    expect(onJobMissing).toHaveBeenCalledTimes(1)

    // Confirm no extra polling attempts after 404
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)
  })

  it('avoids overlapping requests when a status request takes longer than pollIntervalMs', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440004'
    let resolveSlowPoll

    globalThis.fetch = vi
      .fn()
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Slow request test',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-01T12:00:00Z',
            updated_at: '2026-12-01T12:00:00Z',
          },
          202
        )
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveSlowPoll = resolve
          })
      )
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Slow request test',
          output_format: 'glb',
          status: 'completed',
          created_at: '2026-12-01T12:00:00Z',
          updated_at: '2026-12-01T12:00:10Z',
          model_url: `/api/v1/generations/${jobId}/asset`,
        })
      )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Slow request test', 'glb')
    })

    // Trigger first poll (stays pending in-flight)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)

    // Advance 5 seconds while first poll is still unresolved -> must NOT overlap
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)

    // Resolve slow poll with processing
    await act(async () => {
      resolveSlowPoll({
        ok: true,
        status: 200,
        json: async () => ({
          job_id: jobId,
          status: 'processing',
          created_at: '2026-12-01T12:00:00Z',
          updated_at: '2026-12-01T12:00:06Z',
        }),
      })
    })
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.PROCESSING)

    // Next poll fires after pollIntervalMs and completes
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(3)
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.COMPLETED)
    expect(result.current.isPolling).toBe(false)
  })

  it('recovers from temporary network failures and supports manual retry when retries exhaust', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440005'

    globalThis.fetch = vi
      .fn()
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Network resilience test',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-01T12:00:00Z',
            updated_at: '2026-12-01T12:00:00Z',
          },
          202
        )
      )
      // Transient network error #1
      .mockRejectedValueOnce(new Error('Network glitch 1'))
      // Transient network error #2 (exceeds maxTransientRetries = 1)
      .mockRejectedValueOnce(new Error('Network glitch 2'))
      // Recovery on manual retryPolling()
      .mockImplementationOnce(() =>
        jsonResponse({
          job_id: jobId,
          prompt: 'Network resilience test',
          output_format: 'glb',
          status: 'completed',
          created_at: '2026-12-01T12:00:00Z',
          updated_at: '2026-12-01T12:00:12Z',
          model_url: `/api/v1/generations/${jobId}/asset`,
        })
      )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
        maxTransientRetries: 1,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Network resilience test', 'glb')
    })

    // First transient failure -> keeps polling and sets pollingNotice
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(result.current.isPolling).toBe(true)
    expect(result.current.pollingNotice).toContain('retrying 1/1')
    expect(result.current.pollingError).toBeNull()

    // Second transient failure (backoff 2000ms) -> stops polling and sets pollingError
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000)
    })
    expect(result.current.isPolling).toBe(false)
    expect(result.current.pollingError).toBeTruthy()
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.PENDING)

    // Manual retryPolling() resumes monitoring and completes cleanly
    act(() => {
      result.current.retryPolling()
    })
    expect(result.current.isPolling).toBe(true)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(result.current.currentJob.status).toBe(GenerationJobStatus.COMPLETED)
    expect(result.current.isPolling).toBe(false)
    expect(result.current.pollingError).toBeNull()
  })

  it('cleans up active timers and aborts in-flight requests on unmount', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440006'
    let capturedSignal = null

    globalThis.fetch = vi
      .fn()
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            job_id: jobId,
            prompt: 'Unmount cleanup test',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-01T12:00:00Z',
            updated_at: '2026-12-01T12:00:00Z',
          },
          202
        )
      )
      .mockImplementationOnce((_url, options) => {
        capturedSignal = options.signal
        return new Promise(() => {
          // Intentionally unresolved in-flight fetch
        })
      })

    const { result, unmount } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Unmount cleanup test', 'glb')
    })

    // Fire poll 1 so fetch is in-flight
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000)
    })
    expect(capturedSignal).not.toBeNull()
    expect(capturedSignal.aborted).toBe(false)

    // Unmount hook -> should abort in-flight request and stop polling
    unmount()
    expect(capturedSignal.aborted).toBe(true)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000)
    })
    expect(globalThis.fetch).toHaveBeenCalledTimes(2)
  })

  it('prevents duplicate submissions and duplicate polling loops when already active', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440007'

    globalThis.fetch = vi.fn().mockImplementationOnce(() =>
      jsonResponse(
        {
          job_id: jobId,
          prompt: 'Duplicate guard test',
          output_format: 'glb',
          status: 'pending',
          created_at: '2026-12-01T12:00:00Z',
          updated_at: '2026-12-01T12:00:00Z',
        },
        202
      )
    )

    const { result } = renderHook(() =>
      useGenerationMonitor({
        pollIntervalMs: 1000,
      })
    )

    await act(async () => {
      await result.current.submitGenerationRequest('Duplicate guard test', 'glb')
    })

    // Attempt a duplicate submission while polling is active
    let duplicateResult
    await act(async () => {
      duplicateResult = await result.current.submitGenerationRequest('Second prompt', 'glb')
    })
    expect(duplicateResult).toBeNull()
    expect(globalThis.fetch).toHaveBeenCalledTimes(1)
  })
})
