import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  classifyModelUrl,
  classifyLoaderError,
  disposeThreeObject,
  computeCameraPosition,
  inspectGlbCompatibility,
} from '../components/ModelViewer/viewerUtils.js'
import ModelViewer from '../components/ModelViewer/ModelViewer.jsx'
import ViewerControls from '../components/ModelViewer/ViewerControls.jsx'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const { orbitPropsSpy, mockCamera, mockTarget, mockUpdate } = vi.hoisted(() => {
  const cam = {
    position: {
      x: 3.5,
      y: 2.5,
      z: 4.5,
      set(x, y, z) { this.x = x; this.y = y; this.z = z },
      copy(v) { this.x = v.x; this.y = v.y; this.z = v.z; return this },
      clone() {
        return {
          x: this.x,
          y: this.y,
          z: this.z,
          sub(t) {
            this.x -= t.x; this.y -= t.y; this.z -= t.z
            return this
          },
          length() { return Math.hypot(this.x, this.y, this.z) },
          setLength(len) {
            const cur = this.length() || 1
            const scale = len / cur
            this.x *= scale; this.y *= scale; this.z *= scale
            return this
          },
        }
      },
      add(v) { this.x += v.x; this.y += v.y; this.z += v.z; return this },
    },
    lookAt: vi.fn(),
  }
  const tgt = {
    x: 0,
    y: 0,
    z: 0,
    set(x, y, z) { this.x = x; this.y = y; this.z = z },
  }
  return {
    orbitPropsSpy: vi.fn(),
    mockCamera: cam,
    mockTarget: tgt,
    mockUpdate: vi.fn(),
  }
})

vi.mock('@react-three/fiber', () => ({
  Canvas: ({ children }) => <div data-testid="r3f-canvas">{children}</div>,
  useThree: () => ({ gl: null, scene: {} }),
}))

vi.mock('@react-three/drei', async () => {
  const React = await import('react')
  const MockOrbitControls = React.forwardRef((props, ref) => {
    orbitPropsSpy(props)
    React.useImperativeHandle(ref, () => ({
      object: mockCamera,
      target: mockTarget,
      update: mockUpdate,
    }))
    return <div data-testid="orbit-controls" />
  })
  MockOrbitControls.displayName = 'MockOrbitControls'
  return {
    OrbitControls: MockOrbitControls,
    ContactShadows: () => <div data-testid="contact-shadows" />,
  }
})

vi.mock('../components/ModelViewer/ModelLoader.jsx', () => ({
  default: ({ url }) => <div data-testid="mock-model-loader" data-url={url} />,
}))

