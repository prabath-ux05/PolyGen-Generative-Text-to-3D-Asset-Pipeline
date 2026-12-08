/**
 * Prompt-aware 3D asset thumbnail resolver & fallback SVG generator.
 * Matches asset prompt/name keywords to curated 3D studio renders under
 * `/thumbnails/<category>.png` and provides category-specific inline SVG
 * data-URI fallbacks so cards never render broken images or identical icons.
 */

const THUMBNAIL_CATEGORIES = [
  {
    category: 'castle',
    label: 'Medieval Architecture',
    imageUrl: '/thumbnails/castle.jpg',
    accentColor: '#7c5cfc',
    keywords: ['castle', 'fortress', 'citadel', 'medieval', 'drawbridge', 'keep', 'turret', 'architectural', 'building'],
  },
  {
    category: 'spaceship',
    label: 'Sci-Fi Spacecraft',
    imageUrl: '/thumbnails/spaceship.jpg',
    accentColor: '#38bdf8',
    keywords: ['spaceship', 'starship', 'spacecraft', 'shuttle', 'fighter', 'thruster', 'aerodynamic hull', 'cockpit'],
  },
  {
    category: 'dragon',
    label: 'Fantasy Creature',
    imageUrl: '/thumbnails/dragon.jpg',
    accentColor: '#f59e0b',
    keywords: ['dragon', 'wyvern', 'drake', 'scales', 'horns', 'wings', 'beast'],
  },
  {
    category: 'cottage',
    label: 'Stylized Cottage',
    imageUrl: '/thumbnails/cottage.jpg',
    accentColor: '#22c55e',
    keywords: ['cottage', 'cabin', 'house', 'hut', 'chalet', 'chimney', 'porch'],
  },
  {
    category: 'sword',
    label: 'Crystal Weaponry',
    imageUrl: '/thumbnails/sword.jpg',
    accentColor: '#60a5fa',
    keywords: ['sword', 'blade', 'katana', 'dagger', 'axe', 'weapon', 'hilt', 'runes'],
  },
  {
    category: 'monolith',
    label: 'Alien Environment',
    imageUrl: '/thumbnails/monolith.jpg',
    accentColor: '#06b6d4',
    keywords: ['monolith', 'alien planet', 'planet', 'crystal', 'crystalline', 'rock formation', 'island', 'terrain'],
  },
  {
    category: 'chair',
    label: 'Modern Furniture',
    imageUrl: '/thumbnails/chair.jpg',
    accentColor: '#a855f7',
    keywords: ['chair', 'armchair', 'stool', 'sofa', 'couch', 'desk', 'furniture', 'caster'],
  },
  {
    category: 'tree',
    label: 'Nature & Foliage',
    imageUrl: '/thumbnails/tree.jpg',
    accentColor: '#10b981',
    keywords: ['tree', 'pine', 'oak', 'foliage', 'forest', 'bonsai', 'trunk', 'plant'],
  },
  {
    category: 'robot',
    label: 'Cybernetic Robot',
    imageUrl: '/thumbnails/robot.jpg',
    accentColor: '#6366f1',
    keywords: ['robot', 'mech', 'android', 'cyborg', 'bot', 'drone', 'automaton', 'armor'],
  },
  {
    category: 'car',
    label: 'Concept Vehicle',
    imageUrl: '/thumbnails/car.jpg',
    accentColor: '#818cf8',
    keywords: ['car', 'sports car', 'vehicle', 'sedan', 'truck', 'rover', 'motorcycle', 'bike'],
  },
]

