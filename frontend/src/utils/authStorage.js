/**
 * Client-side account and session storage utilities.
 *
 * Security notes:
 * - FastAPI backend currently exposes only generation/system endpoints (no auth routes).
 * - Accounts registered here are stored in browser localStorage with a per-user random
 *   salt and PBKDF2-SHA256 hash via Web Crypto API (never plain-text passwords).
 * - Active session state stores profile metadata only (never passwords or password hashes).
 */

const ACCOUNTS_KEY = 'polygen_registered_accounts'
const SESSION_KEY = 'polygen_active_session'
const LEGACY_DEMO_KEY = 'polygen_demo_session'

function getSafeStorage(kind) {
  try {
    if (typeof window === 'undefined') return null
    return kind === 'local' ? window.localStorage : window.sessionStorage
  } catch {
    return null
  }
}

function bytesToHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

function hexToBytes(hex) {
  const clean = String(hex || '')
  const out = new Uint8Array(clean.length / 2)
  for (let i = 0; i < out.length; i += 1) {
    out[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16)
  }
  return out
}

function generateRandomSaltHex(length = 16) {
  const bytes = new Uint8Array(length)
  if (typeof globalThis !== 'undefined' && globalThis.crypto?.getRandomValues) {
    globalThis.crypto.getRandomValues(bytes)
  } else {
    for (let i = 0; i < length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256)
    }
  }
  return bytesToHex(bytes)
}

/**
 * Fallback non-plain-text keyed mixing when Web Crypto SubtleCrypto is unavailable
 * (e.g., insecure non-localhost HTTP origins). Never stores raw passwords.
 */
function fallbackSaltedDigestHex(password, saltHex) {
  const input = `${saltHex}:${password}:polygen_v1`
  let h1 = 0x811c9dc5
  let h2 = 0x9e3779b9
  let h3 = 0x85ebca6b
  let h4 = 0xc2b2ae35
  for (let round = 0; round < 1024; round += 1) {
    for (let i = 0; i < input.length; i += 1) {
      const ch = input.charCodeAt(i)
      h1 = Math.imul(h1 ^ (ch + round), 0x01000193) >>> 0
      h2 = Math.imul(h2 + ch + (h1 >>> 3), 0x85ebca6b) >>> 0
      h3 = Math.imul(h3 ^ (h2 + i), 0xc2b2ae35) >>> 0
      h4 = Math.imul(h4 + (h3 ^ ch), 0x27d4eb2f) >>> 0
    }
  }
  return [h1, h2, h3, h4].map((n) => n.toString(16).padStart(8, '0')).join('')
}

async function hashPasswordWithSalt(password, saltHex) {
  const subtle = typeof globalThis !== 'undefined' ? globalThis.crypto?.subtle : null
  if (subtle && typeof TextEncoder !== 'undefined') {
    try {
      const encoder = new TextEncoder()
      const keyMaterial = await subtle.importKey(
        'raw',
        encoder.encode(password),
        { name: 'PBKDF2' },
        false,
        ['deriveBits']
      )
      const derivedBits = await subtle.deriveBits(
        {
          name: 'PBKDF2',
          salt: hexToBytes(saltHex),
          iterations: 50000,
          hash: 'SHA-256',
        },
        keyMaterial,
        256
      )
      return `pbkdf2$${bytesToHex(new Uint8Array(derivedBits))}`
    } catch {
      // Fall through cleanly if browser rejects SubtleCrypto in restricted context
    }
  }
  return `fb$${fallbackSaltedDigestHex(password, saltHex)}`
}

function constantTimeEqual(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) {
    return false
  }
  let diff = 0
  for (let i = 0; i < a.length; i += 1) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i)
  }
  return diff === 0
}