describe('Interactive GLB Model Viewer', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('Sample GLB Asset Integrity', () => {
    it('loads and parses public/models/sample-polygen.glb cleanly with GLTFLoader', async () => {
      const glbPath = path.resolve(__dirname, '../../public/models/sample-polygen.glb')
      expect(fs.existsSync(glbPath)).toBe(true)

      const rawBuf = fs.readFileSync(glbPath)
      // Copy bytes into a jsdom-realm ArrayBuffer so instanceof ArrayBuffer matches inside GLTFLoader
      const uint8 = new Uint8Array(rawBuf.length)
      uint8.set(rawBuf)

      const loader = new GLTFLoader()
      const gltf = await new Promise((resolve, reject) => {
        loader.parse(uint8.buffer, '', resolve, reject)
      })

      expect(gltf.scene).toBeDefined()
      let meshCount = 0
      let vertexCount = 0
      gltf.scene.traverse((child) => {
        if (child.isMesh) {
          meshCount += 1
          vertexCount += child.geometry.attributes.position.count
          expect(child.geometry.attributes.normal).toBeDefined()
          expect(child.material).toBeDefined()
        }
      })

      expect(meshCount).toBeGreaterThan(0)
      expect(vertexCount).toBeGreaterThan(0)

      const compat = inspectGlbCompatibility(gltf.scene)
      expect(compat.hasUV).toBe(true)
      expect(compat.hasEmbeddedMaterials).toBe(true)
      expect(compat.materialNames).toContain('PolyGenSamplePBR')
    })

    it('detects base-color PBR texture and sRGB color space cleanly', () => {
      const group = new THREE.Group()
      const geo = new THREE.BoxGeometry(1, 1, 1)
      const tex = new THREE.Texture()
      const mat = new THREE.MeshStandardMaterial({
        name: 'PolyGen_Textured_Material',
        map: tex,
        metalness: 0.2,
        roughness: 0.6,
      })
      group.add(new THREE.Mesh(geo, mat))

      const compat = inspectGlbCompatibility(group)
      expect(compat.hasUV).toBe(true)
      expect(compat.hasEmbeddedTexture).toBe(true)
      expect(compat.metallicFactor).toBe(0.2)
      expect(compat.roughnessFactor).toBe(0.6)
      expect(tex.colorSpace).toBe(THREE.SRGBColorSpace)
    })
  })

  describe('URL & Error Classification', () => {
    it('accepts GLB, GLTF, OBJ, and backend /asset endpoints', () => {
      expect(classifyModelUrl('/models/sample-polygen.glb')).toEqual({
        supported: true,
        type: 'gltf',
      })
      expect(classifyModelUrl('http://localhost:8000/api/v1/generations/abc/asset')).toEqual({
        supported: true,
        type: 'gltf',
      })
      expect(classifyModelUrl('/models/sample-crystal.obj')).toEqual({
        supported: true,
        type: 'obj',
      })
    })

    it('rejects unsupported 3D file extensions gracefully', () => {
      const fbxResult = classifyModelUrl('/models/character.fbx')
      expect(fbxResult.supported).toBe(false)
      expect(fbxResult.reason).toContain('.FBX')

      const stlResult = classifyModelUrl('/models/bracket.stl')
      expect(stlResult.supported).toBe(false)
      expect(stlResult.reason).toContain('.STL')
    })

    it('distinguishes failed download vs invalid GLB errors', () => {
      const downloadErr = classifyLoaderError(
        { target: { status: 404 }, message: '404 Not Found' },
        '/models/missing.glb',
        'gltf'
      )
      expect(downloadErr.type).toBe('download')
      expect(downloadErr.message).toContain('HTTP 404')

      const invalidErr = classifyLoaderError(
        new Error('THREE.GLTFLoader: Unexpected token in JSON'),
        '/models/corrupt.glb',
        'gltf'
      )
      expect(invalidErr.type).toBe('invalid')
      expect(invalidErr.message).toContain('Invalid or corrupt GLB/GLTF')
    })
  })

  describe('Three.js Resource Disposal (Performance)', () => {
    it('disposes geometry, materials, and texture maps on replaced objects', () => {
      const geoDispose = vi.fn()
      const matDispose = vi.fn()
      const texDispose = vi.fn()
      const clayDispose = vi.fn()

      const group = new THREE.Group()
      const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(1, 1, 1),
        new THREE.MeshStandardMaterial()
      )
      mesh.geometry.dispose = geoDispose
      mesh.material.map = { dispose: texDispose }
      mesh.material.dispose = matDispose
      mesh.userData.__clayMaterial = { dispose: clayDispose }
      group.add(mesh)

      disposeThreeObject(group)

      expect(geoDispose).toHaveBeenCalledTimes(1)
      expect(matDispose).toHaveBeenCalledTimes(1)
      expect(texDispose).toHaveBeenCalledTimes(1)
      expect(clayDispose).toHaveBeenCalledTimes(1)
    })
  })

  describe('Camera Framing & Dimension Adaptation', () => {
    it('scales camera framing distance proportionally with bounding radius', () => {
      const smallCam = computeCameraPosition('reset', 1.0, 45)
      const largeCam = computeCameraPosition('reset', 4.0, 45)

      const smallDist = Math.hypot(...smallCam)
      const largeDist = Math.hypot(...largeCam)
      expect(largeDist).toBeGreaterThan(smallDist)

      const fitCam = computeCameraPosition('fit', 2.0, 45)
      const resetCam = computeCameraPosition('reset', 2.0, 45)
      expect(Math.hypot(...fitCam)).toBeLessThan(Math.hypot(...resetCam))
    })
  })

  describe('Viewer Toolbar, Interactive Controls, and States', () => {
    it('configures OrbitControls with rotation, zoom, pan, and damping enabled', () => {
      render(<ModelViewer modelUrl="/models/sample-polygen.glb" />)

      expect(screen.getByTestId('r3f-canvas')).toBeInTheDocument()
      expect(screen.getByTestId('mock-model-loader')).toHaveAttribute(
        'data-url',
        '/models/sample-polygen.glb'
      )
      expect(orbitPropsSpy).toHaveBeenCalled()
      const lastCall = orbitPropsSpy.mock.calls.at(-1)[0]
      expect(lastCall.enableRotate).toBe(true)
      expect(lastCall.enableZoom).toBe(true)
      expect(lastCall.enablePan).toBe(true)
      expect(lastCall.enableDamping).toBe(true)
    })

    it('renders empty state when no model URL is provided', () => {
      render(<ModelViewer modelUrl="" />)

      expect(screen.getByText(/Your 3D model will appear here/i)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Load Sample Asset \(GLB\)/i })).toBeInTheDocument()
    })

    it('renders Reset View, Fit to View, Zoom In, Zoom Out, Grid Toggle, Model Info, and Fullscreen toolbar controls', () => {
      const onSetCameraView = vi.fn()
      const onZoomIn = vi.fn()
      const onZoomOut = vi.fn()
      const onToggleGrid = vi.fn()
      const onToggleWireframe = vi.fn()
      const onToggleFullscreen = vi.fn()

      render(
        <ViewerControls
          onSetCameraView={onSetCameraView}
          onZoomIn={onZoomIn}
          onZoomOut={onZoomOut}
          showGrid={true}
          onToggleGrid={onToggleGrid}
          wireframe={false}
          onToggleWireframe={onToggleWireframe}
          isFullscreen={false}
          onToggleFullscreen={onToggleFullscreen}
          generationDurationMs={4500}
          modelStats={{
            url: '/models/sample-polygen.glb',
            format: 'GLB / GLTF',
            fileSizeBytes: 7676,
            hasUV: true,
            vertices: 192,
            triangles: 64,
            meshCount: 1,
            dimensions: { x: '2.30', y: '3.20', z: '2.30' },
          }}
          currentModelUrl="/models/sample-polygen.glb"
          assetName="Sample Crystal (GLB)"
        />
      )

      fireEvent.click(screen.getByRole('button', { name: /Reset View/i }))
      expect(onSetCameraView).toHaveBeenCalledWith('reset')

      fireEvent.click(screen.getByRole('button', { name: /Fit Model to View/i }))
      expect(onSetCameraView).toHaveBeenCalledWith('fit')

      fireEvent.click(screen.getByRole('button', { name: /Zoom In/i }))
      expect(onZoomIn).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: /Zoom Out/i }))
      expect(onZoomOut).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: /Toggle Grid/i }))
      expect(onToggleGrid).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: /Toggle Wireframe/i }))
      expect(onToggleWireframe).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: /Toggle Fullscreen/i }))
      expect(onToggleFullscreen).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: /Model Information/i }))
      expect(screen.getByText(/Model Information/i)).toBeInTheDocument()
      expect(screen.getByText(/GLB \/ GLTF/i)).toBeInTheDocument()
      expect(screen.getByText(/7\.5 KB/i)).toBeInTheDocument()
      expect(screen.getByText(/4\.5s/i)).toBeInTheDocument()
      expect(screen.getByText(/Valid UV Coordinates/i)).toBeInTheDocument()
      expect(screen.getByText(/2\.30m × 3\.20m × 2\.30m/i)).toBeInTheDocument()
    })

    it('toggles fullscreen class on ModelViewer when fullscreen button is clicked', () => {
      const { container } = render(<ModelViewer modelUrl="/models/sample-polygen.glb" />)

      const viewerRoot = container.querySelector('.model-viewer-container')
      expect(viewerRoot).not.toHaveClass('model-viewer-fullscreen')

      const fsBtn = screen.getByRole('button', { name: /Toggle Fullscreen/i })
      fireEvent.click(fsBtn)

      expect(viewerRoot).toHaveClass('model-viewer-fullscreen')

      fireEvent.keyDown(document, { key: 'Escape' })
      expect(viewerRoot).not.toHaveClass('model-viewer-fullscreen')
    })

    it('updates camera distance on Zoom In / Zoom Out and resets panned target on Reset View', () => {
      mockCamera.position.set(0, 0, 10)
      mockTarget.set(2, 1, 0)

      render(<ModelViewer modelUrl="/models/sample-polygen.glb" />)

      const distBeforeZoom = Math.hypot(
        mockCamera.position.x - mockTarget.x,
        mockCamera.position.y - mockTarget.y,
        mockCamera.position.z - mockTarget.z
      )

      fireEvent.click(screen.getByRole('button', { name: /Zoom In/i }))
      const distAfterZoomIn = Math.hypot(
        mockCamera.position.x - mockTarget.x,
        mockCamera.position.y - mockTarget.y,
        mockCamera.position.z - mockTarget.z
      )
      expect(distAfterZoomIn).toBeLessThan(distBeforeZoom)

      fireEvent.click(screen.getByRole('button', { name: /Zoom Out/i }))
      const distAfterZoomOut = Math.hypot(
        mockCamera.position.x - mockTarget.x,
        mockCamera.position.y - mockTarget.y,
        mockCamera.position.z - mockTarget.z
      )
      expect(distAfterZoomOut).toBeGreaterThan(distAfterZoomIn)

      // Reset View must re-center panned OrbitControls target to origin [0, 0, 0]
      fireEvent.click(screen.getByRole('button', { name: /Reset View/i }))
      expect(mockTarget.x).toBe(0)
      expect(mockTarget.y).toBe(0)
      expect(mockTarget.z).toBe(0)
      expect(mockCamera.lookAt).toHaveBeenCalledWith(0, 0, 0)
      expect(mockUpdate).toHaveBeenCalled()
    })
  })
})
