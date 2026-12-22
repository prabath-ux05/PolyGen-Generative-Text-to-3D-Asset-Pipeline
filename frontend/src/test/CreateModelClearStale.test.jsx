import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import CreateModel from '../pages/CreateModel/CreateModel.jsx'
import { AssetProvider } from '../context/AssetContext.jsx'
import { ToastProvider } from '../context/ToastContext.jsx'

vi.mock('../components/ModelViewer/ModelViewer.jsx', () => ({
  default: (props) => (
    <div data-testid="mock-viewer">
      <span data-testid="viewer-url">{props.modelUrl || 'EMPTY'}</span>
      <span data-testid="viewer-error">
        {props.externalError ? props.externalError.message : 'NONE'}
      </span>
    </div>
  ),
}))

describe('CreateModel stale model clearing', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    vi.restoreAllMocks()
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('clears the previous model immediately when a new generation is submitted', async () => {
    let resolveSubmit
    globalThis.fetch = vi.fn().mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSubmit = resolve
        })
    )

    render(
      <MemoryRouter>
        <ToastProvider>
          <AssetProvider>
            <CreateModel />
          </AssetProvider>
        </ToastProvider>
      </MemoryRouter>
    )

    expect(screen.getByTestId('viewer-url').textContent).toBe('/models/sample-polygen.glb')

    const textarea = screen.getByLabelText('3D model description prompt')
    fireEvent.change(textarea, { target: { value: 'A red sports car' } })
    fireEvent.click(screen.getByRole('button', { name: 'Generate 3D model' }))

    await waitFor(() => {
      expect(screen.getByTestId('viewer-url').textContent).toBe('EMPTY')
    })

    resolveSubmit({
      ok: true,
      status: 202,
      json: async () => ({
        job_id: '550e8400-e29b-41d4-a716-446655440999',
        prompt: 'A red sports car',
        output_format: 'glb',
        status: 'pending',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        error_message: null,
        model_url: null,
      }),
    })
  })

  it('clears the viewer and surfaces an error when generation fails on submit', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
      json: async () => ({ detail: 'Engine unavailable' }),
    })

    render(
      <MemoryRouter>
        <ToastProvider>
          <AssetProvider>
            <CreateModel />
          </AssetProvider>
        </ToastProvider>
      </MemoryRouter>
    )

    const textarea = screen.getByLabelText('3D model description prompt')
    fireEvent.change(textarea, { target: { value: 'A quantum banana' } })
    fireEvent.click(screen.getByRole('button', { name: 'Generate 3D model' }))

    await waitFor(() => {
      expect(screen.getByTestId('viewer-url').textContent).toBe('EMPTY')
      expect(screen.getByTestId('viewer-error').textContent).toContain('Engine unavailable')
    })
  })

  it('rejects a completed response whose model_url belongs to a different task ID', async () => {
    const taskId = '550e8400-e29b-41d4-a716-446655440aaa'
    const wrongId = '550e8400-e29b-41d4-a716-446655440bbb'
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      json: async () => ({
        job_id: taskId,
        prompt: 'A futuristic electric hypercar',
        output_format: 'glb',
        status: 'completed',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        error_message: null,
        model_url: `/api/v1/generations/${wrongId}/asset`,
      }),
    })

    render(
      <MemoryRouter>
        <ToastProvider>
          <AssetProvider>
            <CreateModel />
          </AssetProvider>
        </ToastProvider>
      </MemoryRouter>
    )

    const textarea = screen.getByLabelText('3D model description prompt')
    fireEvent.change(textarea, { target: { value: 'A futuristic electric hypercar' } })
    fireEvent.click(screen.getByRole('button', { name: 'Generate 3D model' }))

    await waitFor(() => {
      expect(screen.getByTestId('viewer-url').textContent).toBe('EMPTY')
      expect(screen.getByTestId('viewer-error').textContent).toContain('does not match the current generation task ID')
    })
  })
})
