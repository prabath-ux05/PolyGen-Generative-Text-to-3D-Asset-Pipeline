import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import MyAssets from '../pages/MyAssets/MyAssets.jsx'
import { AssetProvider } from '../context/AssetContext.jsx'
import { ToastProvider } from '../context/ToastContext.jsx'
import { resolveAssetThumbnailInfo } from '../utils/assetThumbnails.js'
import { isLiveGlbPreviewEligible } from '../utils/glbThumbnailRenderer.js'

// Mock ModelViewer
vi.mock('../components/ModelViewer/ModelViewer.jsx', () => ({
  default: () => <div data-testid="mock-modal-viewer">Model Viewer Mock</div>,
}))

function renderMyAssets() {
  return render(
    <MemoryRouter>
      <AssetProvider>
        <ToastProvider>
          <MyAssets />
        </ToastProvider>
      </AssetProvider>
    </MemoryRouter>
  )
}

describe('MyAssets Management Page', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('renders page header and initial asset cards', () => {
    renderMyAssets()

    expect(screen.getByRole('heading', { level: 1, name: /My Assets/i })).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/Search by asset name or prompt…/i)).toBeInTheDocument()

    expect(screen.getByText('Medieval Castle')).toBeInTheDocument()
    expect(screen.getByText('Futuristic Spaceship')).toBeInTheDocument()
  })

  it('filters assets by search query (by name and prompt)', () => {
    renderMyAssets()

    const searchInput = screen.getByPlaceholderText(/Search by asset name or prompt…/i)
    fireEvent.change(searchInput, { target: { value: 'Spaceship' } })

    expect(screen.getByText('Futuristic Spaceship')).toBeInTheDocument()
    expect(screen.queryByText('Medieval Castle')).not.toBeInTheDocument()
  })

  it('shows empty state when search matches no assets', () => {
    renderMyAssets()

    const searchInput = screen.getByPlaceholderText(/Search by asset name or prompt…/i)
    fireEvent.change(searchInput, { target: { value: 'nonexistent-query-xyz' } })

    expect(screen.getByText(/No matching assets found/i)).toBeInTheDocument()
  })

  it('toggles between grid and list views', () => {
    const { container } = renderMyAssets()

    expect(container.querySelector('.assets-grid-layout')).toBeInTheDocument()

    const listViewBtn = screen.getByRole('button', { name: /List view/i })
    fireEvent.click(listViewBtn)

    expect(container.querySelector('.assets-list-container')).toBeInTheDocument()
  })

  it('filters assets by format filter pill (OBJ vs GLB)', () => {
    renderMyAssets()

    const objFilterBtn = screen.getByRole('button', { name: /^OBJ$/i })
    fireEvent.click(objFilterBtn)

    expect(screen.getByText('Futuristic Spaceship')).toBeInTheDocument()
    expect(screen.queryByText('Medieval Castle')).not.toBeInTheDocument()
  })

  it('opens Asset Details modal when clicking an asset card', () => {
    renderMyAssets()

    const castleCard = screen.getByTitle('Medieval Castle')
    fireEvent.click(castleCard)

    expect(screen.getByRole('button', { name: /Close modal/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: 'Medieval Castle' })).toBeInTheDocument()
  })

  it('renders distinct prompt-relevant visual thumbnails on each asset card and list row', () => {
    const { container } = renderMyAssets()

    const castleImg = screen.getByAltText(/Medieval Castle — Medieval Architecture preview/i)
    const spaceshipImg = screen.getByAltText(/Futuristic Spaceship — Sci-Fi Spacecraft preview/i)
    const dragonImg = screen.getByAltText(/Ancient Dragon — Fantasy Creature preview/i)
    const chairImg = screen.getByAltText(/Ergonomic Office Chair — Modern Furniture preview/i)

    expect(castleImg.getAttribute('src')).toBe('/thumbnails/castle.jpg')
    expect(spaceshipImg.getAttribute('src')).toBe('/thumbnails/spaceship.jpg')
    expect(dragonImg.getAttribute('src')).toBe('/thumbnails/dragon.jpg')
    expect(chairImg.getAttribute('src')).toBe('/thumbnails/chair.jpg')

    // Verify cards use distinct thumbnails rather than one identical asset
    const cardImages = Array.from(container.querySelectorAll('.asset-grid-thumb-img')).map((el) =>
      el.getAttribute('src')
    )
    expect(new Set(cardImages).size).toBe(cardImages.length)

    // Verify List View also shows compact thumbnails
    fireEvent.click(screen.getByRole('button', { name: /List view/i }))
    const listImages = container.querySelectorAll('.table-asset-thumb-img')
    expect(listImages.length).toBeGreaterThanOrEqual(8)
  })

  it('falls back to an inline category SVG when a thumbnail image fails to load', () => {
    renderMyAssets()

    const spaceshipImg = screen.getByAltText(/Futuristic Spaceship — Sci-Fi Spacecraft preview/i)
    expect(spaceshipImg.getAttribute('src')).toBe('/thumbnails/spaceship.jpg')

    fireEvent.error(spaceshipImg)

    expect(spaceshipImg.getAttribute('src')).toMatch(/^data:image\/svg\+xml;charset=UTF-8,/)
  })

  it('matches robot, car, and fallback prompts and restricts live GLB snapshots to completed GLB URLs', () => {
    const robotInfo = resolveAssetThumbnailInfo({ prompt: 'A realistic sci-fi robot with visor' })
    const carInfo = resolveAssetThumbnailInfo({ prompt: 'A futuristic electric sports car' })
    const customInfo = resolveAssetThumbnailInfo({ name: 'Abstract Artifact', prompt: 'An abstract obsidian sculpture' })

    expect(robotInfo.imageUrl).toBe('/thumbnails/robot.jpg')
    expect(carInfo.imageUrl).toBe('/thumbnails/car.jpg')
    expect(customInfo.imageUrl).toMatch(/^data:image\/svg\+xml;charset=UTF-8,/)

    expect(
      isLiveGlbPreviewEligible({
        status: 'completed',
        modelUrl: 'http://localhost:8000/api/v1/generations/job-1/asset',
      })
    ).toBe(true)
    expect(
      isLiveGlbPreviewEligible({
        status: 'completed',
        modelUrl: '/models/sample-polygen.glb',
      })
    ).toBe(true)
    expect(
      isLiveGlbPreviewEligible({
        status: 'completed',
        modelUrl: '/models/sample-chair.obj',
      })
    ).toBe(false)
    expect(
      isLiveGlbPreviewEligible({
        status: 'processing',
        modelUrl: 'http://localhost:8000/api/v1/generations/job-2/asset',
      })
    ).toBe(false)
  })
})
