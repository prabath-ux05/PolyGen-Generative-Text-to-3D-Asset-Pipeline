import { useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Zap, Info, Download, Loader2 } from 'lucide-react'
import StatsCard from '../../components/StatsCard/StatsCard.jsx'
import PromptInput from '../../components/PromptInput/PromptInput.jsx'
import RecentAssets from '../../components/RecentAssets/RecentAssets.jsx'
import ModelViewer from '../../components/ModelViewer/ModelViewer.jsx'
import GenerationStatusPanel from '../../components/GenerationStatus/GenerationStatusPanel.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useGenerationMonitor } from '../../hooks/useGenerationMonitor.js'
import { validateAndResolveModelUrl } from '../../services/generationService.js'
import { mockStats } from '../../data/mockData.js'
import './Dashboard.css'

// Test sample GLB used only for initial interactive viewer preview before live generation completes
const SAMPLE_TEST_GLB_URL = '/models/sample-polygen.glb'

function Dashboard() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [activeModelUrl, setActiveModelUrl] = useState(SAMPLE_TEST_GLB_URL)
  const [viewerExternalError, setViewerExternalError] = useState(null)

  const handleJobCompleted = useCallback((completedJob) => {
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
    onToast: showToast,
  })

  async function handleGenerate(promptText, outputFormat = 'glb') {
    setViewerExternalError(null)
    await submitGenerationRequest(promptText, outputFormat)
  }

  function handleAssetPreview(asset) {
    const url = asset?.name?.toLowerCase().includes('chair')
      ? '/models/sample-chair.obj'
      : '/models/sample-polygen.glb'
    setViewerExternalError(null)
    setActiveModelUrl(url)
    showToast({
      title: `Previewing ${asset.name}`,
      message: 'Loaded into interactive 3D viewer.',
      type: 'info',
    })
  }

  async function handleDownloadModel(url, name, format) {
    if (!canDownloadGenerated) return
    await downloadGeneratedAsset(
      url || currentJob?.resolved_model_url || currentJob?.model_url,
      name || currentJob?.prompt,
      format || currentJob?.output_format || 'glb'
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
        <div className="dashboard-hero-visual" aria-hidden="true">
          <div className="hero-bg-orb hero-orb-1" />
          <div className="hero-bg-orb hero-orb-2" />
        </div>
      </section>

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
              disabled={!canDownloadGenerated || isDownloading}
              onClick={() => handleDownloadModel(currentJob?.resolved_model_url, currentJob?.prompt, currentJob?.output_format)}
              title={
                canDownloadGenerated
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
            generationId={currentJob?.job_id || 'test-sample-glb'}
            assetName={
              currentJob?.status === 'completed' && currentJob?.prompt
                ? currentJob.prompt.slice(0, 24)
                : 'Sample Crystal (Test GLB)'
            }
            height="500px"
            canDownload={canDownloadGenerated}
            isDownloading={isDownloading}
            onDownload={canDownloadGenerated ? handleDownloadModel : null}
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
