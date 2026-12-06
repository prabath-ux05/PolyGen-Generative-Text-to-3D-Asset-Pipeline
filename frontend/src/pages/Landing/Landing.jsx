import { Link } from 'react-router-dom'
import {
  Box,
  Sparkles,
  LogIn,
  UserPlus,
  Wand2,
  Eye,
  Layers,
  Activity,
  ShieldCheck,
} from 'lucide-react'
import {
  heroStudioShowcase,
  pipelineStepsSvg,
  viewerWireframePreview,
  generationTrackingPreview,
} from '../../assets/visualAssets.js'
import { buildFallbackSvgDataUri } from '../../utils/assetThumbnails.js'
import './Landing.css'

const features = [
  {
    icon: Wand2,
    title: 'Natural-Language Prompting',
    desc: 'Describe characters, props, vehicles, or architecture in plain text and submit jobs directly to the PolyGen pipeline.',
    previewSrc: '/thumbnails/robot.jpg',
    fallbackCategory: 'robot',
    accent: '#6366f1',
  },
  {
    icon: Activity,
    title: 'Live Generation Tracking',
    desc: 'Track pending, processing, completed, and failed jobs in real time with automatic status polling and session history.',
    previewSrc: generationTrackingPreview,
    fallbackCategory: 'default',
    accent: '#7c5cfc',
  },
  {
    icon: Eye,
    title: 'Interactive 3D GLB Viewer',
    desc: 'Inspect meshes with orbit controls, wireframe mode, camera presets, studio lighting presets, and PBR material checks.',
    previewSrc: viewerWireframePreview,
    fallbackCategory: 'default',
    accent: '#38bdf8',
  },
  {
    icon: Layers,
    title: 'Asset Library & Export',
    desc: 'Search, preview, manage, and download completed GLB models with mesh metrics and prompt-matched thumbnails.',
    previewSrc: '/thumbnails/castle.jpg',
    fallbackCategory: 'castle',
    accent: '#7c5cfc',
  },
]

const showcaseGallery = [
  { name: 'Futuristic Spaceship', category: 'spaceship', tag: 'Sci-Fi · GLB', src: '/thumbnails/spaceship.jpg', color: '#38bdf8' },
  { name: 'Medieval Castle', category: 'castle', tag: 'Architecture · PBR', src: '/thumbnails/castle.jpg', color: '#7c5cfc' },
  { name: 'Ancient Dragon', category: 'dragon', tag: 'Creature · 3D Mesh', src: '/thumbnails/dragon.jpg', color: '#f59e0b' },
  { name: 'Electric Sports Car', category: 'car', tag: 'Vehicle · GLB', src: '/thumbnails/car.jpg', color: '#818cf8' },
  { name: 'Cybernetic Robot', category: 'robot', tag: 'Character · PBR', src: '/thumbnails/robot.jpg', color: '#6366f1' },
  { name: 'Forest Cottage', category: 'cottage', tag: 'Environment · OBJ', src: '/thumbnails/cottage.jpg', color: '#22c55e' },
]

function applyFallback(e, category, accent) {
  if (e.currentTarget.dataset.fallbackApplied === 'true') return
  e.currentTarget.dataset.fallbackApplied = 'true'
  e.currentTarget.src = buildFallbackSvgDataUri(category, accent)
}

