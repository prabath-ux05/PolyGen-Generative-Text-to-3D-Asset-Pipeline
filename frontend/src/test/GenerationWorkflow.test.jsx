import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import Dashboard from '../pages/Dashboard/Dashboard.jsx'
import CreateModel from '../pages/CreateModel/CreateModel.jsx'
import MyAssets from '../pages/MyAssets/MyAssets.jsx'
import { AssetProvider } from '../context/AssetContext.jsx'
import { ToastProvider } from '../context/ToastContext.jsx'
import { getApiBaseUrl } from '../services/generationService.js'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const viewerRenderCalls = []

// Capture props passed to ModelViewer across the complete workflow without needing WebGL in jsdom
vi.mock('../components/ModelViewer/ModelViewer.jsx', () => ({
  default: (props) => {
    viewerRenderCalls.push({
      modelUrl: props.modelUrl,
      externalError: props.externalError,
      canDownload: props.canDownload,
      isDownloading: props.isDownloading,
      generationId: props.generationId,
      assetName: props.assetName,
    })
    return (
      <div data-testid="workflow-model-viewer">
        <span data-testid="viewer-model-url">{props.modelUrl || 'EMPTY'}</span>
        <span data-testid="viewer-external-error">
          {props.externalError ? props.externalError.message : 'NONE'}
        </span>
        <span data-testid="viewer-can-download">{String(Boolean(props.canDownload))}</span>
      </div>
    )
  },
}))

function jsonResp(body, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  })
}

function renderDashboardApp() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Dashboard />
      </ToastProvider>
    </MemoryRouter>
  )
}

