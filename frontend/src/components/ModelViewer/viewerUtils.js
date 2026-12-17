import * as THREE from 'three'

export const DEFAULT_FOV_DEG = 45
export const MIN_CAMERA_DISTANCE = 1.2
export const MAX_CAMERA_DISTANCE = 25

function sanitizeErrorPath(text = '') {
  return String(text)
    .replace(/file:\/\/[^\s'"]+/gi, '[restricted-path]')
    .replace(/[A-Za-z]:\\[^\s'"]+/g, '[server-path]')
    .replace(/\\\\[^\s'"]+/g, '[server-path]')
    .replace(/\/(?:Users|home|var|tmp|app|srv|opt|etc|root|artifacts)\/[^\s'"]*/gi, '[server-path]')
}

/**
 * Classifies a model URL to determine whether it is supported and which Three.js loader to use.
 */
export function classifyModelUrl(url) {
  if (!url || typeof url !== 'string' || !url.trim()) {
    return { supported: false, type: null, reason: 'No model URL provided.' }
  }

  const trimmed = url.trim()

  // Reject local/server filesystem paths, directory traversal, or unsafe URI schemes
  if (
    /^[a-zA-Z]:[\\/]/.test(trimmed) ||
    trimmed.startsWith('\\\\') ||
    /^(file|javascript|vbscript):/i.test(trimmed) ||
    /^\/(users|home|var|tmp|app|srv|opt|etc|root|artifacts)(\/|$)/i.test(trimmed) ||
    trimmed.includes('..') ||
    /\s/.test(trimmed)
  ) {
    return {
      supported: false,
      type: null,
      reason: 'Invalid or restricted 3D asset URL.',
    }
  }

  const cleanUrl = trimmed.split('?')[0].split('#')[0].toLowerCase()

  if (
    cleanUrl.endsWith('.glb') ||
    cleanUrl.endsWith('.gltf') ||
    cleanUrl.endsWith('/asset') ||
    cleanUrl.endsWith('/download')
  ) {
    return { supported: true, type: 'gltf' }
  }

  if (cleanUrl.endsWith('.obj')) {
    return { supported: true, type: 'obj' }
  }

  if (cleanUrl.startsWith('blob:') || cleanUrl.startsWith('data:')) {
    if (cleanUrl.includes('obj')) {
      return { supported: true, type: 'obj' }
    }
    return { supported: true, type: 'gltf' }
  }

  const extMatch = cleanUrl.match(/\.([a-z0-9]+)$/)
  const ext = extMatch ? `.${extMatch[1]}` : 'unknown'
  return {
    supported: false,
    type: null,
    extension: ext,
    reason: `Unsupported 3D model format (${ext.toUpperCase()}). PolyGen viewer supports GLB, GLTF, and OBJ files.`,
  }
}

/**
 * Classifies loader errors into distinct UI states: 'download' | 'invalid' | 'unsupported'.
 */
export function classifyLoaderError(err, url, loaderType = 'gltf') {
  const status = err?.target?.status || err?.status
  const rawMessage = sanitizeErrorPath(err?.message || '')
  const lowerMsg = rawMessage.toLowerCase()

  if (
    status === 404 ||
    status === 403 ||
    status === 409 ||
    status >= 500 ||
    lowerMsg.includes('404') ||
    lowerMsg.includes('409') ||
    lowerMsg.includes('failed to fetch') ||
    lowerMsg.includes('network') ||
    lowerMsg.includes('http')
  ) {
    const statusLabel = status ? `HTTP ${status}` : 'Network Error'
    return {
      type: 'download',
      message: `Failed to download 3D model (${statusLabel}): ${sanitizeErrorPath(url || '')}`,
    }
  }

  if (
    lowerMsg.includes('gltf') ||
    lowerMsg.includes('glb') ||
    lowerMsg.includes('magic') ||
    lowerMsg.includes('unexpected token') ||
    lowerMsg.includes('json') ||
    lowerMsg.includes('rangeerror') ||
    lowerMsg.includes('typed array') ||
    lowerMsg.includes('invalid')
  ) {
    return {
      type: 'invalid',
      message:
        loaderType === 'gltf'
          ? `Invalid or corrupt GLB/GLTF file: ${rawMessage || 'Malformed binary glTF payload.'}`
          : `Invalid or corrupt OBJ file: ${rawMessage || 'Malformed Wavefront geometry.'}`,
    }
  }

  return {
    type: loaderType === 'gltf' ? 'invalid' : 'download',
    message: rawMessage || 'Unable to load or parse the 3D model file.',
  }
}

/**
 * Disposes Three.js geometries, materials, and texture maps to release GPU memory.
 */
export function disposeThreeObject(obj) {
  if (!obj) return
  const target = obj.scene || obj
  if (typeof target.traverse !== 'function') return

  const textureProps = [
    'map',
    'normalMap',
    'roughnessMap',
    'metalnessMap',
    'emissiveMap',
    'aoMap',
    'alphaMap',
    'bumpMap',
    'displacementMap',
  ]

  target.traverse((child) => {
    if (child.geometry && typeof child.geometry.dispose === 'function') {
      child.geometry.dispose()
    }

    const materialsToDispose = []
    if (child.material) {
      if (Array.isArray(child.material)) {
        materialsToDispose.push(...child.material)
      } else {
        materialsToDispose.push(child.material)
      }
    }
    if (child.userData?.__originalMaterial) {
      if (Array.isArray(child.userData.__originalMaterial)) {
        materialsToDispose.push(...child.userData.__originalMaterial)
      } else {
        materialsToDispose.push(child.userData.__originalMaterial)
      }
    }
    if (child.userData?.__clayMaterial) {
      materialsToDispose.push(child.userData.__clayMaterial)
    }
    if (child.userData?.__texturedMaterial) {
      materialsToDispose.push(child.userData.__texturedMaterial)
    }
    if (child.userData?.__fallbackMaterial) {
      materialsToDispose.push(child.userData.__fallbackMaterial)
    }

    const disposedSet = new Set()
    for (const mat of materialsToDispose) {
      if (!mat || disposedSet.has(mat)) continue
      disposedSet.add(mat)
      for (const prop of textureProps) {
        if (mat[prop] && typeof mat[prop].dispose === 'function') {
          mat[prop].dispose()
        }
      }
      if (typeof mat.dispose === 'function') {
        mat.dispose()
      }
    }
  })
}

/**
 * Computes an optimal camera position for a given preset and model bounding radius.
 */
export function computeCameraPosition(presetKey = 'reset', boundingRadius = 2.0, fovDeg = DEFAULT_FOV_DEG) {
  const safeRadius = Number.isFinite(boundingRadius) && boundingRadius > 0 ? boundingRadius : 2.0
  const fovRad = (fovDeg * Math.PI) / 180
  const fitDistance = (safeRadius / Math.sin(fovRad / 2)) * 1.25

  const directions = {
    reset: new THREE.Vector3(3.5, 2.4, 4.5).normalize(),
    fit: new THREE.Vector3(3.0, 2.0, 3.8).normalize(),
    front: new THREE.Vector3(0, 0, 1),
    side: new THREE.Vector3(1, 0, 0),
    top: new THREE.Vector3(0, 1, 0.001).normalize(),
    iso: new THREE.Vector3(1, 0.78, 1).normalize(),
  }

  const dir = directions[presetKey] || directions.reset
  const multiplier = presetKey === 'fit' ? 0.92 : presetKey === 'reset' ? 1.05 : 1.0
  const dist = Math.max(MIN_CAMERA_DISTANCE, Math.min(MAX_CAMERA_DISTANCE, fitDistance * multiplier))
  const pos = dir.clone().multiplyScalar(dist)
  return [pos.x, pos.y, pos.z]
}

/**
 * Inspects a loaded Three.js object/scene for UV coordinates, embedded PBR textures,
 * and material properties compatible with PolyGen's mesh/texture processing pipeline.
 */
export function inspectGlbCompatibility(rootObject) {
  const report = {
    meshCount: 0,
    uvMeshCount: 0,
    hasUV: false,
    hasEmbeddedMaterials: false,
    hasEmbeddedTexture: false,
    materialNames: [],
    metallicFactor: null,
    roughnessFactor: null,
    doubleSided: false,
  }

  if (!rootObject || typeof rootObject.traverse !== 'function') {
    return report
  }

  const seenMatNames = new Set()

  rootObject.traverse((child) => {
    if (!child.isMesh) return
    report.meshCount += 1

    if (child.geometry?.attributes?.uv) {
      report.uvMeshCount += 1
    }

    const materials = Array.isArray(child.material)
      ? child.material
      : child.material
      ? [child.material]
      : []

    for (const mat of materials) {
      if (!mat) continue
      report.hasEmbeddedMaterials = true

      if (mat.name && !seenMatNames.has(mat.name)) {
        seenMatNames.add(mat.name)
        report.materialNames.push(mat.name)
      }

      if (
        mat.map ||
        mat.normalMap ||
        mat.roughnessMap ||
        mat.metalnessMap ||
        mat.emissiveMap ||
        mat.aoMap
      ) {
        report.hasEmbeddedTexture = true
        if (mat.map && mat.map.colorSpace !== THREE.SRGBColorSpace) {
          mat.map.colorSpace = THREE.SRGBColorSpace
          mat.map.needsUpdate = true
        }
      }

      if (report.metallicFactor === null && typeof mat.metalness === 'number') {
        report.metallicFactor = Number(mat.metalness.toFixed(2))
      }
      if (report.roughnessFactor === null && typeof mat.roughness === 'number') {
        report.roughnessFactor = Number(mat.roughness.toFixed(2))
      }
      if (mat.side === THREE.DoubleSide) {
        report.doubleSided = true
      }
    }
  })

  report.hasUV = report.meshCount > 0 && report.uvMeshCount > 0
  return report
}