const CATEGORY_SILHOUETTES = {
  castle: `
    <path d="M98 168V92h18v14h16V76h20v14h18V76h20v14h18V76h20v30h16V92h18v76H98Z" fill="currentColor" fill-opacity="0.22" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <path d="M164 168v-32c0-10 8-18 16-18s16 8 16 18v32" fill="#0b0f19" stroke="currentColor" stroke-width="2.5"/>
    <path d="M116 92l9-18 9 18M226 92l9-18 9 18M171 76l9-18 9 18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linejoin="round"/>
  `,
  spaceship: `
    <path d="M180 56l26 54 44 26-14 14-30-10-12 22h-28l-12-22-30 10-14-14 44-26 26-54Z" fill="currentColor" fill-opacity="0.22" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <ellipse cx="180" cy="108" rx="9" ry="18" fill="#0b0f19" stroke="currentColor" stroke-width="2.5"/>
    <path d="M168 168l4 14M180 168v18M192 168l-4 14" stroke="#38bdf8" stroke-width="3" stroke-linecap="round"/>
  `,
  dragon: `
    <path d="M118 148c-14-26 2-56 30-66l-16-18 28 8c16-14 38-12 46 6 24-6 46 12 44 38-14-6-26-4-34 6 8 14 2 32-16 40-14 6-22 14-22 24h-26c0-16 10-28 24-34-16 4-38 2-58-4Z" fill="currentColor" fill-opacity="0.22" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <circle cx="192" cy="94" r="3.5" fill="currentColor"/>
  `,
  cottage: `
    <path d="M116 112l64-48 64 48v58H116v-58Z" fill="currentColor" fill-opacity="0.2" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <path d="M104 116l76-56 76 56" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
    <rect x="210" y="64" width="16" height="26" fill="currentColor" fill-opacity="0.35" stroke="currentColor" stroke-width="2.5"/>
    <rect x="166" y="130" width="28" height="40" rx="4" fill="#0b0f19" stroke="currentColor" stroke-width="2.5"/>
    <rect x="132" y="124" width="22" height="22" rx="3" fill="currentColor" fill-opacity="0.45" stroke="currentColor" stroke-width="2"/>
  `,
  sword: `
    <path d="M226 62l-10 30-58 58-16-16 58-58 26-14Z" fill="currentColor" fill-opacity="0.25" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <path d="M134 128l30 30M138 156l-20 20" stroke="#fbbf24" stroke-width="4.5" stroke-linecap="round"/>
    <circle cx="114" cy="180" r="5" fill="#fbbf24"/>
  `,
  monolith: `
    <path d="M180 54l30 36-8 82h-44l-8-82 30-36Z" fill="currentColor" fill-opacity="0.24" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <path d="M130 106l18 16-4 50h-22l8-66ZM230 98l-18 18 4 56h22l-8-74Z" fill="currentColor" fill-opacity="0.14" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M180 72v82" stroke="currentColor" stroke-width="2" stroke-dasharray="6 5"/>
  `,
  chair: `
    <path d="M150 66c0-6 5-10 11-10h38c6 0 11 4 11 10v52c0 5-4 10-10 10h-40c-6 0-10-5-10-10V66Z" fill="currentColor" fill-opacity="0.22" stroke="currentColor" stroke-width="3"/>
    <path d="M138 134h84l-6 12h-72l-6-12Z" fill="currentColor" fill-opacity="0.32" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M180 146v24M148 176l32-8 32 8" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  `,
  tree: `
    <path d="M180 54l34 42h-16l26 34h-20l26 32h-100l26-32h-20l26-34h-16l34-42Z" fill="currentColor" fill-opacity="0.25" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <rect x="172" y="162" width="16" height="22" rx="2" fill="#92400e" stroke="currentColor" stroke-width="2"/>
  `,
  robot: `
    <rect x="152" y="64" width="56" height="42" rx="10" fill="currentColor" fill-opacity="0.24" stroke="currentColor" stroke-width="3"/>
    <rect x="162" y="78" width="36" height="12" rx="6" fill="#0b0f19" stroke="#38bdf8" stroke-width="2.5"/>
    <rect x="142" y="114" width="76" height="54" rx="10" fill="currentColor" fill-opacity="0.18" stroke="currentColor" stroke-width="3"/>
    <path d="M180 54v10M126 120v34M234 120v34" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
  `,
  car: `
    <path d="M104 142l14-24 34-24h58l32 24 14 10v24h-22a14 14 0 0 1-28 0h-52a14 14 0 0 1-28 0h-22v-10Z" fill="currentColor" fill-opacity="0.24" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <circle cx="140" cy="152" r="11" fill="#0b0f19" stroke="currentColor" stroke-width="3"/>
    <circle cx="220" cy="152" r="11" fill="#0b0f19" stroke="currentColor" stroke-width="3"/>
  `,
  default: `
    <polygon points="180,58 232,88 232,148 180,178 128,148 128,88" fill="currentColor" fill-opacity="0.2" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/>
    <path d="M180 58v60m0 0l52-30m-52 30l-52-30m52 30v60" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>
  `,
}

/**
 * Generates an inline SVG data URI tuned to the matched category & accent color.
 * Used as a guaranteed zero-broken-image fallback when static assets or WebGL fail.
 */
export function buildFallbackSvgDataUri(category = 'default', accentColor = '#6366f1') {
  const safeColor = /^#[0-9a-fA-F]{3,8}$/.test(accentColor || '') ? accentColor : '#6366f1'
  const silhouette = CATEGORY_SILHOUETTES[category] || CATEGORY_SILHOUETTES.default

  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 225" width="360" height="225">
      <defs>
        <radialGradient id="glow" cx="50%" cy="48%" r="55%">
          <stop offset="0%" stop-color="${safeColor}" stop-opacity="0.34"/>
          <stop offset="100%" stop-color="#0b0f19" stop-opacity="1"/>
        </radialGradient>
        <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#ffffff" stroke-opacity="0.06" stroke-width="1"/>
        </pattern>
      </defs>
      <rect width="360" height="225" fill="#0b0f19"/>
      <rect width="360" height="225" fill="url(#glow)"/>
      <rect width="360" height="225" fill="url(#grid)"/>
      <ellipse cx="180" cy="184" rx="82" ry="14" fill="${safeColor}" fill-opacity="0.16"/>
      <g color="${safeColor}">
        ${silhouette}
      </g>
    </svg>
  `.trim()

  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`
}

/**
 * Resolves the best prompt-matched visual metadata for a PolyGen 3D asset.
 */
export function resolveAssetThumbnailInfo(asset) {
  const explicitUrl = typeof asset?.thumbnailUrl === 'string' && asset.thumbnailUrl.trim()
    ? asset.thumbnailUrl.trim()
    : null

  const searchText = `${asset?.name || ''} ${asset?.prompt || ''}`.toLowerCase()

  let bestMatch = null
  let bestScore = 0

  for (const entry of THUMBNAIL_CATEGORIES) {
    let score = 0
    for (const keyword of entry.keywords) {
      if (searchText.includes(keyword)) {
        // Prefer longer / exact noun phrase matches
        score += keyword.length
      }
    }
    if (score > bestScore) {
      bestScore = score
      bestMatch = entry
    }
  }

  const category = bestMatch?.category || 'default'
  const accentColor = asset?.thumbnailColor || bestMatch?.accentColor || '#6366f1'
  const label = bestMatch?.label || 'Synthesized 3D Mesh'
  const fallbackDataUri = buildFallbackSvgDataUri(category, accentColor)
  const imageUrl = explicitUrl || bestMatch?.imageUrl || fallbackDataUri

  return {
    category,
    label,
    accentColor,
    imageUrl,
    fallbackDataUri,
    hasStaticImage: Boolean(explicitUrl || bestMatch?.imageUrl),
  }
}
