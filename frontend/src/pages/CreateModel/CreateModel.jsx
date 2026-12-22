import { useState, useCallback } from 'react'
import { useLocation } from 'react-router-dom'
import { Wand2, Settings2, Sliders, Info } from 'lucide-react'
import PromptInput from '../../components/PromptInput/PromptInput.jsx'
import ModelViewer from '../../components/ModelViewer/ModelViewer.jsx'
import GenerationStatusPanel from '../../components/GenerationStatus/GenerationStatusPanel.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useGenerationMonitor } from '../../hooks/useGenerationMonitor.js'
import { validateAndResolveModelUrl } from '../../services/generationService.js'
import { resolveAssetThumbnailInfo } from '../../utils/assetThumbnails.js'
import { pipelineStepsSvg } from '../../assets/visualAssets.js'
import './CreateModel.css'

const qualityOptions = ['Draft', 'Standard', 'High', 'Ultra']
const formatOptions  = ['GLB']
const styleOptions   = ['Realistic', 'Stylized', 'Low Poly', 'Sci-Fi', 'Fantasy']

function CreateModel() {
  const location = useLocation()
  const { showToast } = useToast()
  const selectedTemplate = location.state?.template || null
  const passedAsset = location.state?.asset || null

  const [quality, setQuality]   = useState('Standard')
  const [qualityMode, setQualityMode] = useState('preview')
  const [format, setFormat]     = useState('GLB')
  const [style, setStyle]       = useState('Realistic')
  const [polyTarget, setPolyTarget] = useState(10000)
  const [viewerExternalError, setViewerExternalError] = useState(null)

  const [activeModelUrl, setActiveModelUrl] = useState(() => {
    if (passedAsset?.resolved_model_url) return passedAsset.resolved_model_url
    if (passedAsset?.modelUrl) return passedAsset.modelUrl
    if (passedAsset?.name?.toLowerCase().includes('chair')) return '/models/sample-chair.obj'
    return '/models/sample-polygen.glb'
  })

  const handleJobCompleted = useCallback(
    (completedJob) => {
      if (completedJob?.model_url_error) {
        setActiveModelUrl('')
        setViewerExternalError({
          type: 'invalid',
          message: completedJob.model_url_error,
        })
        return
      }

      const resolvedUrl =
        completedJob?.resolved_model_url ||
        validateAndResolveModelUrl(completedJob?.model_url).url

      if (!resolvedUrl) {
        setActiveModelUrl('')
        setViewerExternalError({
          type: 'invalid',
          message: 'Completed generation response is missing a valid model_url.',
        })
        return
      }

      // Ensure the resolved backend asset URL belongs to the completed task ID
      if (completedJob?.job_id && !completedJob?.is_mock) {
        const assetMatch = resolvedUrl.match(/\/api\/v1\/generations\/([^/?#]+)\/(?:asset|download)/i)
        if (assetMatch && assetMatch[1] !== String(completedJob.job_id)) {
          setActiveModelUrl('')
          setViewerExternalError({
            type: 'invalid',
            message: 'Returned model URL does not match the current generation task ID.',
          })
          return
        }
      }

      setViewerExternalError(null)
      setActiveModelUrl(resolvedUrl)
    },
    []
  )

  const handleJobFailed = useCallback((failedJob) => {
    setActiveModelUrl('')
    if (failedJob?.error_message) {
      setViewerExternalError({
        type: failedJob?.isServiceUnavailable ? 'unavailable' : 'invalid',
        message: failedJob.error_message,
      })
    }
  }, [])

  const {
    currentJob,
    isGenerating,
    isPolling,
    isDownloading,
    canDownloadGenerated,
    pollingNotice,
    pollingError,
    downloadError,
    submitGenerationRequest,
    retryPolling,
    runSimulatedDemo,
    downloadGeneratedAsset,
    dismissJob,
  } = useGenerationMonitor({
    onCompleted: handleJobCompleted,
    onFailed: handleJobFailed,
    onToast: showToast,
  })

  async function handleGenerate(promptText, outputFormat) {
    setViewerExternalError(null)
    setActiveModelUrl('')
    const targetFormat = (outputFormat || format || 'glb').toLowerCase()
    await submitGenerationRequest(promptText, targetFormat, qualityMode)
  }

  const effectiveCanDownload = Boolean(
    canDownloadGenerated ||
      (passedAsset?.isSessionJob &&
        activeModelUrl &&
        !passedAsset?.expired &&
        !viewerExternalError)
  )

  return (
    <div className="create-model-page">
      <div className="create-model-layout">
        {/* ── Left: Prompt + Preview ── */}
        <div className="create-model-main">
          <div className="create-model-header">
            <div>
              <h1 className="page-title">Create 3D Models with AI</h1>
              <p className="page-subtitle">Describe what you want to generate, monitor live status, inspect in 3D, and download GLB.</p>
            </div>
            <span className="badge badge-purple">
              <Wand2 size={10} />
              AI Generation
            </span>
          </div>

          {selectedTemplate && (() => {
            const tplThumb = resolveAssetThumbnailInfo({
              name: selectedTemplate.name,
              prompt: selectedTemplate.description,
            })
            return (
              <div className="create-template-banner card">
                <img
                  src={selectedTemplate.thumbnailUrl || tplThumb.imageUrl}
                  alt={`${selectedTemplate.name} template preview`}
                  className="create-template-thumb"
                  onError={(e) => {
                    if (e.currentTarget.dataset.fallbackApplied === 'true') return
                    e.currentTarget.dataset.fallbackApplied = 'true'
                    e.currentTarget.src = tplThumb.fallbackDataUri
                  }}
                />
                <div className="create-template-meta">
                  <span className="create-template-eyebrow">Active Template · {selectedTemplate.category}</span>
                  <strong>{selectedTemplate.name}</strong>
                  <span className="create-template-desc">{selectedTemplate.description}</span>
                </div>
              </div>
            )
          })()}

          <div className="create-pipeline-banner card">
            <img
              src={pipelineStepsSvg}
              alt="Text prompt to AI mesh synthesis and interactive GLB preview workflow"
              className="create-pipeline-diagram"
              loading="lazy"
            />
          </div>

          <PromptInput onGenerate={handleGenerate} isProcessing={isGenerating} defaultFormat={format} />

          {currentJob && (
            <GenerationStatusPanel
              job={currentJob}
              isPolling={isPolling}
              isDownloading={isDownloading}
              pollingNotice={pollingNotice}
              pollingError={pollingError}
              downloadError={downloadError}
              onRetryPolling={retryPolling}
              onDismiss={dismissJob}
              onViewIn3D={(url) => {
                const resolved = validateAndResolveModelUrl(url)
                if (resolved.valid) {
                  setViewerExternalError(null)
                  setActiveModelUrl(resolved.url)
                } else {
                  setActiveModelUrl('')
                  setViewerExternalError({ type: 'invalid', message: resolved.error })
                }
              }}
              onSimulatePipeline={runSimulatedDemo}
              onRetry={() => handleGenerate(currentJob.prompt, currentJob.output_format)}
              onDownload={canDownloadGenerated ? downloadGeneratedAsset : undefined}
            />
          )}

          <div className="create-preview-area" style={{ height: '480px', marginTop: '16px' }}>
            <ModelViewer
              modelUrl={activeModelUrl}
              externalError={viewerExternalError}
              textureUrl={
                currentJob?.status === 'completed' && !currentJob?.is_mock
                  ? null
                  : passedAsset?.textureInfo?.diffuseUrl || null
              }
              generationId={currentJob?.job_id || passedAsset?.job_id || passedAsset?.generationId || 'studio-model'}
              generationDurationMs={
                currentJob?.generationDurationMs ?? passedAsset?.generationDurationMs ?? null
              }
              assetName={
                currentJob?.status === 'completed' && currentJob?.prompt
                  ? currentJob.prompt.length > 25
                    ? currentJob.prompt.slice(0, 25) + '…'
                    : currentJob.prompt
                  : viewerExternalError
                  ? 'No Model Loaded'
                  : passedAsset?.name || 'Sample Crystal (Test GLB)'
              }
              height="480px"
              canDownload={effectiveCanDownload}
              isDownloading={isDownloading}
              onDownload={
                effectiveCanDownload
                  ? () =>
                      downloadGeneratedAsset(
                        activeModelUrl,
                        currentJob?.prompt || passedAsset?.prompt || passedAsset?.name,
                        currentJob?.output_format || passedAsset?.format || 'glb'
                      )
                  : null
              }
            />
          </div>
        </div>

        {/* ── Right: Configuration Panel ── */}
        <aside className="create-config-panel card">
          <div className="create-config-header">
            <Settings2 size={16} />
            <span>Generation Settings</span>
          </div>

          <div className="create-config-notice">
            <Info size={12} />
            <span>Preview uses fast procedural geometry. High Quality runs strictly on the configured neural 3D engine with no procedural fallback.</span>
          </div>

          {/* Generation Mode */}
          <div className="create-config-group">
            <label className="create-config-label">Generation Mode</label>
            <div className="create-option-grid create-option-grid-col">
              <button
                type="button"
                className={`create-option-btn create-option-btn-wide ${qualityMode === 'preview' ? 'create-option-active' : ''}`}
                onClick={() => setQualityMode('preview')}
                aria-pressed={qualityMode === 'preview'}
              >
                Preview (Procedural)
              </button>
              <button
                type="button"
                className={`create-option-btn create-option-btn-wide ${qualityMode === 'high' ? 'create-option-active' : ''}`}
                onClick={() => setQualityMode('high')}
                aria-pressed={qualityMode === 'high'}
              >
                High Quality (Neural 3D)
              </button>
            </div>
          </div>

          {/* Quality */}
          <div className="create-config-group">
            <label className="create-config-label">
              <Sliders size={13} />
              Output Quality
            </label>
            <div className="create-option-grid">
              {qualityOptions.map(q => (
                <button
                  key={q}
                  className={`create-option-btn ${quality === q ? 'create-option-active' : ''}`}
                  onClick={() => setQuality(q)}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>

          {/* Export Format */}
          <div className="create-config-group">
            <label className="create-config-label">Export Format</label>
            <div className="create-option-grid">
              {formatOptions.map(f => (
                <button
                  key={f}
                  className={`create-option-btn ${format === f ? 'create-option-active' : ''}`}
                  onClick={() => setFormat(f)}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          {/* Style */}
          <div className="create-config-group">
            <label className="create-config-label">Visual Style</label>
            <div className="create-option-grid create-option-grid-col">
              {styleOptions.map(s => (
                <button
                  key={s}
                  className={`create-option-btn create-option-btn-wide ${style === s ? 'create-option-active' : ''}`}
                  onClick={() => setStyle(s)}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {/* Polygon Target */}
          <div className="create-config-group">
            <label className="create-config-label">
              Polygon Target
              <span className="create-poly-value">{polyTarget.toLocaleString()}</span>
            </label>
            <input
              type="range"
              min={1000}
              max={100000}
              step={1000}
              value={polyTarget}
              onChange={e => setPolyTarget(Number(e.target.value))}
              className="create-range-input"
            />
            <div className="create-range-labels">
              <span>1K</span><span>100K</span>
            </div>
          </div>

          {/* Summary */}
          <div className="create-config-summary">
            <div className="create-summary-row">
              <span>Quality</span><strong>{quality}</strong>
            </div>
            <div className="create-summary-row">
              <span>Format</span><strong>{format}</strong>
            </div>
            <div className="create-summary-row">
              <span>Style</span><strong>{style}</strong>
            </div>
            <div className="create-summary-row">
              <span>Polygons</span><strong>{polyTarget.toLocaleString()}</strong>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}

export default CreateModel
