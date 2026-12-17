import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Clock,
  Download,
  Eye,
  Info,
  CheckCircle,
  Loader,
  XCircle,
  Search,
  AlertTriangle,
  Box,
  X,
} from 'lucide-react'
import { mockRecentAssets } from '../../data/mockData.js'
import { useOptionalAssets } from '../../context/AssetContext.jsx'
import { useOptionalToast } from '../../context/ToastContext.jsx'
import {
  downloadModelAsset,
  getGenerationStatus,
  validateAndResolveModelUrl,
} from '../../services/generationService.js'
import {
  deriveModelAvailability,
  formatDurationMs,
  markSessionJobExpiredRecord,
  readSessionJobs,
} from '../../utils/sessionHistory.js'
import AssetThumbnail from '../AssetThumbnail/AssetThumbnail.jsx'
import './RecentAssets.css'

const statusConfig = {
  completed: { label: 'Completed', icon: CheckCircle, color: 'green' },
  processing: { label: 'Processing', icon: Loader, color: 'yellow' },
  pending: { label: 'Pending', icon: Clock, color: 'purple' },
  failed: { label: 'Failed', icon: XCircle, color: 'red' },
}

function formatDate(isoString) {
  if (!isoString) return 'Just now'
  try {
    const date = new Date(isoString)
    if (Number.isNaN(date.getTime())) return 'Just now'
    return date.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return 'Just now'
  }
}

function SessionJobCard({
  job,
  onOpenViewer,
  onViewInfo,
  onDownload,
  isDownloading,
}) {
  const status = statusConfig[job.status] || statusConfig.pending
  const StatusIcon = status.icon
  const availability = deriveModelAvailability(job)
  const canUseModel =
    job.status === 'completed' &&
    !job.expired &&
    !job.model_url_error &&
    Boolean(job.resolved_model_url || job.model_url)

  const thumbAsset = {
    id: job.job_id,
    name: job.prompt || 'Generated 3D Asset',
    prompt: job.prompt || '',
    status: job.status,
    modelUrl: canUseModel ? (job.resolved_model_url || job.model_url) : null,
  }

  return (
    <article
      className={`asset-card card card-hover session-job-card ${
        job.expired ? 'session-job-expired' : ''
      }`}
      data-testid={`session-job-card-${job.job_id}`}
    >
      <AssetThumbnail asset={thumbAsset} className="recent-card-thumb" />

      <div className="asset-info">
        <div className="asset-info-top">
          <div className="session-job-title-group">
            <span className="session-job-id" title={`Job ID: ${job.job_id}`}>
              ID: {job.job_id}
            </span>
            <span
              className={`session-availability-badge ${
                job.expired
                  ? 'avail-expired'
                  : canUseModel
                  ? 'avail-ready'
                  : 'avail-pending'
              }`}
            >
              {availability}
            </span>
          </div>
          <span className={`badge badge-${status.color}`}>
            <StatusIcon size={10} className={job.status === 'processing' ? 'spin-icon' : ''} />
            {status.label}
          </span>
        </div>

        <p className="asset-prompt session-job-prompt" title={job.prompt}>
          {job.prompt || 'Untitled 3D Generation'}
        </p>

        <div className="asset-meta">
          <span className="asset-format">
            {String(job.output_format || 'glb').toUpperCase()}
          </span>
          <span className="asset-date">
            <Clock size={11} />
            {formatDate(job.created_at)}
          </span>
          {typeof job.generationDurationMs === 'number' && (
            <span className="asset-polygons">
              {formatDurationMs(job.generationDurationMs)}
            </span>
          )}
        </div>

        {job.error_message && (
          <p className="session-job-error" role="status">
            <AlertTriangle size={12} />
            <span>{job.error_message}</span>
          </p>
        )}

        <div className="asset-footer session-job-footer">
          <button
            type="button"
            className="btn btn-primary btn-sm asset-action-btn"
            disabled={!canUseModel}
            onClick={() => onOpenViewer(job)}
            title={
              canUseModel
                ? 'Open generated GLB model in 3D viewer'
                : 'Model unavailable until generation completes'
            }
          >
            <Eye size={13} />
            Open in Viewer
          </button>

          <button
            type="button"
            className="btn btn-ghost btn-sm asset-action-btn"
            onClick={() => onViewInfo(job)}
            aria-label={`View model info for ${job.job_id}`}
          >
            <Info size={13} />
            Info
          </button>

          <button
            type="button"
            className="btn btn-secondary btn-sm asset-action-btn"
            disabled={!canUseModel || isDownloading}
            onClick={() => onDownload(job)}
            aria-label={`Download ${job.job_id}`}
            title={
              canUseModel
                ? 'Download generated GLB asset'
                : 'Download unavailable'
            }
          >
            <Download size={13} />
          </button>
        </div>
      </div>
    </article>
  )
}

