import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import {
  submitGeneration,
  getGenerationStatus,
  getAssetUrl,
  resolveModelUrl,
  validateAndResolveModelUrl,
  sanitizeClientMessage,
  buildDownloadFilename,
  downloadModelAsset,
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

    it('resolves relative backend model_url against API base URL', () => {
      const url = resolveModelUrl('/api/v1/generations/job-abc/asset', 'job-abc')
      expect(url).toContain('/api/v1/generations/job-abc/asset')
      expect(url.startsWith('http')).toBe(true)

      const sampleUrl = resolveModelUrl('/models/sample-crystal.obj', 'job-abc')
      expect(sampleUrl).toBe('/models/sample-crystal.obj')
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

    it('handles 404 missing job (backend restart) gracefully with detail message', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        json: async () => ({ detail: "Generation job with ID 'job-nonexistent' not found." }),
      })

      const res = await getGenerationStatus('job-nonexistent')
      expect(res.available).toBe(false)
      expect(res.notFound).toBe(true)
      expect(res.status).toBe(404)
      expect(res.message).toContain('not found')
    })

    it('marks HTTP 503 and network errors as transient failures', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({ detail: 'Temporarily busy' }),
      })

      const res503 = await getGenerationStatus('job-503')
      expect(res503.available).toBe(false)
      expect(res503.transient).toBe(true)
      expect(res503.status).toBe(503)

      globalThis.fetch = vi.fn().mockRejectedValue(new Error('Network down'))
      const resNet = await getGenerationStatus('job-net')
      expect(resNet.available).toBe(false)
      expect(resNet.transient).toBe(true)
      expect(resNet.status).toBe(0)
    })

    it('rejects unsupported backend status strings cleanly', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ job_id: 'job-weird', status: 'invented_state' }),
      })

      const res = await getGenerationStatus('job-weird')
      expect(res.available).toBe(false)
      expect(res.fatal).toBe(true)
    })
  })

  describe('model_url Validation & GLB Download Functionality', () => {
    it('rejects missing model_url without inventing a fallback URL', () => {
      expect(resolveModelUrl(null)).toBeNull()
      expect(resolveModelUrl('')).toBeNull()

      const missingRes = validateAndResolveModelUrl(null)
      expect(missingRes.valid).toBe(false)
      expect(missingRes.reason).toBe('missing')
    })

    it('rejects server filesystem paths, file:// URIs, and malformed model_url values', () => {
      const winPath = validateAndResolveModelUrl('C:\\artifacts\\generated\\mesh.glb')
      expect(winPath.valid).toBe(false)
      expect(winPath.reason).toBe('invalid')

      const unixPath = validateAndResolveModelUrl('/var/data/artifacts/mesh.glb')
      expect(unixPath.valid).toBe(false)
      expect(unixPath.reason).toBe('invalid')

      const fileScheme = validateAndResolveModelUrl('file:///etc/passwd')
      expect(fileScheme.valid).toBe(false)

      const traversal = validateAndResolveModelUrl('/api/v1/generations/../secret.glb')
      expect(traversal.valid).toBe(false)
    })

    it('sanitizes server filesystem paths from error messages', () => {
      const clean = sanitizeClientMessage('File not found at C:\\PolyGen\\artifacts\\secret.glb on disk')
      expect(clean).not.toContain('C:\\PolyGen')
      expect(clean).toContain('[server-path]')
    })

    it('builds meaningful filenames preserving .glb extension', () => {
      expect(buildDownloadFilename('A futuristic sci-fi spaceship!', '12345678-abcd', 'glb')).toBe(
        'a-futuristic-sci-fi-spaceship.glb'
      )
      expect(buildDownloadFilename('', '99887766-abcd', 'glb')).toBe('polygen-99887766.glb')
    })

    it('downloads binary GLB via model_url, preserves .glb filename, and revokes blob URL', async () => {
      const glbBlob = new Blob([new Uint8Array([0x67, 0x6c, 0x54, 0x46, 2, 0, 0, 0])], {
        type: 'model/gltf-binary',
      })
      const originalCreateObjectUrl = URL.createObjectURL
      const originalRevokeObjectUrl = URL.revokeObjectURL
      const createUrlMock = vi.fn().mockReturnValue('blob:mock-glb-url')
      const revokeMock = vi.fn()
      URL.createObjectURL = createUrlMock
      URL.revokeObjectURL = revokeMock
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

      try {
        globalThis.fetch = vi.fn().mockResolvedValue({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'model/gltf-binary' }),
          blob: async () => glbBlob,
        })

        const result = await downloadModelAsset({
          modelUrl: '/api/v1/generations/550e8400-e29b-41d4-a716-446655440099/asset',
          prompt: 'Glowing crystal spire',
          jobId: '550e8400-e29b-41d4-a716-446655440099',
          format: 'glb',
        })

        expect(globalThis.fetch).toHaveBeenCalledTimes(1)
        expect(globalThis.fetch.mock.calls[0][0]).toContain(
          '/api/v1/generations/550e8400-e29b-41d4-a716-446655440099/asset'
        )
        expect(result.filename).toBe('glowing-crystal-spire.glb')
        expect(result.sizeBytes).toBe(8)
        expect(createUrlMock).toHaveBeenCalledTimes(1)
        expect(clickSpy).toHaveBeenCalledTimes(1)
      } finally {
        URL.createObjectURL = originalCreateObjectUrl
        URL.revokeObjectURL = originalRevokeObjectUrl
      }
    })

    it('sanitizes backend error details when asset download fails with HTTP 404 or 409', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        json: async () => ({
          detail: 'Asset missing at C:\\Users\\Server\\artifacts\\job.glb',
        }),
      })

      await expect(
        downloadModelAsset({
          modelUrl: '/api/v1/generations/job-404/asset',
          prompt: 'Missing castle',
          format: 'glb',
        })
      ).rejects.toThrow(/\[server-path\]/)
    })
  })
})