function Landing() {
  return (
    <div className="landing-page">
      <div className="landing-glow landing-glow-1" aria-hidden="true" />
      <div className="landing-glow landing-glow-2" aria-hidden="true" />

      {/* ── Public Top Bar ── */}
      <header className="landing-header">
        <Link to="/" className="landing-brand">
          <div className="landing-brand-icon">
            <Box size={22} strokeWidth={2} />
          </div>
          <div>
            <span className="landing-brand-name">PolyGen</span>
            <span className="landing-brand-tag">Text-to-3D Pipeline</span>
          </div>
        </Link>

        <nav className="landing-nav-actions" aria-label="Account actions">
          <Link to="/login" className="btn btn-ghost btn-sm landing-nav-login">
            <LogIn size={15} />
            Log In
          </Link>
          <Link to="/signup" className="btn btn-primary btn-sm landing-nav-signup">
            <UserPlus size={15} />
            Sign Up
          </Link>
        </nav>
      </header>

      {/* ── Main Content ── */}
      <main className="landing-main">
        {/* ── Hero Showcase Grid ── */}
        <section className="landing-hero-grid">
          <div className="landing-hero-copy">
            <div className="landing-pill">
              <Sparkles size={13} />
              <span>Generative Text-to-3D Asset Studio</span>
            </div>

            <h1 className="landing-title">
              Transform Text Prompts into{' '}
              <span className="landing-title-gradient">Interactive 3D Assets</span>
            </h1>

            <p className="landing-subtitle">
              Create an account or sign in to access your private PolyGen workspace,
              generate 3D GLB models from natural language, inspect UV &amp; PBR materials,
              and download production-ready assets.
            </p>

            <div className="landing-cta-row">
              <Link to="/signup" className="btn btn-primary landing-cta-primary">
                <UserPlus size={17} />
                Create Your Account
              </Link>
              <Link to="/login" className="btn btn-secondary landing-cta-secondary">
                <LogIn size={17} />
                Log In to Workspace
              </Link>
            </div>

            <div className="landing-auth-note">
              <ShieldCheck size={14} />
              <span>
                Protected workspace: private dashboard routes require authentication before access.
              </span>
            </div>
          </div>

          {/* Right: 3D Hero Render Frame */}
          <div className="landing-hero-visual">
            <div className="landing-showcase-frame">
              <img
                src={heroStudioShowcase}
                alt="PolyGen 3D Studio wireframe to PBR spacecraft render showcase"
                className="landing-showcase-img"
                onError={(e) => applyFallback(e, 'spaceship', '#7c5cfc')}
              />
              <div className="landing-showcase-scrim" aria-hidden="true" />
              <div className="landing-showcase-badges">
                <span className="landing-showcase-badge">Wireframe → PBR GLB</span>
                <span className="landing-showcase-badge landing-badge-live">Three.js WebGL</span>
              </div>
            </div>

            <div className="landing-mini-strip" aria-hidden="true">
              {showcaseGallery.slice(0, 4).map((item) => (
                <div key={item.name} className="landing-mini-thumb">
                  <img
                    src={item.src}
                    alt=""
                    loading="lazy"
                    onError={(e) => applyFallback(e, item.category, item.color)}
                  />
                  <span>{item.name.split(' ').pop()}</span>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ── AI Workflow Visual Strip ── */}
        <section className="landing-workflow-card" aria-label="Text-to-3D workflow">
          <div className="landing-workflow-copy">
            <span className="landing-section-eyebrow">End-to-End Pipeline</span>
            <h2 className="landing-section-heading">From natural language to textured GLB</h2>
            <p className="landing-workflow-desc">
              Submit a prompt, monitor geometry synthesis &amp; UV mapping in real time, then inspect wireframe topology and export GLB assets.
            </p>
          </div>
          <div className="landing-workflow-diagram">
            <img
              src={pipelineStepsSvg}
              alt="Three-step AI pipeline: Prompt, Mesh and UV Unwrap, Interactive GLB Render"
              loading="lazy"
            />
          </div>
        </section>

        {/* ── Feature Cards with Previews ── */}
        <section className="landing-features" aria-label="Platform capabilities">
          {features.map(({ icon: Icon, title, desc, previewSrc, fallbackCategory, accent }) => (
            <div key={title} className="landing-feature-card">
              <div className="landing-feature-thumb">
                <img
                  src={previewSrc}
                  alt={`${title} visual preview`}
                  loading="lazy"
                  onError={(e) => applyFallback(e, fallbackCategory, accent)}
                />
                <div className="landing-feature-thumb-scrim" aria-hidden="true" />
                <div className="landing-feature-icon">
                  <Icon size={18} />
                </div>
              </div>
              <div className="landing-feature-body">
                <h2 className="landing-feature-title">{title}</h2>
                <p className="landing-feature-desc">{desc}</p>
              </div>
            </div>
          ))}
        </section>

        {/* ── Sample 3D Asset Showcase ── */}
        <section className="landing-gallery-section" aria-label="Example 3D assets">
          <div className="landing-gallery-header">
            <span className="landing-section-eyebrow">3D Asset Showcase</span>
            <h2 className="landing-section-heading">Explore example asset categories</h2>
          </div>
          <div className="landing-gallery-grid">
            {showcaseGallery.map((item) => (
              <div key={item.name} className="landing-gallery-card">
                <div className="landing-gallery-thumb">
                  <img
                    src={item.src}
                    alt={`${item.name} 3D render preview`}
                    loading="lazy"
                    onError={(e) => applyFallback(e, item.category, item.color)}
                  />
                  <span className="landing-gallery-tag">{item.tag}</span>
                </div>
                <div className="landing-gallery-meta">
                  <span>{item.name}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  )
}

export default Landing
