import { Component, memo, useState, useRef, useCallback, useEffect } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import { OrbitControls, ContactShadows } from '@react-three/drei'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import ModelLoader from './ModelLoader.jsx'
import ViewerControls from './ViewerControls.jsx'
import { ViewerEmptyState, ViewerErrorState, ViewerLoadingState } from './ViewerFallback.jsx'
import {
  DEFAULT_FOV_DEG,
  MIN_CAMERA_DISTANCE,
  MAX_CAMERA_DISTANCE,
  computeCameraPosition,
} from './viewerUtils.js'
import './ModelViewer.css'

class ViewerCanvasErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, errorMessage: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'WebGL rendering context failed to initialize.',
    }
  }

  componentDidUpdate(prevProps) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false, errorMessage: '' })
    }
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback?.(this.state.errorMessage) || null
    }
    return this.props.children
  }
}

const SceneEnvironment = memo(function SceneEnvironment({ lightingPreset }) {
  const { gl, scene } = useThree()

  useEffect(() => {
    if (!gl || !scene || typeof THREE.PMREMGenerator !== 'function') return undefined
    let envRenderTarget = null
    let pmremGenerator = null
    let roomScene = null

    try {
      pmremGenerator = new THREE.PMREMGenerator(gl)
      pmremGenerator.compileEquirectangularShader()
      roomScene = new RoomEnvironment()
      envRenderTarget = pmremGenerator.fromScene(roomScene, 0.04)
      scene.environment = envRenderTarget.texture
      if ('environmentIntensity' in scene) {
        scene.environmentIntensity = lightingPreset === 'studio' ? 0.7 : lightingPreset === 'soft' ? 0.4 : 0.55
      }
    } catch {
      // Safe fallback when WebGL context doesn't support PMREM
    }

    return () => {
      if (scene) {
        scene.environment = null
      }
      envRenderTarget?.dispose()
      pmremGenerator?.dispose()
      if (roomScene && typeof roomScene.traverse === 'function') {
        roomScene.traverse((child) => {
          child.geometry?.dispose?.()
          if (child.material) {
            if (Array.isArray(child.material)) {
              child.material.forEach((m) => m.dispose?.())
            } else {
              child.material.dispose?.()
            }
          }
        })
      }
    }
  }, [gl, scene, lightingPreset])

  return null
})

