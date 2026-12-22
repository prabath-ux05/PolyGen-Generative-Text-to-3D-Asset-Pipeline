import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import CreateModel from '../pages/CreateModel/CreateModel.jsx'
import { AssetProvider } from '../context/AssetContext.jsx'
import { ToastProvider } from '../context/ToastContext.jsx'
import GenerationStatusPanel from '../components/GenerationStatus/GenerationStatusPanel.jsx'

vi.mock('../components/ModelViewer/ModelViewer.jsx', () => ({
  default: (props) => (
    <div data-testid="mock-viewer">
      <span data-testid="viewer-url">{props.modelUrl || 'EMPTY'}</span>
    </div>
  ),
}))

describe('Phase B quality mode separation & honest status UI', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.restoreAllMocks()
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('defaults to preview mode and sends quality_mode="high" when explicitly selected', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      json: async () => ({
        job_id: '550e8400-e29b-41d4-a716-446655440555',
        prompt: 'A futuristic electric hypercar',
        output_format: 'glb',
        quality_mode: 'high',
        generation_engine: 'remote_fal_trellis',
        is_synthetic: false,
        status: 'pending',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        error_message: null,
        model_url: null,
      }),
    })
    globalThis.fetch = fetchMock

    render(
      <MemoryRouter>
        <ToastProvider>
          <AssetProvider>
            <CreateModel />
          </AssetProvider>
        </ToastProvider>
      </MemoryRouter>
    )

    const previewBtn = screen.getByRole('button', { name: 'Preview (Procedural)' })
    const highBtn = screen.getByRole('button', { name: 'High Quality (Neural 3D)' })
    expect(previewBtn.getAttribute('aria-pressed')).toBe('true')
    expect(highBtn.getAttribute('aria-pressed')).toBe('false')

    fireEvent.click(highBtn)
    expect(highBtn.getAttribute('aria-pressed')).toBe('true')

    const textarea = screen.getByLabelText('3D model description prompt')
    fireEvent.change(textarea, { target: { value: 'A futuristic electric hypercar' } })
    fireEvent.click(screen.getByRole('button', { name: 'Generate 3D model' }))

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1)
    })
    const sentBody = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(sentBody.quality_mode).toBe('high')
    expect(sentBody.prompt).toBe('A futuristic electric hypercar')
  })

  it('displays honest backend engine label and stage_message without fake percentages', () => {
    render(
      <GenerationStatusPanel
        job={{
          job_id: '550e8400-e29b-41d4-a716-446655440777',
          prompt: 'A red hypercar',
          output_format: 'glb',
          quality_mode: 'high',
          generation_engine: 'remote_fal_trellis',
          is_synthetic: false,
          status: 'processing',
          stage_message: 'Reconstructing 3D mesh via TRELLIS',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }}
      />
    )

    expect(screen.getByTestId('generation-engine-label').textContent).toContain('Neural 3D (fal_trellis)')
    expect(screen.getByText('Reconstructing 3D mesh via TRELLIS')).toBeTruthy()
    expect(screen.queryByRole('progressbar')).toBeNull()
  })
})
