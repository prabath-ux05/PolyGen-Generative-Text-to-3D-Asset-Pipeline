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
import './Landing.css'

const features = [
  {
    icon: Wand2,
    title: 'Natural-Language Prompting',
    desc: 'Describe characters, props, vehicles, or architecture in plain text and submit jobs directly to the PolyGen pipeline.',
  },
  {
    icon: Activity,
    title: 'Live Generation Tracking',
    desc: 'Track pending, processing, completed, and failed jobs in real time with automatic status polling and session history.',
  },
  {
    icon: Eye,
    title: 'Interactive 3D GLB Viewer',
    desc: 'Inspect meshes with orbit controls, wireframe mode, camera presets, studio lighting presets, and PBR material checks.',
  },
  {
    icon: Layers,
    title: 'Asset Library & Export',
    desc: 'Search, preview, manage, and download completed GLB models with mesh metrics and prompt-matched thumbnails.',
  },
]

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

      {/* ── Hero Section ── */}
      <main className="landing-main">
        <section className="landing-hero">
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
        </section>

        {/* ── Feature Grid ── */}
        <section className="landing-features" aria-label="Platform capabilities">
          {features.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="landing-feature-card">
              <div className="landing-feature-icon">
                <Icon size={20} />
              </div>
              <h2 className="landing-feature-title">{title}</h2>
              <p className="landing-feature-desc">{desc}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  )
}

export default Landing