const SceneContent = memo(function SceneContent({
  modelUrl,
  textureUrl,
  showTexture,
  wireframe,
  showGrid,
  groundY,
  lightingPreset,
  onModelLoaded,
  onModelError,
  onModelProgress,
  onTextureStatus,
  controlsRef,
}) {
  return (
    <>
      <SceneEnvironment lightingPreset={lightingPreset} />

      {/* ── Scene Lighting Presets ── */}
      {lightingPreset === 'studio' ? (
        <>
          <ambientLight intensity={0.16} color="#dbeafe" />
          <hemisphereLight args={['#eef2ff', '#161b2e', 0.25]} />
          <directionalLight
            position={[7, 9, 6]}
            intensity={1.55}
            color="#fffaf0"
            castShadow
            shadow-mapSize-width={2048}
            shadow-mapSize-height={2048}
            shadow-bias={-0.0004}
            shadow-normalBias={0.025}
            shadow-radius={3}
            shadow-camera-left={-3.5}
            shadow-camera-right={3.5}
            shadow-camera-top={3.5}
            shadow-camera-bottom={-3.5}
            shadow-camera-near={0.5}
            shadow-camera-far={22}
          />
          <directionalLight position={[-6, 5, -5]} intensity={0.65} color="#bfd7ff" />
          <directionalLight position={[-5, 2.5, 5]} intensity={0.3} color="#93c5fd" />
          <directionalLight position={[0, -3, 0]} intensity={0.1} />
        </>
      ) : lightingPreset === 'soft' ? (
        <>
          <ambientLight intensity={0.45} color="#f8fafc" />
          <hemisphereLight args={['#ffffff', '#334155', 0.3]} />
          <directionalLight
            position={[4, 7, 4]}
            intensity={0.75}
            color="#ffedd5"
            castShadow
            shadow-mapSize-width={2048}
            shadow-mapSize-height={2048}
            shadow-bias={-0.0004}
            shadow-normalBias={0.025}
            shadow-radius={4}
            shadow-camera-left={-3.5}
            shadow-camera-right={3.5}
            shadow-camera-top={3.5}
            shadow-camera-bottom={-3.5}
            shadow-camera-near={0.5}
            shadow-camera-far={20}
          />
          <directionalLight position={[-4, 4, -4]} intensity={0.35} color="#e0e7ff" />
          <directionalLight position={[0, 5, 0]} intensity={0.2} />
        </>
      ) : (
        /* Default Balanced Lighting */
        <>
          <ambientLight intensity={0.22} />
          <hemisphereLight args={['#e2e8f0', '#141826', 0.25]} />
          <directionalLight
            position={[6, 8, 6]}
            intensity={1.35}
            color="#fffdf8"
            castShadow
            shadow-mapSize-width={2048}
            shadow-mapSize-height={2048}
            shadow-bias={-0.0004}
            shadow-normalBias={0.025}
            shadow-radius={3}
            shadow-camera-left={-3.5}
            shadow-camera-right={3.5}
            shadow-camera-top={3.5}
            shadow-camera-bottom={-3.5}
            shadow-camera-near={0.5}
            shadow-camera-far={22}
          />
          <directionalLight position={[-6, 4.5, -4]} intensity={0.45} color="#c7d2fe" />
          <directionalLight position={[0, -4, 0]} intensity={0.1} />
        </>
      )}

      {/* ── Reference Grid & Ground Contact Shadow ── */}
      {showGrid && (
        <>
          <gridHelper
            args={[12, 24, '#7c5cfc', '#242840']}
            position={[0, groundY, 0]}
          />
          <ContactShadows
            position={[0, groundY + 0.01, 0]}
            opacity={0.55}
            scale={9}
            blur={2.2}
            far={4.5}
          />
        </>
      )}

      {/* ── 3D Model Mesh ── */}
      {modelUrl && (
        <ModelLoader
          url={modelUrl}
          textureUrl={textureUrl}
          showTexture={showTexture}
          wireframe={wireframe}
          onLoaded={onModelLoaded}
          onError={onModelError}
          onProgress={onModelProgress}
          onTextureStatus={onTextureStatus}
        />
      )}

      {/* ── Interactive Orbit Controls (Rotate, Zoom, Pan) ── */}
      <OrbitControls
        ref={controlsRef}
        makeDefault
        enableRotate
        enableZoom
        enablePan
        enableDamping
        dampingFactor={0.06}
        minDistance={MIN_CAMERA_DISTANCE}
        maxDistance={MAX_CAMERA_DISTANCE}
        maxPolarAngle={Math.PI / 2 + 0.12}
      />
    </>
  )
})

