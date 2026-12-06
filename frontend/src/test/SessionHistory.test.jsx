import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import RecentAssets from '../components/RecentAssets/RecentAssets.jsx'
import GenerationHistory from '../pages/GenerationHistory/GenerationHistory.jsx'
import { AssetProvider } from '../context/AssetContext.jsx'
import { ToastProvider } from '../context/ToastContext.jsx'
import {
  clearSessionJobRecords,
  upsertSessionJobRecord,
  formatDurationMs,
  formatFileSize,
} from '../utils/sessionHistory.js'

function renderWithProviders(ui) {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <AssetProvider>{ui}</AssetProvider>
      </ToastProvider>
    </MemoryRouter>
  )
}

describe('Day 6 – Session Generation History & Recent Assets', () => {
  const originalFetch = globalThis.fetch

  beforeEach(() => {
    clearSessionJobRecords()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    clearSessionJobRecords()
    globalThis.fetch = originalFetch
  })

  it('formats duration and file size helpers accurately only for valid inputs', () => {
    expect(formatDurationMs(4200)).toBe('4.2s')
    expect(formatDurationMs(65000)).toBe('1m 5s')
    expect(formatDurationMs(null)).toBeNull()
    expect(formatDurationMs(-5)).toBeNull()

    expect(formatFileSize(7676)).toBe('7.5 KB')
    expect(formatFileSize(2 * 1024 * 1024)).toBe('2.00 MB')
    expect(formatFileSize(null)).toBeNull()
  })

  it('displays session generation cards with Job ID, prompt, status, format, availability, and prompt search', async () => {
    upsertSessionJobRecord({
      job_id: 'job-session-111',
      prompt: 'Low poly medieval shield',
      status: 'completed',
      output_format: 'glb',
      created_at: '2026-12-06T10:00:00Z',
      updated_at: '2026-12-06T10:00:04Z',
      model_url: '/api/v1/generations/job-session-111/asset',
      resolved_model_url: 'http://localhost:8000/api/v1/generations/job-session-111/asset',
    })
    upsertSessionJobRecord({
      job_id: 'job-session-222',
      prompt: 'Steampunk brass telescope',
      status: 'processing',
      output_format: 'glb',
      created_at: '2026-12-06T10:02:00Z',
      updated_at: '2026-12-06T10:02:01Z',
    })

    const onPreview = vi.fn()
    renderWithProviders(<RecentAssets onPreview={onPreview} />)

    expect(screen.getByText(/Session Only \(In-Memory Backend\)/i)).toBeInTheDocument()
    expect(screen.getByText(/ID: job-session-111/i)).toBeInTheDocument()
    expect(screen.getByText(/Low poly medieval shield/i)).toBeInTheDocument()
    expect(screen.getByText(/Available in Session/i)).toBeInTheDocument()
    expect(screen.getByText(/4\.0s/i)).toBeInTheDocument()

    expect(screen.getByText(/ID: job-session-222/i)).toBeInTheDocument()
    expect(screen.getByText(/Generating…/i)).toBeInTheDocument()

    // Search recent prompts filters cleanly
    const searchInput = screen.getByRole('searchbox', { name: /Search recent prompts/i })
    fireEvent.change(searchInput, { target: { value: 'shield' } })

    expect(screen.getByText(/Low poly medieval shield/i)).toBeInTheDocument()
    expect(screen.queryByText(/Steampunk brass telescope/i)).not.toBeInTheDocument()

    // Open in Viewer checks backend status then invokes onPreview
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ job_id: 'job-session-111', status: 'completed' }),
    })

    const openBtn = screen.getAllByRole('button', { name: /Open in Viewer/i })[0]
    fireEvent.click(openBtn)

    await waitFor(() => {
      expect(onPreview).toHaveBeenCalledTimes(1)
    })
    expect(onPreview.mock.calls[0][0].resolved_model_url).toBe(
      'http://localhost:8000/api/v1/generations/job-session-111/asset'
    )
  })

  it('handles expired or missing backend job records (HTTP 404) gracefully without crashing', async () => {
    upsertSessionJobRecord({
      job_id: 'job-expired-404',
      prompt: 'Lost castle asset',
      status: 'completed',
      output_format: 'glb',
      created_at: '2026-12-06T09:00:00Z',
      updated_at: '2026-12-06T09:00:05Z',
      model_url: '/api/v1/generations/job-expired-404/asset',
      resolved_model_url: 'http://localhost:8000/api/v1/generations/job-expired-404/asset',
    })

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ detail: "Generation job with ID 'job-expired-404' not found." }),
    })

    const onPreview = vi.fn()
    renderWithProviders(<RecentAssets onPreview={onPreview} />)

    const openBtn = screen.getAllByRole('button', { name: /Open in Viewer/i })[0]
    fireEvent.click(openBtn)

    await waitFor(() => {
      expect(screen.getByText(/Expired \/ Missing \(404\)/i)).toBeInTheDocument()
    })
    expect(onPreview).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Download job-expired-404/i })).toBeDisabled()
  })

  it('renders GenerationHistory page with session disclaimer, info modal, and clear action', () => {
    upsertSessionJobRecord({
      job_id: 'job-hist-001',
      prompt: 'Crystal lantern prop',
      status: 'completed',
      output_format: 'glb',
      created_at: '2026-12-06T11:00:00Z',
      updated_at: '2026-12-06T11:00:03Z',
      model_url: '/api/v1/generations/job-hist-001/asset',
      resolved_model_url: 'http://localhost:8000/api/v1/generations/job-hist-001/asset',
    })

    renderWithProviders(<GenerationHistory />)

    expect(screen.getByText(/in-memory storage/i)).toBeInTheDocument()
    expect(screen.getByText(/Crystal lantern prop/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /View Job Details/i }))
    expect(screen.getByText(/Session Job Details/i)).toBeInTheDocument()
    expect(screen.getByText('3.0s')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Close job details/i }))
    fireEvent.click(screen.getByRole('button', { name: /Clear Session/i }))
    expect(screen.getByText(/No generation jobs recorded in this session yet/i)).toBeInTheDocument()
  })
})