function SampleAssetCard({ asset, onPreview, onViewInfo }) {
  const status = statusConfig[asset.status] || statusConfig.completed
  const StatusIcon = status.icon

  return (
    <div className="asset-card card card-hover">
      <AssetThumbnail asset={asset} className="recent-card-thumb">
        {asset.status === 'processing' && (
          <div className="asset-thumb-overlay">
            <Loader size={20} className="asset-loading-spinner" />
          </div>
        )}
      </AssetThumbnail>

      <div className="asset-info">
        <div className="asset-info-top">
          <h3 className="asset-name">{asset.name}</h3>
          <span className="sample-showcase-tag">Sample</span>
        </div>

        <p className="asset-prompt">{asset.prompt}</p>

        <div className="asset-meta">
          <span className={`badge badge-${status.color}`}>
            <StatusIcon size={10} className={asset.status === 'processing' ? 'spin-icon' : ''} />
            {status.label}
          </span>
          {asset.format !== '—' && <span className="asset-format">{asset.format}</span>}
          {asset.polygons !== '—' && asset.polygons && (
            <span className="asset-polygons">{asset.polygons} polys</span>
          )}
        </div>

        <div className="asset-footer">
          <span className="asset-date">
            <Clock size={11} />
            {formatDate(asset.createdAt)}
          </span>
          {asset.status === 'completed' && (
            <div className="asset-actions">
              <button
                type="button"
                className="btn btn-ghost btn-sm asset-action-btn"
                aria-label="Preview"
                onClick={() => onPreview && onPreview(asset)}
              >
                <Eye size={13} />
                Open in Viewer
              </button>
              {onViewInfo && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm asset-action-btn"
                  aria-label="View Info"
                  onClick={() => onViewInfo(asset)}
                >
                  <Info size={13} />
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function RecentAssets({
  limit = 6,
  searchQuery: externalSearch = '',
  viewMode = 'grid',
  onPreview,
}) {
  const navigate = useNavigate()
  const assetContext = useOptionalAssets()
  const toastContext = useOptionalToast()

  const [filter, setFilter] = useState('all')
  const [promptSearch, setPromptSearch] = useState('')
  const [selectedInfoItem, setSelectedInfoItem] = useState(null)
  const [downloadingJobId, setDownloadingJobId] = useState(null)

  const filters = ['all', 'completed', 'processing', 'pending', 'failed']
  const sessionJobs = assetContext?.sessionJobs ?? readSessionJobs()
  const sampleAssets = assetContext?.assets ?? mockRecentAssets
  const normalizedQuery = (externalSearch || promptSearch).trim().toLowerCase()

  const filteredSessionJobs = sessionJobs
    .filter((j) => filter === 'all' || j.status === filter)
    .filter(
      (j) =>
        !normalizedQuery ||
        String(j.prompt || '').toLowerCase().includes(normalizedQuery) ||
        String(j.job_id || '').toLowerCase().includes(normalizedQuery)
    )
    .slice(0, limit)

  const filteredSamples = sampleAssets
    .filter((a) => filter === 'all' || a.status === filter)
    .filter(
      (a) =>
        !normalizedQuery ||
        String(a.name || '').toLowerCase().includes(normalizedQuery) ||
        String(a.prompt || '').toLowerCase().includes(normalizedQuery)
    )
    .slice(0, limit)

  function notify(toast) {
    toastContext?.showToast?.(toast)
  }

  function handleMarkExpired(jobId, message) {
    if (assetContext?.markSessionJobExpired) {
      assetContext.markSessionJobExpired(jobId, message)
    } else {
      markSessionJobExpiredRecord(jobId, message)
    }
  }

  async function handleOpenSessionJob(job) {
    const rawUrl = job.resolved_model_url || job.model_url
    const resolved = validateAndResolveModelUrl(rawUrl)
    if (!resolved.valid) {
      handleMarkExpired(job.job_id, resolved.error)
      notify({
        title: 'Model Unavailable',
        message: resolved.error || 'No valid model_url available for this job.',
        type: 'warning',
      })
      return
    }

    // Verify backend in-memory record hasn't expired if this is a live backend URL
    if (!job.is_mock && !resolved.url.startsWith('/models/')) {
      const check = await getGenerationStatus(job.job_id)
      if (check?.notFound) {
        handleMarkExpired(job.job_id, check.message)
        notify({
          title: 'Job Record Expired (404)',
          message: 'This job is no longer in backend memory (the server may have restarted).',
          type: 'warning',
          duration: 6000,
        })
        return
      }
    }

    const previewPayload = {
      ...job,
      isSessionJob: true,
      name: job.prompt?.slice(0, 28) || 'Generated Asset',
      modelUrl: resolved.url,
      resolved_model_url: resolved.url,
      format: String(job.output_format || 'glb').toUpperCase(),
    }

    if (onPreview) {
      onPreview(previewPayload)
    } else {
      navigate('/create', { state: { asset: previewPayload } })
    }
  }

  async function handleDownloadSessionJob(job) {
    if (downloadingJobId) return
    const targetUrl = job.resolved_model_url || job.model_url
    setDownloadingJobId(job.job_id)
    notify({
      title: 'Downloading Asset…',
      message: `Fetching ${String(job.output_format || 'glb').toUpperCase()} model…`,
      type: 'info',
    })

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
        message: err.message || 'Unable to download asset from backend.',
        type: 'error',
      })
    } finally {
      setDownloadingJobId(null)
    }
  }

  function handlePreviewSample(asset) {
    if (onPreview) {
      onPreview(asset)
    } else {
      navigate('/create', { state: { asset } })
    }
  }

  return (
    <section className="recent-assets" aria-label="Recent Generations">
      <div className="recent-assets-header">
        <div>
          <div className="recent-title-row">
            <h2 className="section-title">Recent Generations</h2>
            <span
              className="session-scope-badge"
              title="Backend uses in-memory storage; jobs remain available only while backend session is active."
            >
              Session Only (In-Memory Backend)
            </span>
          </div>
          <p className="recent-assets-count">
            {filteredSessionJobs.length} session job{filteredSessionJobs.length === 1 ? '' : 's'}
            {filteredSamples.length > 0 ? ` · ${filteredSamples.length} sample previews` : ''}
          </p>
        </div>

        <div className="recent-controls-group">
          <div className="recent-search-box">
            <Search size={13} className="recent-search-icon" />
            <input
              type="search"
              className="recent-search-input"
              placeholder="Search recent prompts or Job ID…"
              value={promptSearch}
              onChange={(e) => setPromptSearch(e.target.value)}
              aria-label="Search recent prompts"
            />
          </div>

          <div className="recent-assets-filters" role="group" aria-label="Filter recent generations">
            {filters.map((f) => (
              <button
                key={f}
                type="button"
                className={`recent-filter-btn ${filter === f ? 'recent-filter-active' : ''}`}
                onClick={() => setFilter(f)}
              >
                {f.charAt(0).toUpperCase() + f.slice(1)}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* ── Current Session Generation Jobs ── */}
      {filteredSessionJobs.length > 0 ? (
        <div className="recent-session-section">
          <h3 className="recent-subsection-title">Current Session Jobs</h3>
          <div className={`recent-assets-grid ${viewMode === 'list' ? 'recent-assets-list' : ''}`}>
            {filteredSessionJobs.map((job) => (
              <SessionJobCard
                key={job.job_id}
                job={job}
                onOpenViewer={handleOpenSessionJob}
                onViewInfo={setSelectedInfoItem}
                onDownload={handleDownloadSessionJob}
                isDownloading={downloadingJobId === job.job_id}
              />
            ))}
          </div>
        </div>
      ) : (
        <div className="recent-session-empty">
          <Box size={18} />
          <span>
            {normalizedQuery
              ? 'No session generation jobs match your prompt search.'
              : 'No generation jobs submitted in this session yet. Submit a prompt above to track it here.'}
          </span>
        </div>
      )}

      {/* ── Sample Reference Assets (Demo) ── */}
      {filteredSamples.length > 0 && (
        <div className="recent-samples-section">
          <h3 className="recent-subsection-title">Sample Showcase Assets (Demo)</h3>
          <div className={`recent-assets-grid ${viewMode === 'list' ? 'recent-assets-list' : ''}`}>
            {filteredSamples.map((asset) => (
              <SampleAssetCard
                key={asset.id}
                asset={asset}
                onPreview={handlePreviewSample}
                onViewInfo={setSelectedInfoItem}
              />
            ))}
          </div>
        </div>
      )}

      {filteredSessionJobs.length === 0 && filteredSamples.length === 0 && (
        <div className="recent-assets-empty">
          <p>No {filter !== 'all' ? filter : ''} assets match your search.</p>
        </div>
      )}

      {/* ── Quick Asset / Job Info Drawer Modal ── */}
      {selectedInfoItem && (
        <div
          className="recent-info-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Generation Information"
          onClick={() => setSelectedInfoItem(null)}
        >
          <div className="recent-info-modal card" onClick={(e) => e.stopPropagation()}>
            <div className="recent-info-modal-header">
              <h4>Generation Details</h4>
              <button
                type="button"
                className="btn btn-ghost btn-icon"
                onClick={() => setSelectedInfoItem(null)}
                aria-label="Close details"
              >
                <X size={15} />
              </button>
            </div>
            <div className="recent-info-modal-body">
              <div className="recent-info-row">
                <span>Job / Asset ID</span>
                <strong className="history-mono">
                  {selectedInfoItem.job_id || selectedInfoItem.generationId || selectedInfoItem.id}
                </strong>
              </div>
              <div className="recent-info-row">
                <span>Prompt</span>
                <strong>{selectedInfoItem.prompt}</strong>
              </div>
              <div className="recent-info-row">
                <span>Status</span>
                <strong>{selectedInfoItem.status}</strong>
              </div>
              <div className="recent-info-row">
                <span>Format</span>
                <strong>
                  {String(selectedInfoItem.output_format || selectedInfoItem.format || 'GLB').toUpperCase()}
                </strong>
              </div>
              <div className="recent-info-row">
                <span>Created</span>
                <strong>{formatDate(selectedInfoItem.created_at || selectedInfoItem.createdAt)}</strong>
              </div>
              {selectedInfoItem.job_id && (
                <div className="recent-info-row">
                  <span>Availability</span>
                  <strong>{deriveModelAvailability(selectedInfoItem)}</strong>
                </div>
              )}
              {typeof selectedInfoItem.generationDurationMs === 'number' && (
                <div className="recent-info-row">
                  <span>Generation Duration</span>
                  <strong>{formatDurationMs(selectedInfoItem.generationDurationMs)}</strong>
                </div>
              )}
              {selectedInfoItem.error_message && (
                <div className="recent-info-row">
                  <span>Error</span>
                  <strong className="text-red">{selectedInfoItem.error_message}</strong>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

export default RecentAssets
