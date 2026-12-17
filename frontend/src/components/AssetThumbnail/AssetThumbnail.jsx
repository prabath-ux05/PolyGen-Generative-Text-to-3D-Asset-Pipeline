import { useState, useEffect, useMemo } from 'react'
import { resolveAssetThumbnailInfo } from '../../utils/assetThumbnails.js'
import {
  getCachedGlbThumbnail,
  isLiveGlbPreviewEligible,
  renderGlbThumbnail,
} from '../../utils/glbThumbnailRenderer.js'

/**
 * Renders a 3D asset preview thumbnail for My Assets cards, table rows, and modals.
 * - Attempts an offscreen WebGL snapshot when a completed GLB/GLTF model is available.
 * - Uses prompt-matched 3D studio render thumbnails otherwise or while capturing.
 * - Falls back to a category-specific inline SVG data URI on any image load error.
 */
function AssetThumbnail({
  asset,
  variant = 'card',
  onClick,
  className = '',
  children,
}) {
  const thumbInfo = useMemo(() => resolveAssetThumbnailInfo(asset), [asset])
  const liveGlbEligible = useMemo(() => isLiveGlbPreviewEligible(asset), [asset])

  const [glbPreviewUrl, setGlbPreviewUrl] = useState(() =>
    liveGlbEligible ? getCachedGlbThumbnail(asset?.modelUrl) : null
  )
  const [imgFailed, setImgFailed] = useState(false)

  // Reset image error flag when asset or resolved URL changes
  useEffect(() => {
    setImgFailed(false)
  }, [asset?.id, thumbInfo.imageUrl])

  // Synchronize with cache and lazily capture offscreen GLB preview when eligible
  useEffect(() => {
    if (!liveGlbEligible || !asset?.modelUrl) {
      setGlbPreviewUrl(null)
      return undefined
    }

    const cached = getCachedGlbThumbnail(asset.modelUrl)
    if (cached) {
      setGlbPreviewUrl(cached)
      return undefined
    }

    let cancelled = false
    setGlbPreviewUrl(null)

    renderGlbThumbnail(asset.modelUrl).then((capturedDataUrl) => {
      if (!cancelled && capturedDataUrl) {
        setGlbPreviewUrl(capturedDataUrl)
      }
    })

    return () => {
      cancelled = true
    }
  }, [liveGlbEligible, asset?.modelUrl])

  const usingLiveGlb = Boolean(glbPreviewUrl)
  const activeSrc = usingLiveGlb
    ? glbPreviewUrl
    : imgFailed
    ? thumbInfo.fallbackDataUri
    : thumbInfo.imageUrl

  const thumbnailSource = usingLiveGlb
    ? 'glb-live'
    : !imgFailed && thumbInfo.hasStaticImage
    ? 'prompt-image'
    : 'svg-fallback'

  function handleImageError() {
    if (usingLiveGlb) {
      setGlbPreviewUrl(null)
      return
    }
    if (!imgFailed) {
      setImgFailed(true)
    }
  }

  const altText = `${asset?.name || '3D Asset'} — ${thumbInfo.label} preview`

  if (variant === 'compact') {
    return (
      <div
        className={`table-asset-thumb ${className}`.trim()}
        style={{ '--card-thumb-color': thumbInfo.accentColor }}
        data-thumbnail-category={thumbInfo.category}
        data-thumbnail-source={thumbnailSource}
      >
        <img
          src={activeSrc}
          alt={altText}
          className="table-asset-thumb-img"
          loading="lazy"
          onError={handleImageError}
        />
      </div>
    )
  }

  return (
    <div
      className={`asset-grid-thumb ${
        asset?.status === 'failed' ? 'asset-grid-thumb-failed' : ''
      } ${className}`.trim()}
      style={{ '--card-thumb-color': thumbInfo.accentColor }}
      onClick={onClick}
      data-thumbnail-category={thumbInfo.category}
      data-thumbnail-source={thumbnailSource}
    >
      <div className="asset-grid-thumb-bg" aria-hidden="true" />
      <img
        src={activeSrc}
        alt={altText}
        className="asset-grid-thumb-img"
        loading="lazy"
        onError={handleImageError}
      />
      <div className="asset-grid-thumb-scrim" aria-hidden="true" />
      {children}
    </div>
  )
}

export default AssetThumbnail
