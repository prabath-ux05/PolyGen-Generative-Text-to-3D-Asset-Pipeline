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
 * Computes crease-angle-aware smooth vertex normals ONLY when a BufferGeometry
 * lacks authored NORMAL attributes. Works on both indexed and split-vertex meshes
 * so curved surfaces (tires, cylinders, spheres) shade smoothly while sharp edges stay crisp.
 */
export function computeCreaseNormalsForGeometry(geometry, creaseAngleDeg = 45) {
  if (!geometry || !geometry.attributes?.position) return false
  if (geometry.attributes.normal) return false

  const posAttr = geometry.attributes.position
  const vertexCount = posAttr.count
  const indexAttr = geometry.index
  const triCount = indexAttr ? Math.floor(indexAttr.count / 3) : Math.floor(vertexCount / 3)
  if (triCount <= 0) {
    geometry.computeVertexNormals()
    return true
  }

  const getIdx = (k) => (indexAttr ? indexAttr.getX(k) : k)
  const cosThreshold = Math.cos((creaseAngleDeg * Math.PI) / 180)
  const QUANT = 10000 // 0.0001 m spatial hash bucket for matching split coincident vertices

  const faceNormals = new Float32Array(triCount * 3)
  const faceAreas = new Float32Array(triCount)
  const vertexBuckets = new Map()
  const triKeys = new Array(triCount * 3)

  const ax = new THREE.Vector3()
  const bx = new THREE.Vector3()
  const cx = new THREE.Vector3()
  const ab = new THREE.Vector3()
  const ac = new THREE.Vector3()
  const cross = new THREE.Vector3()

  for (let t = 0; t < triCount; t += 1) {
    const i0 = getIdx(t * 3)
    const i1 = getIdx(t * 3 + 1)
    const i2 = getIdx(t * 3 + 2)
    ax.fromBufferAttribute(posAttr, i0)
    bx.fromBufferAttribute(posAttr, i1)
    cx.fromBufferAttribute(posAttr, i2)
    ab.subVectors(bx, ax)
    ac.subVectors(cx, ax)
    cross.crossVectors(ab, ac)
    const area2 = cross.length()
    faceAreas[t] = area2 * 0.5
    if (area2 > 1e-12) {
      cross.multiplyScalar(1 / area2)
    } else {
      cross.set(0, 1, 0)
    }
    faceNormals[t * 3] = cross.x
    faceNormals[t * 3 + 1] = cross.y
    faceNormals[t * 3 + 2] = cross.z

    const corners = [
      [i0, ax],
      [i1, bx],
      [i2, cx],
    ]
    for (let c = 0; c < 3; c += 1) {
      const pt = corners[c][1]
      const key = `${Math.round(pt.x * QUANT)}_${Math.round(pt.y * QUANT)}_${Math.round(pt.z * QUANT)}`
      triKeys[t * 3 + c] = key
      let list = vertexBuckets.get(key)
      if (!list) {
        list = []
        vertexBuckets.set(key, list)
      }
      list.push(t)
    }
  }

  const normals = new Float32Array(vertexCount * 3)
  for (let t = 0; t < triCount; t += 1) {
    const fnx = faceNormals[t * 3]
    const fny = faceNormals[t * 3 + 1]
    const fnz = faceNormals[t * 3 + 2]
    for (let c = 0; c < 3; c += 1) {
      const vIdx = getIdx(t * 3 + c)
      const list = vertexBuckets.get(triKeys[t * 3 + c]) || []
      let sx = 0
      let sy = 0
      let sz = 0
      for (let j = 0; j < list.length; j += 1) {
        const adj = list[j]
        const anx = faceNormals[adj * 3]
        const any = faceNormals[adj * 3 + 1]
        const anz = faceNormals[adj * 3 + 2]
        const dot = fnx * anx + fny * any + fnz * anz
        if (adj === t || dot >= cosThreshold) {
          const w = faceAreas[adj] || 1
          sx += anx * w
          sy += any * w
          sz += anz * w
        }
      }
      const len = Math.hypot(sx, sy, sz)
      if (len > 1e-12) {
        normals[vIdx * 3] = sx / len
        normals[vIdx * 3 + 1] = sy / len
        normals[vIdx * 3 + 2] = sz / len
      } else {
        normals[vIdx * 3] = fnx
        normals[vIdx * 3 + 1] = fny
        normals[vIdx * 3 + 2] = fnz
      }
    }
  }

  geometry.setAttribute('normal', new THREE.BufferAttribute(normals, 3))
  return true
}

/**
 * Inspects a loaded Three.js object/scene for UV coordinates, normals, embedded PBR textures,
 * and material properties compatible with PolyGen's mesh/texture processing pipeline.
 */
export function inspectGlbCompatibility(rootObject) {
  const report = {
    meshCount: 0,
    uvMeshCount: 0,
    normalMeshCount: 0,
    hasUV: false,
    hasNormals: false,
    hasEmbeddedMaterials: false,
    hasEmbeddedTexture: false,
    missingTextureCount: 0,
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
    if (child.geometry?.attributes?.normal) {
      report.normalMeshCount += 1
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

      const colorTextures = [mat.map, mat.emissiveMap]
      for (const tex of colorTextures) {
        if (!tex) continue
        report.hasEmbeddedTexture = true
        if (!tex.image) report.missingTextureCount += 1
        if (tex.colorSpace !== THREE.SRGBColorSpace) {
          tex.colorSpace = THREE.SRGBColorSpace
          tex.needsUpdate = true
        }
      }

      const dataTextures = [mat.normalMap, mat.roughnessMap, mat.metalnessMap, mat.aoMap]
      for (const tex of dataTextures) {
        if (!tex) continue
        report.hasEmbeddedTexture = true
        if (!tex.image) report.missingTextureCount += 1
        if (tex.colorSpace !== THREE.NoColorSpace) {
          tex.colorSpace = THREE.NoColorSpace
          tex.needsUpdate = true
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
  report.hasNormals = report.meshCount > 0 && report.normalMeshCount === report.meshCount
  return report
}