export function computeInitials(fullName) {
  const parts = String(fullName || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  if (parts.length === 0) return 'PG'
  return parts
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
}

function sanitizeSessionUser(raw) {
  if (!raw || typeof raw !== 'object' || !raw.email || !raw.name) {
    return null
  }
  return {
    id: raw.id || `usr_${Date.now()}`,
    name: String(raw.name).trim(),
    email: String(raw.email).trim().toLowerCase(),
    avatar: raw.avatar || computeInitials(raw.name),
    role: raw.role || '3D Creator',
    plan: raw.plan || 'Standard',
    rememberMe: Boolean(raw.rememberMe),
  }
}

function readRegisteredAccounts() {
  const storage = getSafeStorage('local')
  if (!storage) return []
  try {
    const raw = storage.getItem(ACCOUNTS_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function writeRegisteredAccounts(accounts) {
  const storage = getSafeStorage('local')
  if (!storage) return
  try {
    storage.setItem(ACCOUNTS_KEY, JSON.stringify(accounts))
  } catch {
    // Ignore storage quota errors
  }
}

export function clearActiveSession() {
  const session = getSafeStorage('session')
  const local = getSafeStorage('local')
  try {
    session?.removeItem(SESSION_KEY)
    local?.removeItem(SESSION_KEY)
    local?.removeItem(LEGACY_DEMO_KEY)
  } catch {
    // Ignore storage removal errors
  }
}

function persistActiveSession(sessionUser, rememberMe = false) {
  const sanitized = sanitizeSessionUser({ ...sessionUser, rememberMe })
  if (!sanitized) return null

  const session = getSafeStorage('session')
  const local = getSafeStorage('local')

  try {
    session?.setItem(SESSION_KEY, JSON.stringify(sanitized))
    if (rememberMe) {
      local?.setItem(SESSION_KEY, JSON.stringify(sanitized))
    } else {
      local?.removeItem(SESSION_KEY)
    }
    local?.removeItem(LEGACY_DEMO_KEY)
  } catch {
    // Ignore storage errors
  }

  return sanitized
}

export function readActiveSession() {
  const session = getSafeStorage('session')
  const local = getSafeStorage('local')

  // Clean up any legacy pre-fix auto-login key
  try {
    local?.removeItem(LEGACY_DEMO_KEY)
  } catch {
    // Ignore
  }

  for (const store of [session, local]) {
    if (!store) continue
    try {
      const raw = store.getItem(SESSION_KEY)
      if (!raw) continue
      const parsed = sanitizeSessionUser(JSON.parse(raw))
      if (parsed) {
        // Mirror remembered local session into active sessionStorage for this tab
        if (store === local && session) {
          session.setItem(SESSION_KEY, JSON.stringify(parsed))
        }
        return parsed
      }
    } catch {
      // Ignore malformed JSON
    }
  }
  return null
}

export async function registerLocalAccount({ fullName, email, password, rememberMe = false }) {
  const trimmedName = String(fullName || '').trim()
  const normalizedEmail = String(email || '').trim().toLowerCase()

  if (!trimmedName || !normalizedEmail || !password) {
    return {
      success: false,
      error: 'Full name, email address, and password are required.',
    }
  }

  const accounts = readRegisteredAccounts()
  const duplicate = accounts.find((acc) => acc.email?.toLowerCase() === normalizedEmail)
  if (duplicate) {
    return {
      success: false,
      error: 'An account with this email already exists. Please sign in instead.',
    }
  }

  const salt = generateRandomSaltHex(16)
  const passwordHash = await hashPasswordWithSalt(password, salt)

  const newAccountRecord = {
    id: `usr_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    name: trimmedName,
    email: normalizedEmail,
    avatar: computeInitials(trimmedName),
    role: '3D Creator',
    plan: 'Standard',
    salt,
    passwordHash,
    createdAt: new Date().toISOString(),
  }

  writeRegisteredAccounts([...accounts, newAccountRecord])

  const sessionUser = persistActiveSession(newAccountRecord, rememberMe)
  return { success: true, user: sessionUser }
}

export async function authenticateLocalAccount({ email, password, rememberMe = false }) {
  const normalizedEmail = String(email || '').trim().toLowerCase()
  const rawPassword = String(password || '')

  if (!normalizedEmail || !rawPassword) {
    return {
      success: false,
      error: 'Email address and password are required.',
    }
  }

  const accounts = readRegisteredAccounts()
  const account = accounts.find((acc) => acc.email?.toLowerCase() === normalizedEmail)

  if (!account || !account.salt || !account.passwordHash) {
    return {
      success: false,
      error: 'Invalid email or password. Please check your credentials or create an account.',
    }
  }

  const computedHash = await hashPasswordWithSalt(rawPassword, account.salt)
  if (!constantTimeEqual(computedHash, account.passwordHash)) {
    return {
      success: false,
      error: 'Invalid email or password. Please check your credentials and try again.',
    }
  }

  const sessionUser = persistActiveSession(account, rememberMe)
  return { success: true, user: sessionUser }
}

export function updateStoredUserProfile(currentUser, updates) {
  if (!currentUser?.email) return null

  const cleanUpdates = { ...updates }
  delete cleanUpdates.password
  delete cleanUpdates.passwordHash
  delete cleanUpdates.salt

  const nextName = (cleanUpdates.name ?? currentUser.name ?? '').trim()
  const nextEmail = (cleanUpdates.email ?? currentUser.email ?? '').trim().toLowerCase()
  const nextRole = (cleanUpdates.role ?? currentUser.role ?? '3D Creator').trim() || '3D Creator'

  const nextProfile = sanitizeSessionUser({
    ...currentUser,
    ...cleanUpdates,
    name: nextName || currentUser.name,
    email: nextEmail || currentUser.email,
    avatar: computeInitials(nextName || currentUser.name),
    role: nextRole,
  })

  // Update matching registered account record while preserving salt & passwordHash
  const accounts = readRegisteredAccounts()
  const updatedAccounts = accounts.map((acc) => {
    if (acc.id === currentUser.id || acc.email?.toLowerCase() === currentUser.email.toLowerCase()) {
      return {
        ...acc,
        name: nextProfile.name,
        email: nextProfile.email,
        avatar: nextProfile.avatar,
        role: nextProfile.role,
      }
    }
    return acc
  })
  writeRegisteredAccounts(updatedAccounts)

  return persistActiveSession(nextProfile, currentUser.rememberMe)
}