function ModelViewer({
  modelUrl: initialModelUrl = '',
  textureUrl: initialTextureUrl = null,
  showTexture: initialShowTexture = true,
  generationId = null,
  generationDurationMs = null,
  assetName = null,
  externalError = null,
  canDownload = true,
  isDownloading = false,
  onModelLoaded: parentOnLoaded,
  onDownload = null,
  height = '480px',
  className = '',
}) {
  const containerRef = useRef(null)
  const controlsRef = useRef(null)

  const [currentUrl, setCurrentUrl] = useState(initialModelUrl)
  const [currentTextureUrl, setCurrentTextureUrl] = useState(initialTextureUrl)
  const [showTexture, setShowTexture] = useState(initialShowTexture)
  const [textureStatus, setTextureStatus] = useState(null)

  const [modelStats, setModelStats] = useState(null)
  const [groundY, setGroundY] = useState(-1.62)
  const [isLoading, setIsLoading] = useState(Boolean(initialModelUrl))
  const [loadProgress, setLoadProgress] = useState(0)
  const [loadError, setLoadError] = useState(null)

  // Viewport Settings
  const [showGrid, setShowGrid] = useState(true)
  const [wireframe, setWireframe] = useState(false)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const [lightingPreset, setLightingPreset] = useState('default')
  const [backgroundPreset, setBackgroundPreset] = useState('nebula')

  // Sync prop changes
  useEffect(() => {
    if (externalError) {
      setIsLoading(false)
      setLoadProgress(0)
      setModelStats(null)
      setLoadError(
        typeof externalError === 'string'
          ? { type: 'invalid', message: externalError }
          : externalError
      )
      setCurrentUrl('')
      return
    }

    if (initialModelUrl !== undefined) {
      setCurrentUrl(initialModelUrl)
      if (initialModelUrl) {
        setIsLoading(true)
        setLoadProgress(10)
        setLoadError(null)
      } else {
        setIsLoading(false)
        setLoadProgress(0)
        setModelStats(null)
        setLoadError(null)
        setGroundY(-1.62)
      }
    }
  }, [initialModelUrl, externalError])

  useEffect(() => {
    setCurrentTextureUrl(initialTextureUrl)
  }, [initialTextureUrl])

  useEffect(() => {
    setShowTexture(initialShowTexture)
  }, [initialShowTexture])

  // Fullscreen change listener & Escape fallback
  useEffect(() => {
    function handleFullscreenChange() {
      setIsFullscreen(!!document.fullscreenElement)
    }
    function handleKeyDown(e) {
      if (e.key === 'Escape' && isFullscreen && !document.fullscreenElement) {
        setIsFullscreen(false)
      }
    }
    document.addEventListener('fullscreenchange', handleFullscreenChange)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('fullscreenchange', handleFullscreenChange)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [isFullscreen])

  const applyCameraPreset = useCallback(
    (presetKey, radiusOverride) => {
      if (!controlsRef.current) return
      const controls = controlsRef.current
      const radius = radiusOverride ?? modelStats?.boundingRadius ?? 2.0
      const targetPos = computeCameraPosition(presetKey, radius, DEFAULT_FOV_DEG)
      const camera = controls.object

      if (camera) {
        camera.position.set(...targetPos)
        camera.lookAt(0, 0, 0)
      }
      controls.target.set(0, 0, 0)
      controls.update()
    },
    [modelStats?.boundingRadius]
  )

  const handleModelLoaded = useCallback(
    (stats) => {
      setIsLoading(false)
      setLoadError(null)
      setModelStats(stats)
      if (typeof stats?.groundY === 'number' && Number.isFinite(stats.groundY)) {
        setGroundY(stats.groundY)
      }
      applyCameraPreset('reset', stats?.boundingRadius)
      if (parentOnLoaded) parentOnLoaded(stats)
    },
    [applyCameraPreset, parentOnLoaded]
  )

  const handleModelError = useCallback((err) => {
    setIsLoading(false)
    setLoadProgress(0)
    setLoadError(
      typeof err === 'string'
        ? { type: 'invalid', message: err }
        : err || { type: 'invalid', message: 'Failed to load 3D model.' }
    )
    setModelStats(null)
  }, [])

  const handleModelProgress = useCallback((percent) => {
    setLoadProgress(percent)
  }, [])

  const handleTextureStatus = useCallback((statusObj) => {
    setTextureStatus(statusObj)
  }, [])

  const handleSetCameraView = useCallback(
    (presetKey) => {
      applyCameraPreset(presetKey)
    },
    [applyCameraPreset]
  )

  const handleZoomIn = useCallback(() => {
    const controls = controlsRef.current
    if (!controls?.object) return
    const camera = controls.object
    const offset = camera.position.clone().sub(controls.target)
    const nextLen = Math.max(MIN_CAMERA_DISTANCE, offset.length() * 0.82)
    offset.setLength(nextLen)
    camera.position.copy(controls.target).add(offset)
    controls.update()
  }, [])

  const handleZoomOut = useCallback(() => {
    const controls = controlsRef.current
    if (!controls?.object) return
    const camera = controls.object
    const offset = camera.position.clone().sub(controls.target)
    const nextLen = Math.min(MAX_CAMERA_DISTANCE, offset.length() * 1.22)
    offset.setLength(nextLen)
    camera.position.copy(controls.target).add(offset)
    controls.update()
  }, [])

  const handleToggleFullscreen = useCallback(() => {
    if (!containerRef.current) return
    if (!document.fullscreenElement && !isFullscreen) {
      if (typeof containerRef.current.requestFullscreen === 'function') {
        containerRef.current.requestFullscreen().catch(() => {
          setIsFullscreen(true)
        })
      } else {
        setIsFullscreen(true)
      }
    } else if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {
        setIsFullscreen(false)
      })
    } else {
      setIsFullscreen(false)
    }
  }, [isFullscreen])

  const handleSelectModel = useCallback((url) => {
    setLoadError(null)
    setTextureStatus(null)
    setCurrentUrl(url)
    if (url) {
      setIsLoading(true)
      setLoadProgress(15)
    } else {
      setIsLoading(false)
      setLoadProgress(0)
      setModelStats(null)
      setGroundY(-1.62)
    }
  }, [])

  const handleRetry = useCallback(() => {
    if (!currentUrl) return
    setLoadError(null)
    setIsLoading(true)
    setLoadProgress(10)
    const reloadUrl = currentUrl
    setCurrentUrl('')
    setTimeout(() => setCurrentUrl(reloadUrl), 50)
  }, [currentUrl])

  const defaultCameraPos = computeCameraPosition('reset', 2.0, DEFAULT_FOV_DEG)

  return (
    <div
      ref={containerRef}
      className={`model-viewer-container viewer-bg-${backgroundPreset} ${
        isFullscreen ? 'model-viewer-fullscreen' : ''
      } ${className}`}
      style={{ height: isFullscreen ? '100vh' : height }}
    >
      {/* ── 3D WebGL Canvas wrapped in ErrorBoundary ── */}
      <div className="viewer-canvas-wrapper">
        <ViewerCanvasErrorBoundary
          resetKey={currentUrl}
          fallback={(errMsg) => (
            <ViewerErrorState
              error={{ type: 'invalid', message: errMsg }}
              onRetry={handleRetry}
              onFallback={() => handleSelectModel('/models/sample-polygen.glb')}
            />
          )}
        >
          <Canvas
            shadows
            camera={{ position: defaultCameraPos, fov: DEFAULT_FOV_DEG, near: 0.1, far: 1000 }}
            dpr={[1, 2]}
            gl={{
              antialias: true,
              alpha: true,
              powerPreference: 'high-performance',
              toneMapping: THREE.ACESFilmicToneMapping,
              toneMappingExposure: 0.85,
            }}
          >
            <SceneContent
              modelUrl={currentUrl}
              textureUrl={currentTextureUrl}
              showTexture={showTexture}
              wireframe={wireframe}
              showGrid={showGrid}
              groundY={groundY}
              lightingPreset={lightingPreset}
              onModelLoaded={handleModelLoaded}
              onModelError={handleModelError}
              onModelProgress={handleModelProgress}
              onTextureStatus={handleTextureStatus}
              controlsRef={controlsRef}
            />
          </Canvas>
        </ViewerCanvasErrorBoundary>
      </div>

      {/* ── Overlays: Empty, Loading, Error ── */}
      {!currentUrl && !isLoading && !loadError && (
        <ViewerEmptyState onSelectSample={handleSelectModel} />
      )}

      {isLoading && (
        <ViewerLoadingState
          message={`Loading 3D asset (${
            currentUrl.toLowerCase().endsWith('/asset') || currentUrl.toLowerCase().endsWith('/download')
              ? 'Generated GLB'
              : currentUrl.split('/').pop() || 'GLB'
          })…`}
          progress={loadProgress}
        />
      )}

      {loadError && (
        <ViewerErrorState
          error={loadError}
          onRetry={currentUrl ? handleRetry : undefined}
          onFallback={() => handleSelectModel('/models/sample-polygen.glb')}
        />
      )}

      {/* Texture Notice Overlay when external texture fails */}
      {textureStatus?.status === 'error' && (
        <div className="viewer-texture-notice" role="alert">
          <span>⚠️ {textureStatus.message}</span>
        </div>
      )}

      {/* ── Toolbar & Top Controls ── */}
      <ViewerControls
        onSetCameraView={handleSetCameraView}
        onZoomIn={handleZoomIn}
        onZoomOut={handleZoomOut}
        showGrid={showGrid}
        onToggleGrid={() => setShowGrid((v) => !v)}
        wireframe={wireframe}
        onToggleWireframe={() => setWireframe((v) => !v)}
        showTexture={showTexture}
        onToggleTexture={() => setShowTexture((v) => !v)}
        textureStatus={textureStatus}
        lightingPreset={lightingPreset}
        onSelectLighting={setLightingPreset}
        backgroundPreset={backgroundPreset}
        onSelectBackground={setBackgroundPreset}
        isFullscreen={isFullscreen}
        onToggleFullscreen={handleToggleFullscreen}
        modelStats={modelStats}
        currentModelUrl={currentUrl}
        generationId={generationId}
        generationDurationMs={generationDurationMs}
        assetName={assetName}
        onSelectModel={handleSelectModel}
        canDownload={canDownload && !loadError}
        isDownloading={isDownloading}
        onDownload={onDownload}
      />

      {/* Navigation Hint */}
      <div className="viewer-instructions-hint" aria-hidden="true">
        <span>Rotate: Left Click | Pan: Right Click | Zoom: Scroll</span>
      </div>
    </div>
  )
}

export default ModelViewer
