import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Download,
  Eye,
  Search,
  Info,
  Trash2,
  AlertTriangle,
  Clock,
  X,
} from 'lucide-react'
import { useOptionalAssets } from '../../context/AssetContext.jsx'
import { useOptionalToast } from '../../context/ToastContext.jsx'
import {
  downloadModelAsset,
  getGenerationStatus,
  validateAndResolveModelUrl,
} from '../../services/generationService.js'
import {
  clearSessionJobRecords,
  deriveModelAvailability,
  formatDurationMs,
  markSessionJobExpiredRecord,
  readSessionJobs,
} from '../../utils/sessionHistory.js'
import AssetThumbnail from '../../components/AssetThumbnail/AssetThumbnail.jsx'
import { historyEmptyStageSvg } from '../../assets/visualAssets.js'
import './GenerationHistory.css'

const statusColors = {
  completed: 'green',
  processing: 'yellow',
  pending: 'purple',
  failed: 'red',
}

function GenerationHistory() {
  const navigate = useNavigate()
  const assetContext = useOptionalAssets()
  const toastContext = useOptionalToast()

  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [selectedJob, setSelectedJob] = useState(null)
  const [downloadingId, setDownloadingId] = useState(null)

  const sessionJobs = assetContext?.sessionJobs ?? readSessionJobs()
  const normalizedQuery = searchQuery.trim().toLowerCase()

  const filteredJobs = sessionJobs
    .filter((j) => statusFilter === 'all' || j.status === statusFilter)
    .filter(
      (j) =>
        !normalizedQuery ||
        String(j.prompt || '').toLowerCase().includes(normalizedQuery) ||
        String(j.job_id || '').toLowerCase().includes(normalizedQuery)
    )

  function notify(toast) {
    toastContext?.showToast?.(toast)
  }

  function handleMarkExpired(jobId, msg) {
    if (assetContext?.markSessionJobExpired) {
      assetContext.markSessionJobExpired(jobId, msg)
    } else {
      markSessionJobExpiredRecord(jobId, msg)
    }
  }

  async function handleOpenInViewer(job) {
    const resolved = validateAndResolveModelUrl(job.resolved_model_url || job.model_url)
    if (!resolved.valid) {
      handleMarkExpired(job.job_id, resolved.error)
      notify({
        title: 'Model Unavailable',
        message: resolved.error || 'No valid model_url available.',
        type: 'warning',
      })
      return
    }

    if (!job.is_mock && !resolved.url.startsWith('/models/')) {
      const statusCheck = await getGenerationStatus(job.job_id)
      if (statusCheck?.notFound) {
        handleMarkExpired(job.job_id, statusCheck.message)
        notify({
          title: 'Job Record Expired (404)',
          message: 'Backend in-memory storage no longer has this job (server may have restarted).',
          type: 'warning',
          duration: 6000,
        })
        return
      }
    }

    navigate('/create', {
      state: {
        asset: {
          ...job,
          isSessionJob: true,
          name: job.prompt?.slice(0, 28) || 'Generated Asset',
          modelUrl: resolved.url,
          resolved_model_url: resolved.url,
          format: String(job.output_format || 'glb').toUpperCase(),
        },
      },
    })
  }

  async function handleDownload(job) {
    if (downloadingId) return
    const targetUrl = job.resolved_model_url || job.model_url
    setDownloadingId(job.job_id)

    try {
      const result = await downloadModelAsset({
        modelUrl: targetUrl,
        prompt: job.prompt,
        jobId: job.job_id,
        format: job.output_format || 'glb',
      })
      notify({
        title: 'Download Complete',
        message: `Saved ${result.filename}`,
        type: 'success',
      })
    } catch (err) {
      if (err.status === 404) {
        handleMarkExpired(job.job_id, err.message)
      }
      notify({
        title: 'Download Failed',
        message: err.message || 'Unable to download asset.',
        type: 'error',
      })
    } finally {
      setDownloadingId(null)
    }
  }

  function handleClearHistory() {
    if (assetContext?.clearSessionJobs) {
      assetContext.clearSessionJobs()
    } else {
      clearSessionJobRecords()
    }
    notify({
      title: 'Session History Cleared',
      message: 'Cleared recent generation entries from this browser session.',
      type: 'info',
    })
  }

  return (
    <div className="history-page">
      <div className="history-header">
        <div>
          <h1 className="page-title">Generation History</h1>
          <p className="page-subtitle">
            Jobs tracked during the current browser session. The backend uses in-memory storage, so records do not persist across backend restarts.
          </p>
        </div>

        <div className="history-toolbar-actions">
          <div className="history-search-wrap">
            <Search size={13} />
            <input
              type="search"
              placeholder="Search prompts or Job ID…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search generation history"
            />
          </div>

          <select
            className="history-status-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
          </select>

          {sessionJobs.length > 0 && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={handleClearHistory}
            >
              <Trash2 size={13} />
              Clear Session
            </button>
          )}
        </div>
      </div>

      <div className="history-session-notice">
        <AlertTriangle size={14} />
        <span>
          Session-scoped log only: generated assets remain downloadable only while the backend server keeps them in memory.
        </span>
      </div>

      <div className="history-table-wrap card">
        {filteredJobs.length > 0 ? (
          <table className="history-table">
            <thead>
              <tr>
                <th>Job ID</th>
                <th>Original Prompt</th>
                <th>Status</th>
                <th>Format</th>
                <th>Availability</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredJobs.map((job) => {
                const canUseModel =
                  job.status === 'completed' &&
                  !job.expired &&
                  !job.model_url_error &&
                  Boolean(job.resolved_model_url || job.model_url)

                return (
                  <tr key={job.job_id} className="history-row">
                    <td className="history-mono" title={job.job_id}>
                      {job.job_id.length > 16 ? `${job.job_id.slice(0, 16)}…` : job.job_id}
                    </td>
                    <td className="history-prompt-cell">
                      <div className="history-asset-name">
                        <AssetThumbnail
                          asset={{
                            id: job.job_id,
                            name: job.prompt || 'Generation',
                            prompt: job.prompt || '',
                            status: job.status,
                            modelUrl: canUseModel
                              ? job.resolved_model_url || job.model_url
                              : null,
                          }}
                          variant="compact"
                        />
                        <span title={job.prompt}>
                          {job.prompt?.length > 55 ? `${job.prompt.slice(0, 55)}…` : job.prompt}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className={`badge badge-${statusColors[job.status] || 'purple'}`}>
                        {String(job.status || 'pending').charAt(0).toUpperCase() +
                          String(job.status || 'pending').slice(1)}
                      </span>
                    </td>
                    <td className="history-mono">
                      {String(job.output_format || 'glb').toUpperCase()}
                    </td>
                    <td>
                      <span
                        className={`history-avail-tag ${
                          job.expired
                            ? 'history-avail-expired'
                            : canUseModel
                            ? 'history-avail-ready'
                            : 'history-avail-muted'
                        }`}
                      >
                        {deriveModelAvailability(job)}
                      </span>
                    </td>
                    <td className="history-date">
                      <Clock size={11} style={{ marginRight: 4, verticalAlign: 'middle' }} />
                      {new Date(job.created_at).toLocaleString('en-US', {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </td>
                    <td>
                      <div className="history-actions">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          disabled={!canUseModel}
                          onClick={() => handleOpenInViewer(job)}
                          title="Open in 3D Viewer"
                          aria-label="Open in 3D Viewer"
                        >
                          <Eye size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => setSelectedJob(job)}
                          title="View Job Details"
                          aria-label="View Job Details"
                        >
                          <Info size={13} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          disabled={!canUseModel || downloadingId === job.job_id}
                          onClick={() => handleDownload(job)}
                          title="Download 3D Model"
                          aria-label="Download Model"
                        >
                          <Download size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        ) : (
          <div className="history-empty-state">
            <img
              src={historyEmptyStageSvg}
              alt="Empty generation history stage"
              className="history-empty-illustration"
            />
            <p>
              {normalizedQuery || statusFilter !== 'all'
                ? 'No session generation jobs match your filters.'
                : 'No generation jobs recorded in this session yet.'}
            </p>
          </div>
        )}
      </div>

      {selectedJob && (
        <div
          className="recent-info-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Job Details"
          onClick={() => setSelectedJob(null)}
        >
          <div className="recent-info-modal card" onClick={(e) => e.stopPropagation()}>
            <div className="recent-info-modal-header">
              <h4>Session Job Details</h4>
              <button
                type="button"
                className="btn btn-ghost btn-icon"
                onClick={() => setSelectedJob(null)}
                aria-label="Close job details"
              >
                <X size={15} />
              </button>
            </div>
            <div className="recent-info-modal-body">
              <div className="recent-info-row">
                <span>Job ID</span>
                <strong className="history-mono">{selectedJob.job_id}</strong>
              </div>
              <div className="recent-info-row">
                <span>Prompt</span>
                <strong>{selectedJob.prompt}</strong>
              </div>
              <div className="recent-info-row">
                <span>Status</span>
                <strong>{selectedJob.status}</strong>
              </div>
              <div className="recent-info-row">
                <span>Availability</span>
                <strong>{deriveModelAvailability(selectedJob)}</strong>
              </div>
              <div className="recent-info-row">
                <span>Output Format</span>
                <strong>{String(selectedJob.output_format || 'glb').toUpperCase()}</strong>
              </div>
              {typeof selectedJob.generationDurationMs === 'number' && (
                <div className="recent-info-row">
                  <span>Duration</span>
                  <strong>{formatDurationMs(selectedJob.generationDurationMs)}</strong>
                </div>
              )}
              {selectedJob.error_message && (
                <div className="recent-info-row">
                  <span>Error</span>
                  <strong className="text-red">{selectedJob.error_message}</strong>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default GenerationHistory
