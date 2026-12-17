import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { classifyModelUrl, disposeThreeObject } from '../components/ModelViewer/viewerUtils.js'

const THUMB_WIDTH = 384
const THUMB_HEIGHT = 240

const thumbnailCache = new Map()
const inflightRenders = new Map()
let renderQueue = Promise.resolve()
let sharedRenderer = null
let sharedEnvTexture = null

/**
 * Checks whether an asset has a genuine completed GLB/GLTF model URL suitable
 * for live offscreen WebGL thumbnail rendering (excluding mismatched sample OBJs).
 */
export function isLiveGlbPreviewEligible(asset) {
  if (!asset || asset.status !== 'completed' || !asset.modelUrl) {
    return false
  }
  const classification = classifyModelUrl(asset.modelUrl)
  return Boolean(classification.supported && classification.type === 'gltf')
}

export function getCachedGlbThumbnail(modelUrl) {
  if (!modelUrl) return null
  return thumbnailCache.get(modelUrl) || null
}

export function clearGlbThumbnailCache() {
  thumbnailCache.clear()
}

function getSharedRenderer() {
  if (sharedRenderer) return sharedRenderer
  if (typeof document === 'undefined') return null

  const canvas = document.createElement('canvas')
  canvas.width = THUMB_WIDTH
  canvas.height = THUMB_HEIGHT

  // Gracefully skip offscreen WebGL initialization when WebGL is unavailable (e.g. jsdom)
  const hasWebGl =
    typeof canvas.getContext === 'function' &&
    Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  if (!hasWebGl) {
    return null
  }

  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
    powerPreference: 'low-power',
  })
  renderer.setSize(THUMB_WIDTH, THUMB_HEIGHT, false)
  renderer.setPixelRatio(1)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.1

  try {
    const pmrem = new THREE.PMREMGenerator(renderer)
    const roomEnv = new RoomEnvironment()
    sharedEnvTexture = pmrem.fromScene(roomEnv, 0.04).texture
    roomEnv.dispose()
    pmrem.dispose()
  } catch {
    sharedEnvTexture = null
  }

  sharedRenderer = renderer
  return sharedRenderer
}

function renderSceneSnapshot(modelUrl) {
  return new Promise((resolve) => {
    const renderer = (() => {
      try {
        return getSharedRenderer()
      } catch {
        return null
      }
    })()

    if (!renderer) {
      resolve(null)
      return
    }

    const loader = new GLTFLoader()
    loader.load(
      modelUrl,
      (gltf) => {
        const root = gltf?.scene || gltf?.scenes?.[0]
        if (!root) {
          resolve(null)
          return
        }

        const scene = new THREE.Scene()
        if (sharedEnvTexture) {
          scene.environment = sharedEnvTexture
        }

        // Studio lighting setup matching ModelViewer
        const ambient = new THREE.AmbientLight('#ffffff', 0.8)
        const hemi = new THREE.HemisphereLight('#c7d2fe', '#0f172a', 0.7)
        const keyLight = new THREE.DirectionalLight('#ffffff', 1.8)
        keyLight.position.set(5, 8, 6)
        const fillLight = new THREE.DirectionalLight('#818cf8', 0.9)
        fillLight.position.set(-5, 3, -4)
        const rimLight = new THREE.DirectionalLight('#38bdf8', 0.7)
        rimLight.position.set(0, -4, -6)

        scene.add(ambient, hemi, keyLight, fillLight, rimLight)

        // Center and normalize to unit bounding box
        const box = new THREE.Box3().setFromObject(root)
        if (!box.isEmpty()) {
          const size = new THREE.Vector3()
          const center = new THREE.Vector3()
          box.getSize(size)
          box.getCenter(center)
          const maxDim = Math.max(size.x, size.y, size.z) || 1
          const scale = 2.0 / maxDim
          root.position.sub(center)
          root.scale.multiplyScalar(scale)
          root.position.multiplyScalar(scale)
        }

        scene.add(root)

        const camera = new THREE.PerspectiveCamera(40, THUMB_WIDTH / THUMB_HEIGHT, 0.1, 100)
        camera.position.set(2.5, 1.85, 2.8)
        camera.lookAt(0, 0, 0)

        try {
          renderer.render(scene, camera)
          const dataUrl = renderer.domElement.toDataURL('image/png')
          disposeThreeObject(root)
          resolve(dataUrl && dataUrl.startsWith('data:image/') ? dataUrl : null)
        } catch {
          disposeThreeObject(root)
          resolve(null)
        }
      },
      undefined,
      () => {
        resolve(null)
      }
    )
  })
}

/**
 * Queues an offscreen GLB snapshot capture on a single shared WebGL context.
 * Returns a PNG data URL on success, or null if WebGL / network is unavailable.
 */
export function renderGlbThumbnail(modelUrl) {
  if (!modelUrl || typeof window === 'undefined') {
    return Promise.resolve(null)
  }

  if (thumbnailCache.has(modelUrl)) {
    return Promise.resolve(thumbnailCache.get(modelUrl))
  }

  if (inflightRenders.has(modelUrl)) {
    return inflightRenders.get(modelUrl)
  }

  const jobPromise = (renderQueue = renderQueue
    .catch(() => null)
    .then(() => renderSceneSnapshot(modelUrl))
    .then((dataUrl) => {
      if (dataUrl) {
        thumbnailCache.set(modelUrl, dataUrl)
      }
      inflightRenders.delete(modelUrl)
      return dataUrl
    }))

  inflightRenders.set(modelUrl, jobPromise)
  return jobPromise
}
