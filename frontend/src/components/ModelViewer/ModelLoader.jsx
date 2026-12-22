import { useState, useEffect, useRef } from 'react'
import * as THREE from 'three'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import {
  classifyModelUrl,
  classifyLoaderError,
  computeCreaseNormalsForGeometry,
  disposeThreeObject,
  inspectGlbCompatibility,
} from './viewerUtils.js'

const LARGE_MODEL_TRIANGLE_THRESHOLD = 150000

function createDefaultClayMaterial(wireframe = false) {
  return new THREE.MeshStandardMaterial({
    color: new THREE.Color(0xa78bfa),
    roughness: 0.35,
    metalness: 0.55,
    wireframe,
  })
}

function setMaterialWireframe(material, wireframe) {
  if (!material) return
  if (Array.isArray(material)) {
    material.forEach((mat) => {
      if (mat) mat.wireframe = wireframe
    })
  } else {
    material.wireframe = wireframe
  }
}

function ModelLoader({
  url,
  textureUrl = null,
  showTexture = true,
  wireframe = false,
  onLoaded,
  onError,
  onProgress,
  onTextureStatus,
}) {
  const [model, setModel] = useState(null)
  const groupRef = useRef(null)
  const wireframeRef = useRef(wireframe)
  const activeModelRef = useRef(null)
  const activeTextureRef = useRef(null)
  const loaderTypeRef = useRef('gltf')
  const fileSizeBytesRef = useRef(null)
  const compatibilityRef = useRef(null)

  useEffect(() => {
    wireframeRef.current = wireframe
  }, [wireframe])

  useEffect(() => {
    // Dispose previously mounted model before loading replacement
    if (activeModelRef.current) {
      disposeThreeObject(activeModelRef.current)
      activeModelRef.current = null
    }

    if (!url) {
      setModel(null)
      return
    }

    const classification = classifyModelUrl(url)
    if (!classification.supported) {
      setModel(null)
      if (onError) {
        onError({
          type: 'unsupported',
          message: classification.reason,
        })
      }
      return
    }

    let isMounted = true
    let loadedRaw = null
    fileSizeBytesRef.current = null
    compatibilityRef.current = null
    const isGLTF = classification.type === 'gltf'
    loaderTypeRef.current = classification.type

    if (onProgress) onProgress(10)

    const handleSuccess = (rawSceneOrObject) => {
      if (!isMounted) {
        disposeThreeObject(rawSceneOrObject)
        return
      }

      try {
        const obj = isGLTF ? rawSceneOrObject?.scene : rawSceneOrObject
        if (!obj || typeof obj.traverse !== 'function') {
          disposeThreeObject(rawSceneOrObject)
          if (onError) {
            onError({
              type: 'invalid',
              message: 'Invalid GLB file: Scene hierarchy is missing or empty.',
            })
          }
          return
        }

        loadedRaw = obj
        let totalVertices = 0
        let totalTriangles = 0
        let meshCount = 0
        let hasEmbeddedMaterials = false

        obj.traverse((child) => {
          if (child.isMesh) {
            meshCount++
            const geometry = child.geometry

            if (geometry) {
              if (!geometry.attributes.normal) {
                computeCreaseNormalsForGeometry(geometry, 45)
              }

              const posAttr = geometry.attributes.position
              if (posAttr) {
                totalVertices += posAttr.count
              }

              if (geometry.index) {
                totalTriangles += geometry.index.count / 3
              } else if (posAttr) {
                totalTriangles += posAttr.count / 3
              }
            }

            if (isGLTF && child.material) {
              hasEmbeddedMaterials = true
              const matList = Array.isArray(child.material) ? child.material : [child.material]
              for (const mat of matList) {
                if (mat && typeof mat.envMapIntensity === 'number') {
                  const isGlossyOrMetal = (mat.metalness ?? 0) >= 0.5 || (mat.roughness ?? 1) <= 0.25
                  mat.envMapIntensity = isGlossyOrMetal ? 1.15 : 0.9
                }
              }
              child.userData.__originalMaterial = child.material
              setMaterialWireframe(child.material, wireframeRef.current)
            } else {
              const clayMat = createDefaultClayMaterial(wireframeRef.current)
              child.material = clayMat
              child.userData.__originalMaterial = clayMat
            }
          }
        })

        // Validate non-empty geometry
        if (meshCount === 0 || totalVertices === 0) {
          disposeThreeObject(obj)
          if (onError) {
            onError({
              type: 'invalid',
              message: `Invalid ${isGLTF ? 'GLB' : 'OBJ'} model: No renderable mesh geometry found.`,
            })
          }
          return
        }

        const isLargeModel = totalTriangles > LARGE_MODEL_TRIANGLE_THRESHOLD
        obj.traverse((child) => {
          if (child.isMesh) {
            child.castShadow = !isLargeModel
            child.receiveShadow = !isLargeModel
          }
        })

        // Update world matrices before computing accurate bounding box
        obj.updateMatrixWorld(true)
        const box = new THREE.Box3().setFromObject(obj)
        const size = box.getSize(new THREE.Vector3())
        const center = box.getCenter(new THREE.Vector3())
        const maxDim = Math.max(size.x, size.y, size.z)

        if (!Number.isFinite(maxDim) || maxDim <= 0) {
          disposeThreeObject(obj)
          if (onError) {
            onError({
              type: 'invalid',
              message: `Invalid ${isGLTF ? 'GLB' : 'OBJ'} model: Mesh has zero or non-finite bounding dimensions.`,
            })
          }
          return
        }

        // Center model accurately at world origin [0, 0, 0]
        obj.position.set(
          obj.position.x - center.x,
          obj.position.y - center.y,
          obj.position.z - center.z
        )

        // Normalize scale across tiny or massive model dimensions
        const targetDim = 3.2
        const scaleFactor = targetDim / maxDim

        const wrapperGroup = new THREE.Group()
        wrapperGroup.add(obj)
        wrapperGroup.scale.setScalar(scaleFactor)
        wrapperGroup.updateMatrixWorld(true)

        const normalizedBox = new THREE.Box3().setFromObject(wrapperGroup)
        const normalizedSize = normalizedBox.getSize(new THREE.Vector3())
        const boundingSphere = normalizedBox.getBoundingSphere(new THREE.Sphere())
        const compatibility = inspectGlbCompatibility(wrapperGroup)
        compatibilityRef.current = compatibility

        activeModelRef.current = wrapperGroup
        setModel(wrapperGroup)

        if (onProgress) onProgress(100)

        if (onLoaded) {
          onLoaded({
            url,
            format: isGLTF ? 'GLB / GLTF' : 'Wavefront OBJ',
            fileSizeBytes: fileSizeBytesRef.current,
            vertices: totalVertices,
            triangles: Math.round(totalTriangles),
            meshCount,
            isLargeModel,
            hasEmbeddedMaterials,
            hasEmbeddedTexture: compatibility.hasEmbeddedTexture,
            hasUV: compatibility.hasUV,
            materialInfo: {
              names: compatibility.materialNames,
              metallicFactor: compatibility.metallicFactor,
              roughnessFactor: compatibility.roughnessFactor,
            },
            dimensions: {
              x: normalizedSize.x.toFixed(2),
              y: normalizedSize.y.toFixed(2),
              z: normalizedSize.z.toFixed(2),
            },
            rawDimensions: {
              x: size.x.toFixed(2),
              y: size.y.toFixed(2),
              z: size.z.toFixed(2),
            },
            boundingRadius: boundingSphere.radius || 2.0,
            groundY: normalizedBox.min.y - 0.02,
          })
        }
      } catch (err) {
        disposeThreeObject(rawSceneOrObject)
        if (onError && isMounted) {
          onError({
            type: 'invalid',
            message: err?.message || 'Error processing 3D mesh geometry.',
          })
        }
      }
    }

    const handleLoadError = (err) => {
      if (!isMounted) return
      const classified = classifyLoaderError(err, url, classification.type)
      if (onError) onError(classified)
    }

    const handleProgress = (xhr) => {
      if (!isMounted) return
      if (xhr?.total > 0) {
        fileSizeBytesRef.current = xhr.total
        if (onProgress) {
          const percent = Math.round((xhr.loaded / xhr.total) * 100)
          onProgress(percent)
        }
      } else if (xhr?.loaded > 0 && !fileSizeBytesRef.current) {
        fileSizeBytesRef.current = xhr.loaded
      }
    }

    try {
      if (isGLTF) {
        const gltfLoader = new GLTFLoader()
        gltfLoader.load(url, handleSuccess, handleProgress, handleLoadError)
      } else {
        const objLoader = new OBJLoader()
        objLoader.load(url, handleSuccess, handleProgress, handleLoadError)
      }
    } catch (err) {
      handleLoadError(err)
    }

    return () => {
      isMounted = false
      if (activeModelRef.current) {
        disposeThreeObject(activeModelRef.current)
        activeModelRef.current = null
      } else if (loadedRaw) {
        disposeThreeObject(loadedRaw)
      }
      if (activeTextureRef.current) {
        activeTextureRef.current.dispose()
        activeTextureRef.current = null
      }
    }
  }, [url, onError, onLoaded, onProgress])

  // Update wireframe mode without reloading geometry
  useEffect(() => {
    if (!model) return
    model.traverse((child) => {
      if (child.isMesh && child.material) {
        setMaterialWireframe(child.material, wireframe)
      }
    })
  }, [wireframe, model])

  // Handle Texture Toggle & External Texture Loading without destroying GLB embedded PBR materials
  useEffect(() => {
    if (!model) return

    const isGLTFModel = loaderTypeRef.current === 'gltf'

    if (!showTexture) {
      model.traverse((child) => {
        if (child.isMesh) {
          if (!child.userData.__clayMaterial) {
            child.userData.__clayMaterial = createDefaultClayMaterial(wireframeRef.current)
          }
          child.userData.__clayMaterial.wireframe = wireframeRef.current
          child.material = child.userData.__clayMaterial
        }
      })
      if (onTextureStatus) {
        onTextureStatus({
          status: 'untextured',
          message: 'Rendering in untextured clay mode.',
        })
      }
      return
    }

    // If GLB model has embedded PBR materials and no explicit external textureUrl is needed
    if (isGLTFModel && !textureUrl) {
      model.traverse((child) => {
        if (child.isMesh && child.userData.__originalMaterial) {
          child.material = child.userData.__originalMaterial
          setMaterialWireframe(child.material, wireframeRef.current)
        }
      })
      if (onTextureStatus) {
        const compat = compatibilityRef.current
        if (compat?.hasEmbeddedTexture) {
          onTextureStatus({
            status: 'loaded',
            source: 'embedded',
            message: 'GLB base-color PBR texture active.',
          })
        } else if (compat?.hasEmbeddedMaterials) {
          onTextureStatus({
            status: 'pbr-factor',
            source: 'embedded',
            message: 'GLB PBR material (base color factor) active.',
          })
        } else {
          onTextureStatus({
            status: 'untextured',
            message: 'Standard PolyGen material active.',
          })
        }
      }
      return
    }

    if (!textureUrl) {
      model.traverse((child) => {
        if (child.isMesh && child.userData.__originalMaterial) {
          child.material = child.userData.__originalMaterial
          setMaterialWireframe(child.material, wireframeRef.current)
        }
      })
      if (onTextureStatus) {
        onTextureStatus({
          status: 'untextured',
          message: 'Standard PolyGen material active.',
        })
      }
      return
    }

    if (onTextureStatus) {
      onTextureStatus({
        status: 'loading',
        url: textureUrl,
        message: 'Loading 2D texture map…',
      })
    }

    let cancelled = false
    const textureLoader = new THREE.TextureLoader()
    textureLoader.load(
      textureUrl,
      (loadedTexture) => {
        if (cancelled) {
          loadedTexture.dispose()
          return
        }
        if (activeTextureRef.current) {
          activeTextureRef.current.dispose()
        }
        activeTextureRef.current = loadedTexture
        loadedTexture.colorSpace = THREE.SRGBColorSpace
        loadedTexture.wrapS = THREE.RepeatWrapping
        loadedTexture.wrapT = THREE.RepeatWrapping

        model.traverse((child) => {
          if (child.isMesh) {
            if (!child.userData.__texturedMaterial) {
              child.userData.__texturedMaterial = new THREE.MeshStandardMaterial({
                color: new THREE.Color(0xffffff),
                roughness: 0.4,
                metalness: 0.15,
                wireframe: wireframeRef.current,
              })
            }
            child.userData.__texturedMaterial.map = loadedTexture
            child.userData.__texturedMaterial.wireframe = wireframeRef.current
            child.userData.__texturedMaterial.needsUpdate = true
            child.material = child.userData.__texturedMaterial
          }
        })

        if (onTextureStatus) {
          onTextureStatus({
            status: 'loaded',
            url: textureUrl,
            message: 'Texture successfully applied to 3D mesh.',
          })
        }
      },
      undefined,
      (err) => {
        if (cancelled) return
        model.traverse((child) => {
          if (child.isMesh) {
            if (!child.userData.__fallbackMaterial) {
              child.userData.__fallbackMaterial = new THREE.MeshStandardMaterial({
                color: new THREE.Color(0x94a3b8),
                roughness: 0.5,
                metalness: 0.1,
                wireframe: wireframeRef.current,
              })
            }
            child.userData.__fallbackMaterial.wireframe = wireframeRef.current
            child.material = child.userData.__fallbackMaterial
          }
        })

        if (onTextureStatus) {
          onTextureStatus({
            status: 'error',
            url: textureUrl,
            error: err?.message || 'Texture file could not be loaded.',
            message: 'Missing or corrupt texture file. Fallback clay material applied.',
          })
        }
      }
    )

    return () => {
      cancelled = true
    }
  }, [model, textureUrl, showTexture, onTextureStatus])

  if (!model) return null

  return (
    <group ref={groupRef}>
      <primitive object={model} />
    </group>
  )
}

export default ModelLoader
