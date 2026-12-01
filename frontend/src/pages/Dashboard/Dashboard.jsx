import { useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Zap, Info, Download } from 'lucide-react'
import StatsCard from '../../components/StatsCard/StatsCard.jsx'
import PromptInput from '../../components/PromptInput/PromptInput.jsx'
import RecentAssets from '../../components/RecentAssets/RecentAssets.jsx'
import ModelViewer from '../../components/ModelViewer/ModelViewer.jsx'
import GenerationStatusPanel from '../../components/GenerationStatus/GenerationStatusPanel.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useGenerationMonitor } from '../../hooks/useGenerationMonitor.js'
import { resolveModelUrl } from '../../services/generationService.js'
import { mockStats } from '../../data/mockData.js'
import './Dashboard.css'

function Dashboard() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const [activeModelUrl, setActiveModelUrl] = useState('/models/sample-crystal.obj')

  const handleJobCompleted = useCallback((completedJob) => {
    const url =
      completedJob.resolved_model_url ||
      resolveModelUrl(completedJob.model_url, completedJob.job_id)
    if (url) {
      setActiveModelUrl(url)
    }
  }, [])

  const {
    currentJob,
    isGenerating,
    isPolling,
    pollingNotice,
    pollingError,
    submitGenerationRequest,
    retryPolling,
    runSimulatedDemo,
    dismissJob,
  } = useGenerationMonitor({
    onCompleted: handleJobCompleted,
    onToast: showToast,
  })

  async function handleGenerate(promptText, outputFormat = 'glb') {
    await submitGenerationRequest(promptText, outputFormat)
  }

  function handleAssetPreview(asset) {
    const url = asset?.name?.toLowerCase().includes('chair')
      ? '/models/sample-chair.obj'
      : '/models/sample-crystal.obj'
    setActiveModelUrl(url)
    showToast({
      title: `Previewing ${asset.name}`,
      message: 'Loaded into interactive 3D viewer.',
      type: 'info',
    })
  }

  function handleDownloadModel(url = activeModelUrl, name, format) {
    const resolvedUrl = resolveModelUrl(url, currentJob?.job_id)
    if (!resolvedUrl) return
    const ext = format || (resolvedUrl.endsWith('.obj') ? 'obj' : 'glb')
    const filename = (name || currentJob?.prompt?.slice(0, 24) || 'polygen-model')
      .toLowerCase()
      .replace(/[^a-z0-9_-]/g, '-')
      .replace(/-+/g, '-')
    const a = document.createElement('a')
    a.href = resolvedUrl
    a.download = `${filename}.${ext}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    showToast({
      title: 'Downloading 3D Asset',
      message: `File saved as ${filename}.${ext}`,
      type: 'success',
    })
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
            pollingNotice={pollingNotice}
            pollingError={pollingError}
            onRetryPolling={retryPolling}
            onDismiss={dismissJob}
            onViewIn3D={(url) => {
              const resolved = resolveModelUrl(url, currentJob?.job_id)
              if (resolved) setActiveModelUrl(resolved)
              document.getElementById('dashboard-viewer-section')?.scrollIntoView({ behavior: 'smooth' })
            }}
            onSimulatePipeline={runSimulatedDemo}
            onRetry={() => handleGenerate(currentJob.prompt, currentJob.output_format)}
            onDownload={handleDownloadModel}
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
            {activeModelUrl && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => handleDownloadModel(activeModelUrl, currentJob?.prompt, currentJob?.output_format)}
                title="Download currently loaded 3D model asset"
              >
                <Download size={13} />
                Download Model
              </button>
            )}
            <button className="btn btn-secondary btn-sm" onClick={() => navigate('/create')}>
              Open Full Studio
              <ArrowRight size={13} />
            </button>
          </div>
        </div>
        <div className="dashboard-preview-area" style={{ height: '500px' }}>
          <ModelViewer
            modelUrl={activeModelUrl}
            generationId={currentJob?.job_id || 'sample-model-preview'}
            assetName={currentJob?.prompt ? currentJob.prompt.slice(0, 24) : 'Sample Crystal'}
            height="500px"
            onDownload={handleDownloadModel}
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
