import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import {
  submitGeneration,
  getGenerationStatus,
  getAssetUrl,
  getApiBaseUrl,
  validatePrompt,
  BadRequestError,
  ValidationError,
  ServiceUnavailableError,
  NetworkError,
  GenerationApiError,
  MAX_PROMPT_LENGTH,
} from '../services/generationService.js'

describe('GenerationService API Layer', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.restoreAllMocks()
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  describe('Prompt Validation', () => {
    it('validates a normal prompt', () => {
      const res = validatePrompt('A medieval stone castle with tall towers')
      expect(res.valid).toBe(true)
      expect(res.sanitized).toBe('A medieval stone castle with tall towers')
    })

    it('rejects empty or whitespace prompt', () => {
      expect(validatePrompt('').valid).toBe(false)
      expect(validatePrompt('   ').valid).toBe(false)
      expect(validatePrompt(null).valid).toBe(false)
      expect(validatePrompt(undefined).valid).toBe(false)
    })

    it('rejects prompt exceeding 1000 characters', () => {
      const longPrompt = 'x'.repeat(MAX_PROMPT_LENGTH + 1)
      const res = validatePrompt(longPrompt)
      expect(res.valid).toBe(false)
      expect(res.error).toContain('1000')
    })
  })

  describe('Backend URL and Asset URL helpers', () => {
    it('resolves base URL with fallback to http://localhost:8000', () => {
      const baseUrl = getApiBaseUrl()
      expect(baseUrl).toBeDefined()
      expect(typeof baseUrl).toBe('string')
    })

    it('resolves asset download URL using job_id', () => {
      const jobId = '8f3a5b2c-1234-5678-9abc-def012345678'
      const assetUrl = getAssetUrl(jobId)
      expect(assetUrl).toContain(`/api/v1/generations/${jobId}/asset`)
    })
  })

  describe('submitGeneration()', () => {
    it('successfully submits valid prompt and returns 202 Accepted job payload', async () => {
      const mockResponse = {
        job_id: '550e8400-e29b-41d4-a716-446655440000',
        prompt: 'Futuristic sci-fi spacecraft',
        output_format: 'glb',
        status: 'pending',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        model_url: null,
        error_message: null,
      }

      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 202,
        json: async () => mockResponse,
      })

      const result = await submitGeneration({
        prompt: 'Futuristic sci-fi spacecraft',
        outputFormat: 'glb',
      })

      expect(globalThis.fetch).toHaveBeenCalledTimes(1)
      const [url, options] = globalThis.fetch.mock.calls[0]
      expect(url).toContain('/api/v1/generations')
      expect(options.method).toBe('POST')
      expect(JSON.parse(options.body)).toEqual({
        prompt: 'Futuristic sci-fi spacecraft',
        output_format: 'glb',
      })
      expect(result.job_id).toBe(mockResponse.job_id)
      expect(result.status).toBe('pending')
    })

    it('throws BadRequestError when backend returns HTTP 400', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ detail: 'Malformed generation payload.' }),
      })

      await expect(
        submitGeneration({ prompt: 'Test object', outputFormat: 'glb' })
      ).rejects.toThrow(BadRequestError)
    })

    it('throws ValidationError when backend returns HTTP 422', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({ detail: [{ msg: 'String should have at least 1 character' }] }),
      })

      await expect(
        submitGeneration({ prompt: 'Valid local prompt', outputFormat: 'glb' })
      ).rejects.toThrow(ValidationError)
    })

    it('throws ServiceUnavailableError when backend returns HTTP 503', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({ detail: 'Text-to-3D generation engine is not yet integrated.' }),
      })

      await expect(
        submitGeneration({ prompt: 'Test object', outputFormat: 'glb' })
      ).rejects.toThrow(ServiceUnavailableError)
    })

    it('throws NetworkError when fetch throws network failure', async () => {
      globalThis.fetch = vi.fn().mockRejectedValue(new Error('Failed to fetch'))

      await expect(
        submitGeneration({ prompt: 'Test object', outputFormat: 'glb' })
      ).rejects.toThrow(NetworkError)
    })

    it('throws GenerationApiError when backend returns non-JSON body', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => {
          throw new Error('Invalid JSON syntax')
        },
      })

      await expect(
        submitGeneration({ prompt: 'Valid prompt text', outputFormat: 'glb' })
      ).rejects.toThrow(GenerationApiError)
    })
  })

  describe('getGenerationStatus()', () => {
    it('retrieves status for a given job_id', async () => {
      const mockStatusData = {
        job_id: 'job-12345',
        status: 'processing',
        model_url: null,
      }

      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => mockStatusData,
      })

      const res = await getGenerationStatus('job-12345')
      expect(res.available).toBe(true)
      expect(res.data.status).toBe('processing')
    })

    it('handles 404 or unmounted status endpoints gracefully', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
      })

      const res = await getGenerationStatus('job-nonexistent')
      expect(res.available).toBe(false)
      expect(res.status).toBe(404)
    })
  })
})
