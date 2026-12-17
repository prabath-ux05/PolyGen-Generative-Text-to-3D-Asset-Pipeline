import { useNavigate } from 'react-router-dom'
import { LayoutTemplate, Users, ArrowRight } from 'lucide-react'
import { mockTemplates } from '../../data/mockData.js'
import { buildFallbackSvgDataUri, resolveAssetThumbnailInfo } from '../../utils/assetThumbnails.js'
import './Templates.css'

function Templates() {
  const navigate = useNavigate()

  return (
    <div className="templates-page">
      <div className="templates-header">
        <div>
          <h1 className="page-title">Templates</h1>
          <p className="page-subtitle">Start from a pre-configured template to accelerate your generation.</p>
        </div>
      </div>

      <div className="templates-grid">
        {mockTemplates.map((tpl) => {
          const thumbInfo = resolveAssetThumbnailInfo({
            name: tpl.name,
            prompt: tpl.description,
            thumbnailUrl: tpl.thumbnailUrl,
          })
          return (
            <div key={tpl.id} className="template-card card card-hover">
              <div className="template-thumb-wrap">
                <img
                  src={tpl.thumbnailUrl || thumbInfo.imageUrl}
                  alt={`${tpl.name} 3D template preview`}
                  className="template-thumb-img"
                  loading="lazy"
                  onError={(e) => {
                    if (e.currentTarget.dataset.fallbackApplied === 'true') return
                    e.currentTarget.dataset.fallbackApplied = 'true'
                    e.currentTarget.src = buildFallbackSvgDataUri(
                      tpl.fallbackCategory || thumbInfo.category,
                      thumbInfo.accentColor
                    )
                  }}
                />
                <div className="template-thumb-scrim" aria-hidden="true" />
                <div className="template-card-top">
                  <div className="template-icon-wrap">
                    <LayoutTemplate size={16} color="var(--accent-primary)" strokeWidth={1.7} />
                  </div>
                  <span className="badge badge-purple">{tpl.category}</span>
                </div>
              </div>

              <div className="template-card-body">
                <h3 className="template-name">{tpl.name}</h3>
                <p className="template-desc">{tpl.description}</p>
                <div className="template-footer">
                  <span className="template-uses">
                    <Users size={12} />
                    {tpl.uses.toLocaleString()} uses
                  </span>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate('/create', { state: { template: tpl } })}
                  >
                    Use Template
                    <ArrowRight size={12} />
                  </button>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default Templates
