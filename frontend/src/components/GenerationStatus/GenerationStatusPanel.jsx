import {
  Clock,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Loader2,
  X,
  Play,
  RotateCcw,
  Box,
  Eye,
  Info,
  Download,
  RefreshCw,
  WifiOff,
} from 'lucide-react'
import { GenerationJobStatus } from '../../services/generationService.js'
import './GenerationStatusPanel.css'

function formatTimestamp(isoString) {
  if (!isoString) return 'Just now'
  try {
    const d = new Date(isoString)
    if (Number.isNaN(d.getTime())) return 'Just now'
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return 'Just now'
  }
}

export function GenerationStatusPanel({
  job,
  isPolling = false,
  isDownloading = false,
  pollingNotice = null,
  pollingError = null,
  downloadError = null,
  onRetryPolling,
  onDismiss,
  onViewIn3D,
  onSimulatePipeline,
  onRetry,
  onDownload,
}) {
  if (!job) return null

  const normalizedStatus = String(job.status || GenerationJobStatus.PENDING).toLowerCase()
  const isUnavailable =
    Boolean(job.isServiceUnavailable) ||
    normalizedStatus === 'unavailable' ||
    job.status === 503
  const isFailed = normalizedStatus === GenerationJobStatus.FAILED && !isUnavailable
  const isCompleted = normalizedStatus === GenerationJobStatus.COMPLETED
  const isProcessing = normalizedStatus === GenerationJobStatus.PROCESSING
  const isPending = normalizedStatus === GenerationJobStatus.PENDING

  const statusPillClass =
    isCompleted ? 'status-pill-completed' :
    isUnavailable ? 'status-pill-unavailable' :
    isFailed ? 'status-pill-failed' :
    isProcessing ? 'status-pill-processing' :
    'status-pill-pending'

  const StatusIcon =
    isCompleted ? CheckCircle2 :
    isUnavailable ? AlertTriangle :
    isFailed ? AlertCircle :
    isProcessing ? Loader2 :
    Clock

  const hasBackendProgress = typeof job.progress === 'number' && !Number.isNaN(job.progress)
  const clampedProgress = hasBackendProgress
    ? Math.max(0, Math.min(100, Math.round(job.progress)))
    : null
  const completedModelUrl = job.resolved_model_url || job.model_url || ''
  const hasValidModelUrl = Boolean(completedModelUrl) && !job.model_url_error
  const engineLabel =
    job.generation_engine === 'procedural_preview'
      ? 'Procedural Preview'
      : job.generation_engine === 'local_shap_e'
      ? 'Local Shap-E (Experimental)'
      : job.generation_engine?.startsWith('remote_')
      ? `Neural 3D (${job.generation_engine.replace('remote_', '')})`
      : job.quality_mode === 'high'
      ? 'High-Quality Neural 3D'
      : job.quality_mode === 'preview'
      ? 'Procedural Preview'
      : null

  return (
    <div
      className={`gen-status-panel gen-status-panel-${isUnavailable ? 'unavailable' : normalizedStatus}`}
      role="region"
      aria-label="Generation Pipeline Status"
    >
      {/* ── Header ── */}
      <div className="gen-status-header">
        <div className="gen-status-title-row">
          <h4 className="gen-status-title">
            <Box size={16} className="text-accent" />
            3D Generation Task
          </h4>
          {job.job_id && (
            <span className="gen-status-id-badge" title={`Job ID: ${job.job_id}`}>
              ID: {job.job_id}
            </span>
          )}
        </div>

        <div className="gen-status-actions-top">
          <span className={`gen-status-pill ${statusPillClass}`} data-testid="generation-status-pill">
            <StatusIcon
              size={12}
              className={isProcessing ? 'spin-icon' : ''}
            />
            {isUnavailable ? 'Service Unavailable (503)' : normalizedStatus}
          </span>

          {isPolling && (
            <span className="gen-polling-badge" title="Automatic status polling active">
              <RefreshCw size={10} className="spin-icon" />
              Monitoring
            </span>
          )}

          {job.is_mock ? (
            <span className="gen-mock-tag" title="Running in simulated demo mode">
              Demo Mode
            </span>
          ) : (
            <span className="gen-live-tag" title="Connected to FastAPI backend">
              Live Backend
            </span>
          )}

          {onDismiss && (
            <button
              type="button"
              className="gen-status-dismiss-btn"
              onClick={onDismiss}
              aria-label="Dismiss status notification"
            >
              <X size={15} />
            </button>
          )}
        </div>
      </div>

      {/* ── Original Prompt ── */}
      {job.prompt && (
        <div className="gen-status-prompt-box">
          <p className="gen-status-prompt-text">
            <strong>Prompt:</strong> &ldquo;{job.prompt}&rdquo;
          </p>
        </div>
      )}

      {/* ── Metadata Row: Creation time, Last updated time, Format ── */}
      <div className="gen-status-meta-row">
        <div className="gen-status-meta-item">
          <Clock size={12} />
          <span>Created: {formatTimestamp(job.created_at)}</span>
        </div>
        <div className="gen-status-meta-item">
          <RefreshCw size={12} />
          <span>Last Updated: {formatTimestamp(job.updated_at || job.created_at)}</span>
        </div>
        {job.output_format && (
          <div className="gen-status-meta-item">
            <Box size={12} />
            <span>Format: {String(job.output_format).toUpperCase()}</span>
          </div>
        )}
        {engineLabel && (
          <div className="gen-status-meta-item" data-testid="generation-engine-label">
            <Info size={12} />
            <span>Engine: {engineLabel}</span>
          </div>
        )}
      </div>

      {/* ── Status-Specific Design ── */}
      {isPending && (
        <div className="gen-status-info-box gen-status-pending-box">
          <Clock size={16} />
          <div className="gen-status-info-content">
            <strong>Pending — Your request is waiting</strong>
            <p>
              Your request is waiting in the pipeline queue. Status updates automatically.
            </p>
          </div>
        </div>
      )}

      {isProcessing && (
        <div className="gen-status-processing-section">
          <div className="gen-status-info-box gen-status-processing-box">
            <Loader2 size={16} className="spin-icon" />
            <div className="gen-status-info-content">
              <div className="gen-status-processing-header">
                <strong>Processing — Your 3D model is being generated…</strong>
                {hasBackendProgress && (
                  <span className="gen-progress-percent">{clampedProgress}%</span>
                )}
              </div>
              <p>{job.stage_message || 'Your 3D model is being generated from your prompt on the backend.'}</p>
            </div>
          </div>

          <div className="gen-status-activity" aria-label="Generation processing indicator">
            {hasBackendProgress ? (
              <div className="gen-determinate-bar" role="progressbar" aria-valuenow={clampedProgress} aria-valuemin={0} aria-valuemax={100}>
                <div className="gen-determinate-fill" style={{ width: `${clampedProgress}%` }} />
              </div>
            ) : (
              <div className="gen-indeterminate-bar">
                <div className="gen-indeterminate-fill" />
              </div>
            )}
          </div>
        </div>
      )}

      {isCompleted && !job.model_url_error && (
        <div className="gen-status-info-box gen-status-completed-box">
          <CheckCircle2 size={16} />
          <div className="gen-status-info-content">
            <strong>Completed — Your 3D model is ready</strong>
            <p>
              Your 3D model is ready for interactive inspection and GLB download.
            </p>
          </div>
        </div>
      )}

      {isCompleted && job.model_url_error && (
        <div className="gen-status-error-box" role="alert">
          <AlertCircle size={18} />
          <div className="gen-status-error-text">
            <h5>Generated Asset URL Unavailable</h5>
            <p>{job.model_url_error}</p>
          </div>
        </div>
      )}

      {downloadError && (
        <div className="gen-status-error-box" role="alert">
          <AlertCircle size={18} />
          <div className="gen-status-error-text">
            <h5>Download Failed</h5>
            <p>{downloadError}</p>
          </div>
        </div>
      )}

      {/* ── Temporary Network Warning Banner (Non-fatal during polling retries) ── */}
      {pollingNotice && (
        <div className="gen-status-warning-banner" role="status">
          <AlertTriangle size={15} />
          <span>{pollingNotice}</span>
        </div>
      )}

      {/* ── Persistent Polling Connection Error Banner ── */}
      {pollingError && (
        <div className="gen-status-error-box" role="alert">
          <WifiOff size={18} />
          <div className="gen-status-error-text">
            <h5>Status Monitoring Interrupted</h5>
            <p>{pollingError}</p>
          </div>
        </div>
      )}

      {/* ── Special HTTP 503 Notice Box (FastAPI Engine Pending) ── */}
      {isUnavailable && (
        <div className="gen-status-503-box">
          <AlertTriangle size={18} />
          <div className="gen-status-503-content">
            <h5>FastAPI Backend: Request Validated (HTTP 503)</h5>
            <p>
              {job.error_message ||
                'Text-to-3D generation engine is not yet integrated into the backend pipeline.'}
            </p>
            <p className="gen-status-503-note">
              Per backend specifications: The API received and validated your request successfully. Full AI generation engine execution activates when an adapter is enabled.
            </p>
          </div>
        </div>
      )}

      {/* ── Failed / Missing Job Error Box ── */}
      {isFailed && (
        <div className="gen-status-error-box" role="alert">
          <AlertCircle size={18} />
          <div className="gen-status-error-text">
            <h5>
              {job.jobMissing
                ? 'Job Unavailable — Backend Restarted'
                : 'Generation Failed'}
            </h5>
            <p>
              {job.error_message ||
                'Generation could not be completed. Check your prompt or backend connection and try again.'}
            </p>
          </div>
        </div>
      )}

      {/* ── Action Buttons ── */}
      <div className="gen-status-footer">
        {isCompleted && hasValidModelUrl && (
          <>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onViewIn3D && onViewIn3D(completedModelUrl)}
            >
              <Eye size={13} />
              Inspect in 3D Viewer
            </button>
            {onDownload && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={isDownloading}
                onClick={() =>
                  onDownload(
                    completedModelUrl,
                    job.prompt,
                    job.output_format
                  )
                }
                title="Download generated 3D model asset"
              >
                {isDownloading ? (
                  <>
                    <Loader2 size={13} className="spin-icon" />
                    Downloading…
                  </>
                ) : (
                  <>
                    <Download size={13} />
                    Download Model ({job.output_format ? String(job.output_format).toUpperCase() : 'GLB'})
                  </>
                )}
              </button>
            )}
          </>
        )}

        {pollingError && onRetryPolling && (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onRetryPolling}
          >
            <RefreshCw size={13} />
            Retry Status Check
          </button>
        )}

        {isUnavailable && onSimulatePipeline && (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onSimulatePipeline}
            title="Preview full pipeline lifecycle and 3D viewer in simulated demo mode"
          >
            <Play size={13} />
            Run Simulated Pipeline Demo
          </button>
        )}

        {(isFailed || isUnavailable || pollingError) && onRetry && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onRetry}
          >
            <RotateCcw size={13} />
            Retry Backend Request
          </button>
        )}

        {isCompleted && hasValidModelUrl && (
          <span
            className="text-secondary"
            style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 4 }}
          >
            <Info size={12} />
            Model ready for rotation &amp; inspection
          </span>
        )}
      </div>
    </div>
  )
}

export default GenerationStatusPanel
