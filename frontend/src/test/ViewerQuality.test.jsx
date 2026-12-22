import { describe, it, expect } from 'vitest'
import * as THREE from 'three'
import {
  computeCreaseNormalsForGeometry,
  inspectGlbCompatibility,
} from '../components/ModelViewer/viewerUtils.js'

describe('Viewer normals & PBR compatibility improvements', () => {
  it('computes smooth normals on split-vertex curved sphere without existing NORMAL attributes', () => {
    const indexed = new THREE.SphereGeometry(1, 16, 12)
    const nonIndexed = indexed.toNonIndexed()
    nonIndexed.deleteAttribute('normal')

    const applied = computeCreaseNormalsForGeometry(nonIndexed, 45)
    expect(applied).toBe(true)
    const nAttr = nonIndexed.attributes.normal
    const pAttr = nonIndexed.attributes.position
    expect(nAttr).toBeDefined()

    // Smooth vertex normals on a unit sphere must closely match radial position vectors
    let minDot = 1
    for (let i = 0; i < pAttr.count; i += 1) {
      const p = new THREE.Vector3().fromBufferAttribute(pAttr, i).normalize()
      const n = new THREE.Vector3().fromBufferAttribute(nAttr, i).normalize()
      minDot = Math.min(minDot, p.dot(n))
    }
    expect(minDot).toBeGreaterThan(0.96)

    indexed.dispose()
    nonIndexed.dispose()
  })

  it('keeps 90-degree box edges crisp and never overwrites authored normals', () => {
    const box = new THREE.BoxGeometry(1, 1, 1).toNonIndexed()
    box.deleteAttribute('normal')

    expect(computeCreaseNormalsForGeometry(box, 45)).toBe(true)
    const nAttr = box.attributes.normal
    for (let i = 0; i < nAttr.count; i += 1) {
      const n = new THREE.Vector3().fromBufferAttribute(nAttr, i)
      expect(Math.max(Math.abs(n.x), Math.abs(n.y), Math.abs(n.z))).toBeGreaterThan(0.999)
    }

    // Must NOT overwrite existing authored normals
    const sentinel = nAttr.getX(0)
    expect(computeCreaseNormalsForGeometry(box, 45)).toBe(false)
    expect(box.attributes.normal.getX(0)).toBe(sentinel)

    box.dispose()
  })

  it('inspects normal presence, missing textures, and enforces colorSpace on color vs data maps', () => {
    const geom = new THREE.BoxGeometry(1, 1, 1)
    const colorTex = new THREE.Texture()
    colorTex.colorSpace = THREE.NoColorSpace
    const normalTex = new THREE.Texture()
    normalTex.colorSpace = THREE.SRGBColorSpace
    const mat = new THREE.MeshStandardMaterial({
      name: 'car_paint',
      map: colorTex,
      normalMap: normalTex,
      metalness: 0.7,
      roughness: 0.25,
    })
    const mesh = new THREE.Mesh(geom, mat)
    const group = new THREE.Group()
    group.add(mesh)

    const report = inspectGlbCompatibility(group)
    expect(report.hasNormals).toBe(true)
    expect(report.normalMeshCount).toBe(1)
    expect(report.hasUV).toBe(true)
    expect(report.hasEmbeddedTexture).toBe(true)
    expect(report.missingTextureCount).toBe(2) // bare Texture() has no .image
    expect(colorTex.colorSpace).toBe(THREE.SRGBColorSpace)
    expect(normalTex.colorSpace).toBe(THREE.NoColorSpace)

    geom.dispose()
    colorTex.dispose()
    normalTex.dispose()
    mat.dispose()
  })
})
