import { useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Zap, Info, Download, Loader2, HelpCircle, X } from 'lucide-react'
import StatsCard from '../../components/StatsCard/StatsCard.jsx'
import PromptInput from '../../components/PromptInput/PromptInput.jsx'
import RecentAssets from '../../components/RecentAssets/RecentAssets.jsx'
import ModelViewer from '../../components/ModelViewer/ModelViewer.jsx'
import GenerationStatusPanel from '../../components/GenerationStatus/GenerationStatusPanel.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useGenerationMonitor } from '../../hooks/useGenerationMonitor.js'
import { validateAndResolveModelUrl } from '../../services/generationService.js'
import { mockStats } from '../../data/mockData.js'
import { heroStudioShowcase } from '../../assets/visualAssets.js'
import { buildFallbackSvgDataUri } from '../../utils/assetThumbnails.js'
import './Dashboard.css'

// Test sample GLB used only for initial interactive viewer preview before live generation completes
const SAMPLE_TEST_GLB_URL = '/models/sample-polygen.glb'
const ONBOARDING_STORAGE_KEY = 'polygen_onboarding_dismissed'

function Dashboard() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [activeModelUrl, setActiveModelUrl] = useState(SAMPLE_TEST_GLB_URL)
  const [viewerExternalError, setViewerExternalError] = useState(null)
  const [selectedSessionAsset, setSelectedSessionAsset] = useState(null)
  const [showQuickGuide, setShowQuickGuide] = useState(() => {
    try {
      return localStorage.getItem(ONBOARDING_STORAGE_KEY) !== 'true'
    } catch {
      return true
    }
  })

  const handleDismissGuide = () => {
    setShowQuickGuide(false)
    try {
      localStorage.setItem(ONBOARDING_STORAGE_KEY, 'true')
    } catch {
      // Ignore storage errors
    }
  }

  const handleJobCompleted = useCallback((completedJob) => {
    setSelectedSessionAsset(null)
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

    if (resolvedUrl) {
      setViewerExternalError(null)
      setActiveModelUrl(resolvedUrl)
    } else {
      setActiveModelUrl('')
      setViewerExternalError({
        type: 'invalid',
        message: 'Completed generation response is missing a valid model_url.',
      })
    }
  }, [])

  const handleJobFailed = useCallback(() => {
    setSelectedSessionAsset(null)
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

  async function handleGenerate(promptText, outputFormat = 'glb') {
    setViewerExternalError(null)
    setSelectedSessionAsset(null)
    await submitGenerationRequest(promptText, outputFormat)
  }

  function handleAssetPreview(asset) {
    if (asset?.isSessionJob && (asset.resolved_model_url || asset.modelUrl)) {
      const targetUrl = asset.resolved_model_url || asset.modelUrl
      setViewerExternalError(null)
      setSelectedSessionAsset(asset)
      setActiveModelUrl(targetUrl)
      document.getElementById('dashboard-viewer-section')?.scrollIntoView({ behavior: 'smooth' })
      showToast({
        title: 'Loaded Session Asset',
        message: asset.prompt?.slice(0, 40) || asset.job_id,
        type: 'info',
      })
      return
    }

    const url = asset?.name?.toLowerCase().includes('chair')
      ? '/models/sample-chair.obj'
      : '/models/sample-polygen.glb'
    setViewerExternalError(null)
    setSelectedSessionAsset(null)
    setActiveModelUrl(url)
    document.getElementById('dashboard-viewer-section')?.scrollIntoView({ behavior: 'smooth' })
    showToast({
      title: `Previewing ${asset.name}`,
      message: 'Loaded into interactive 3D viewer.',
      type: 'info',
    })
  }

  const effectiveCanDownload =
    Boolean(selectedSessionAsset?.resolved_model_url || selectedSessionAsset?.modelUrl) ||
    canDownloadGenerated

  async function handleDownloadModel(url, name, format) {
    if (!effectiveCanDownload) return
    await downloadGeneratedAsset(
      url ||
        selectedSessionAsset?.resolved_model_url ||
        selectedSessionAsset?.modelUrl ||
        currentJob?.resolved_model_url ||
        currentJob?.model_url,
      name || selectedSessionAsset?.prompt || currentJob?.prompt,
      format || selectedSessionAsset?.output_format || currentJob?.output_format || 'glb'
    )
  }

  return (
    <div className="dashboard">
      {/* ── Hero Header ── */}
      <section className="dashboard-hero">
        <div className="dashboard-hero-content">
          <div className="dashboard-hero-badge badge badge-purple">
            <Zap size={11} />
            AI-Powered Generation
          </div>
          <h1 className="dashboard-hero-title">
            Create Anything in <span className="gradient-text">3D</span>
          </h1>
          <p className="dashboard-hero-desc">
            Describe any object, scene, or character in natural language and PolyGen&apos;s
            AI pipeline will generate a production-ready 3D asset with geometry,
            textures, and clean topology — in seconds.
          </p>
        </div>
        <div className="dashboard-hero-visual">
          <div className="hero-bg-orb hero-orb-1" aria-hidden="true" />
          <div className="hero-bg-orb hero-orb-2" aria-hidden="true" />
          <div className="dashboard-hero-showcase card">
            <img
              src={heroStudioShowcase}
              alt="PolyGen wireframe to PBR 3D studio showcase"
              className="dashboard-hero-showcase-img"
              onError={(e) => {
                if (e.currentTarget.dataset.fallbackApplied === 'true') return
                e.currentTarget.dataset.fallbackApplied = 'true'
                e.currentTarget.src = buildFallbackSvgDataUri('spaceship', '#7c5cfc')
              }}
            />
            <div className="dashboard-hero-showcase-overlay">
              <span className="dashboard-hero-showcase-tag">Text → Mesh → PBR GLB</span>
            </div>
          </div>
        </div>
      </section>

      {/* ── First-Time User Quick Guide ── */}
      {showQuickGuide && (
        <section className="dashboard-quick-guide card" aria-label="Quick Start Guide">
          <div className="quick-guide-content">
            <HelpCircle size={17} className="text-accent" />
            <div className="quick-guide-steps">
              <strong>Quick Start:</strong>
              <span>1. Enter a natural-language prompt</span>
              <span aria-hidden="true">→</span>
              <span>2. Track live generation status</span>
              <span aria-hidden="true">→</span>
              <span>3. Rotate, inspect wireframe/PBR &amp; download GLB</span>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={handleDismissGuide}
            aria-label="Dismiss quick guide"
          >
            <X size={14} />
          </button>
        </section>
      )}

      {/* ── Prompt Input & Status ── */}
      <section className="dashboard-section">
        <PromptInput onGenerate={handleGenerate} isProcessing={isGenerating} />

        {/* Generation Status Panel */}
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
              document.getElementById('dashboard-viewer-section')?.scrollIntoView({ behavior: 'smooth' })
            }}
            onSimulatePipeline={runSimulatedDemo}
            onRetry={() => handleGenerate(currentJob.prompt, currentJob.output_format)}
            onDownload={canDownloadGenerated ? handleDownloadModel : undefined}
          />
        )}
      </section>

      {/* ── Stats ── */}
      <section className="dashboard-section">
        <div className="dashboard-section-header">
          <h2 className="section-title">Overview</h2>
          <span className="dashboard-mock-tag">
            <Info size={11} />
            Sample data
          </span>
        </div>
        <div className="dashboard-stats-grid">
          {mockStats.map(stat => (
            <StatsCard key={stat.id} {...stat} />
          ))}
        </div>
      </section>

      {/* ── 3D Preview Area ── */}
      <section className="dashboard-section" id="dashboard-viewer-section">
        <div className="dashboard-section-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <h2 className="section-title">Interactive 3D Viewer</h2>
            <span className="badge badge-purple" style={{ fontSize: '11px', textTransform: 'uppercase' }}>
              {activeModelUrl?.endsWith('.obj') ? 'OBJ' : (currentJob?.output_format || 'GLB')}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={!effectiveCanDownload || isDownloading}
              onClick={() => handleDownloadModel()}
              title={
                effectiveCanDownload
                  ? 'Download generated GLB asset'
                  : 'Download becomes available after generation completes'
              }
            >
              {isDownloading ? <Loader2 size={13} className="spin-icon" /> : <Download size={13} />}
              {isDownloading ? 'Downloading…' : 'Download GLB'}
            </button>
            <button className="btn btn-secondary btn-sm" onClick={() => navigate('/create')}>
              Open Full Studio
              <ArrowRight size={13} />
            </button>
          </div>
        </div>
        <div className="dashboard-preview-area" style={{ height: '500px' }}>
          <ModelViewer
            modelUrl={activeModelUrl}
            externalError={viewerExternalError}
            generationId={
              selectedSessionAsset?.job_id || currentJob?.job_id || 'test-sample-glb'
            }
            generationDurationMs={
              selectedSessionAsset?.generationDurationMs ??
              currentJob?.generationDurationMs ??
              null
            }
            assetName={
              selectedSessionAsset?.prompt
                ? selectedSessionAsset.prompt.slice(0, 24)
                : currentJob?.status === 'completed' && currentJob?.prompt
                ? currentJob.prompt.slice(0, 24)
                : 'Sample Crystal (Test GLB)'
            }
            height="500px"
            canDownload={effectiveCanDownload}
            isDownloading={isDownloading}
            onDownload={effectiveCanDownload ? handleDownloadModel : null}
          />
        </div>
      </section>

      {/* ── Recent Assets ── */}
      <section className="dashboard-section">
        <RecentAssets limit={6} onPreview={handleAssetPreview} />
      </section>
    </div>
  )
}

export default Dashboard