describe('End-to-End Generation Workflow: Prompt -> Polling -> model_url -> Viewer -> Download', () => {
  const originalFetch = globalThis.fetch
  const originalCreateObjectUrl = URL.createObjectURL
  const originalRevokeObjectUrl = URL.revokeObjectURL

  beforeEach(() => {
    viewerRenderCalls.length = 0
    window.sessionStorage.clear()
    window.localStorage.clear()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.useRealTimers()
    globalThis.fetch = originalFetch
    URL.createObjectURL = originalCreateObjectUrl
    URL.revokeObjectURL = originalRevokeObjectUrl
  })

  it('keeps download disabled before completion, never loads before completed, then resolves model_url into viewer and downloads GLB', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440123'
    const glbPath = path.resolve(__dirname, '../../public/models/sample-polygen.glb')
    const glbBytes = fs.readFileSync(glbPath)
    const realGlbBlob = new Blob([glbBytes], { type: 'model/gltf-binary' })

    const createObjectUrlSpy = vi.fn().mockReturnValue('blob:generated-glb')
    URL.createObjectURL = createObjectUrlSpy
    URL.revokeObjectURL = vi.fn()
    const linkClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    let statusCallCount = 0
    globalThis.fetch = vi.fn().mockImplementation((url, options) => {
      if (url.endsWith('/api/v1/generations') && options?.method === 'POST') {
        return jsonResp(
          {
            job_id: jobId,
            prompt: 'A futuristic sci-fi spaceship',
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-03T18:00:00Z',
            updated_at: '2026-12-03T18:00:00Z',
            model_url: null,
            error_message: null,
          },
          202
        )
      }

      if (url.endsWith(`/api/v1/generations/${jobId}`) && options?.method === 'GET') {
        statusCallCount += 1
        if (statusCallCount === 1) {
          return jsonResp({
            job_id: jobId,
            prompt: 'A futuristic sci-fi spaceship',
            output_format: 'glb',
            status: 'processing',
            created_at: '2026-12-03T18:00:00Z',
            updated_at: '2026-12-03T18:00:02Z',
            model_url: null,
          })
        }
        return jsonResp({
          job_id: jobId,
          prompt: 'A futuristic sci-fi spaceship',
          output_format: 'glb',
          status: 'completed',
          created_at: '2026-12-03T18:00:00Z',
          updated_at: '2026-12-03T18:00:04Z',
          model_url: `/api/v1/generations/${jobId}/asset`,
        })
      }

      if (url.endsWith(`/api/v1/generations/${jobId}/asset`)) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'model/gltf-binary' }),
          blob: async () => realGlbBlob,
        })
      }

      return jsonResp({ detail: 'Unexpected URL' }, 404)
    })

    renderDashboardApp()

    // 1. Initially shows test sample GLB, and Download GLB is strictly disabled before completion
    expect(screen.getByTestId('viewer-model-url').textContent).toBe('/models/sample-polygen.glb')
    const headerDownloadBtn = screen.getByRole('button', { name: /Download GLB/i })
    expect(headerDownloadBtn).toBeDisabled()
    expect(screen.getByTestId('viewer-can-download').textContent).toBe('false')

    // 2. Submit natural-language prompt
    const textarea = screen.getByRole('textbox', { name: /3d model description prompt/i })
    fireEvent.change(textarea, { target: { value: 'A futuristic sci-fi spaceship' } })
    fireEvent.click(screen.getByRole('button', { name: /generate 3d/i }))

    // 3. Pending state -> Job ID displayed, viewer still has NOT loaded generated model, download still disabled
    await waitFor(() => {
      expect(screen.getAllByText(new RegExp(`ID: ${jobId}`)).length).toBeGreaterThanOrEqual(1)
    })
    expect(screen.getByTestId('viewer-model-url').textContent).toBe('/models/sample-polygen.glb')
    expect(headerDownloadBtn).toBeDisabled()

    // 4. Wait for status monitoring -> processing -> completed -> resolved model_url passed to viewer
    await waitFor(
      () => {
        expect(screen.getByTestId('viewer-model-url').textContent).toBe(
          `${getApiBaseUrl()}/api/v1/generations/${jobId}/asset`
        )
      },
      { timeout: 7000 }
    )

    // 5. Download is now enabled after completion!
    expect(headerDownloadBtn).not.toBeDisabled()
    expect(screen.getByTestId('viewer-can-download').textContent).toBe('true')

    // 6. Trigger download using backend model_url
    fireEvent.click(headerDownloadBtn)

    await waitFor(() => {
      expect(createObjectUrlSpy).toHaveBeenCalledTimes(1)
      expect(linkClickSpy).toHaveBeenCalledTimes(1)
    })

    // Confirm asset endpoint was fetched with real model_url
    const assetFetchCall = globalThis.fetch.mock.calls.find(([reqUrl]) =>
      reqUrl.endsWith(`/api/v1/generations/${jobId}/asset`)
    )
    expect(assetFetchCall).toBeDefined()
  }, 12000)

  it('handles completed response with missing model_url without falling back to sample GLB', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440999'

    globalThis.fetch = vi.fn().mockImplementation((url, options) => {
      if (url.endsWith('/api/v1/generations') && options?.method === 'POST') {
        return jsonResp(
          {
            job_id: jobId,
            prompt: 'Broken asset response',
            output_format: 'glb',
            status: 'completed',
            created_at: '2026-12-03T18:00:00Z',
            updated_at: '2026-12-03T18:00:00Z',
            model_url: null,
          },
          200
        )
      }
      return jsonResp({}, 404)
    })

    renderDashboardApp()

    const textarea = screen.getByRole('textbox', { name: /3d model description prompt/i })
    fireEvent.change(textarea, { target: { value: 'Broken asset response' } })
    fireEvent.click(screen.getByRole('button', { name: /generate 3d/i }))

    await waitFor(() => {
      expect(screen.getByText(/Generated Asset URL Unavailable/i)).toBeInTheDocument()
    })

    // Sample GLB must be cleared (replaced with error state, not treated as generated asset)
    expect(screen.getByTestId('viewer-model-url').textContent).toBe('EMPTY')
    expect(screen.getByTestId('viewer-external-error').textContent).toMatch(/did not return a model_url/i)
    expect(screen.getByRole('button', { name: /Download GLB/i })).toBeDisabled()
  })

  it('completes generation on CreateModel (GLB-only) and integrates completed GLB download into MyAssets', async () => {
    const jobId = '550e8400-e29b-41d4-a716-446655440777'
    const glbPath = path.resolve(__dirname, '../../public/models/sample-polygen.glb')
    const glbBytes = fs.readFileSync(glbPath)
    // Verify test payload starts with binary glTF magic header 'glTF'
    expect(glbBytes.subarray(0, 4).toString('ascii')).toBe('glTF')
    const realGlbBlob = new Blob([glbBytes], { type: 'model/gltf-binary' })

    const createObjectUrlSpy = vi.fn().mockReturnValue('blob:created-glb')
    URL.createObjectURL = createObjectUrlSpy
    URL.revokeObjectURL = vi.fn()
    const linkClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    let statusCallCount = 0
    globalThis.fetch = vi.fn().mockImplementation((url, options) => {
      if (url.endsWith('/api/v1/generations') && options?.method === 'POST') {
        const body = JSON.parse(options.body)
        expect(body.output_format).toBe('glb')
        return jsonResp(
          {
            job_id: jobId,
            prompt: body.prompt,
            output_format: 'glb',
            status: 'pending',
            created_at: '2026-12-08T12:00:00Z',
            updated_at: '2026-12-08T12:00:00Z',
            model_url: null,
          },
          202
        )
      }

      if (url.endsWith(`/api/v1/generations/${jobId}`)) {
        statusCallCount += 1
        if (statusCallCount === 1) {
          return jsonResp({
            job_id: jobId,
            prompt: 'A detailed architectural building.',
            output_format: 'glb',
            status: 'processing',
            created_at: '2026-12-08T12:00:00Z',
            updated_at: '2026-12-08T12:00:02Z',
            model_url: null,
          })
        }
        return jsonResp({
          job_id: jobId,
          prompt: 'A detailed architectural building.',
          output_format: 'glb',
          status: 'completed',
          created_at: '2026-12-08T12:00:00Z',
          updated_at: '2026-12-08T12:00:05Z',
          model_url: `/api/v1/generations/${jobId}/asset`,
        })
      }

      if (url.endsWith(`/api/v1/generations/${jobId}/asset`)) {
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: { get: () => 'model/gltf-binary' },
          blob: async () => realGlbBlob,
        })
      }

      return jsonResp({ detail: 'Unexpected URL' }, 404)
    })

    const { unmount } = render(
      <MemoryRouter>
        <AssetProvider>
          <ToastProvider>
            <CreateModel />
          </ToastProvider>
        </AssetProvider>
      </MemoryRouter>
    )

    expect(screen.getByRole('heading', { level: 1, name: /Create 3D Models with AI/i })).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Describe the 3D model you want to create...')).toBeInTheDocument()

    // Ensure studio config only exposes GLB (no OBJ/FBX/STL format options)
    expect(screen.queryByRole('button', { name: /^FBX$/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^STL$/i })).not.toBeInTheDocument()

    const textarea = screen.getByPlaceholderText('Describe the 3D model you want to create...')
    fireEvent.change(textarea, { target: { value: 'A detailed architectural building.' } })
    fireEvent.click(screen.getByRole('button', { name: /generate 3d/i }))

    await waitFor(
      () => {
        expect(screen.getByTestId('viewer-model-url').textContent).toBe(
          `${getApiBaseUrl()}/api/v1/generations/${jobId}/asset`
        )
      },
      { timeout: 7000 }
    )

    // Switch to My Assets and verify session-generated GLB appears and downloads cleanly
    unmount()
    render(
      <MemoryRouter>
        <AssetProvider>
          <ToastProvider>
            <MyAssets />
          </ToastProvider>
        </AssetProvider>
      </MemoryRouter>
    )

    expect(screen.getByText(/Session-generated models use in-memory backend storage/i)).toBeInTheDocument()
    expect(screen.getByText(new RegExp(`ID: ${jobId}`))).toBeInTheDocument()
    expect(screen.getAllByText(/A detailed architectural building\./i).length).toBeGreaterThanOrEqual(1)

    const assetDownloadBtn = screen.getByRole('button', {
      name: /Download A detailed architectural building\./i,
    })
    fireEvent.click(assetDownloadBtn)

    await waitFor(() => {
      expect(createObjectUrlSpy).toHaveBeenCalledTimes(1)
      expect(linkClickSpy).toHaveBeenCalledTimes(1)
    })
  }, 12000)

  it('surfaces backend failed status and network errors without breaking retry or MyAssets state', async () => {
    const failedJobId = '550e8400-e29b-41d4-a716-446655440888'

    globalThis.fetch = vi
      .fn()
      // First submit -> network interruption
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      // Second submit -> accepted (202), then fails during pipeline
      .mockImplementation((url, options) => {
        if (url.endsWith('/api/v1/generations') && options?.method === 'POST') {
          return jsonResp(
            {
              job_id: failedJobId,
              prompt: 'Broken mesh prompt',
              output_format: 'glb',
              status: 'pending',
              created_at: '2026-12-08T12:10:00Z',
              updated_at: '2026-12-08T12:10:00Z',
              model_url: null,
            },
            202
          )
        }
        if (url.endsWith(`/api/v1/generations/${failedJobId}`)) {
          return jsonResp({
            job_id: failedJobId,
            prompt: 'Broken mesh prompt',
            output_format: 'glb',
            status: 'failed',
            created_at: '2026-12-08T12:10:00Z',
            updated_at: '2026-12-08T12:10:03Z',
            error_message: 'Geometry synthesis failed during mesh validation.',
            model_url: null,
          })
        }
        return jsonResp({}, 404)
      })

    render(
      <MemoryRouter>
        <AssetProvider>
          <ToastProvider>
            <Dashboard />
          </ToastProvider>
        </AssetProvider>
      </MemoryRouter>
    )

    const textarea = screen.getByRole('textbox', { name: /3d model description prompt/i })
    fireEvent.change(textarea, { target: { value: 'Broken mesh prompt' } })
    fireEvent.click(screen.getByRole('button', { name: /generate 3d/i }))

    await waitFor(() => {
      expect(screen.getByText(/Unable to connect to PolyGen backend API/i)).toBeInTheDocument()
    })

    // Retry backend request -> succeeds in 202 then polls -> failed status
    fireEvent.click(screen.getByRole('button', { name: /retry backend request/i }))

    await waitFor(
      () => {
        expect(
          screen.getAllByText(/Geometry synthesis failed during mesh validation\./i).length
        ).toBeGreaterThanOrEqual(1)
      },
      { timeout: 6000 }
    )
    expect(screen.getByRole('button', { name: /Download GLB/i })).toBeDisabled()
  }, 12000)
})
