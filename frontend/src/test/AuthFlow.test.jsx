import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from '../App.jsx'

// Avoid WebGL context dependency inside jsdom when authenticated routes mount Dashboard
vi.mock('../components/ModelViewer/ModelViewer.jsx', () => ({
  default: ({ modelUrl }) => (
    <div data-testid="mock-model-viewer">
      <span>Viewer: {modelUrl}</span>
    </div>
  ),
}))

function renderAppAt(initialPath = '/') {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <App />
    </MemoryRouter>
  )
}

describe('Authentication Flow & Protected Routing', () => {
  beforeEach(() => {
    window.localStorage.clear()
    window.sessionStorage.clear()
  })

  it('shows public Welcome page with Log In and Sign Up on a fresh session without auto-login', () => {
    renderAppAt('/')

    expect(
      screen.getByRole('heading', { name: /transform text prompts into/i })
    ).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /log in/i }).length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByRole('link', { name: /sign up|create your account/i }).length).toBeGreaterThanOrEqual(1)

    // Must not expose dashboard or any hardcoded user name
    expect(screen.queryByText(/Samiksha Patil/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/samiksha@polygen\.ai/i)).not.toBeInTheDocument()
    expect(
      screen.queryByText(/Describe any object, scene, or character/i)
    ).not.toBeInTheDocument()
  })

  it.each([
    '/dashboard',
    '/create',
    '/assets',
    '/history',
    '/templates',
    '/settings',
    '/profile',
    '/help',
  ])('blocks unauthenticated access to protected route %s and redirects to Login', (route) => {
    renderAppAt(route)

    expect(screen.getByRole('heading', { name: /welcome back/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /sign in to polygen/i })).toBeInTheDocument()
    expect(screen.queryByText(/Samiksha Patil/i)).not.toBeInTheDocument()
  })

  it('registers a new user without storing plain-text passwords, displays their own profile, persists on refresh, and signs out securely', async () => {
    const { container, unmount } = renderAppAt('/signup')

    fireEvent.change(screen.getByLabelText(/full name/i), {
      target: { value: 'Jordan Patel' },
    })
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'jordan.patel@example.com' },
    })
    fireEvent.change(screen.getByLabelText(/^password/i), {
      target: { value: 'SecurePass#2026' },
    })
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: 'SecurePass#2026' },
    })
    fireEvent.click(container.querySelector('#signup-terms'))
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))

    // Lands on Dashboard after successful registration
    await waitFor(() => {
      expect(
        screen.getByText(/Describe any object, scene, or character/i)
      ).toBeInTheDocument()
    })

    // Ensure plain-text password is NEVER stored in localStorage or sessionStorage
    const allLocal = JSON.stringify(window.localStorage)
    const allSession = JSON.stringify(window.sessionStorage)
    expect(allLocal).not.toContain('SecurePass#2026')
    expect(allSession).not.toContain('SecurePass#2026')

    // Profile dropdown shows the newly registered user's own name & email
    fireEvent.click(screen.getByRole('button', { name: /profile menu/i }))
    const profileMenu = screen.getByRole('menu')
    expect(within(profileMenu).getByText('Jordan Patel')).toBeInTheDocument()
    expect(within(profileMenu).getByText('jordan.patel@example.com')).toBeInTheDocument()

    // Simulate browser refresh: session stays active in sessionStorage
    unmount()
    renderAppAt('/dashboard')
    expect(
      screen.getByText(/Describe any object, scene, or character/i)
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /profile menu/i }))
    const refreshedMenu = screen.getByRole('menu')
    expect(within(refreshedMenu).getByText('Jordan Patel')).toBeInTheDocument()

    // Sign Out returns user to public Landing page and clears session
    fireEvent.click(screen.getByRole('menuitem', { name: /sign out/i }))
    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /transform text prompts into/i })
      ).toBeInTheDocument()
    })

    // Visiting /dashboard after Sign Out requires login again
    unmount()
    renderAppAt('/dashboard')
    expect(screen.getByRole('heading', { name: /welcome back/i })).toBeInTheDocument()
  })

  it('rejects invalid credentials on login and allows login with valid registered credentials', async () => {
    // 1. Register user first
    const { container, unmount } = renderAppAt('/signup')
    fireEvent.change(screen.getByLabelText(/full name/i), {
      target: { value: 'Maya Lin' },
    })
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'maya.lin@example.com' },
    })
    fireEvent.change(screen.getByLabelText(/^password/i), {
      target: { value: 'MayaSecret#99' },
    })
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: 'MayaSecret#99' },
    })
    fireEvent.click(container.querySelector('#signup-terms'))
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))

    await waitFor(() => {
      expect(
        screen.getByText(/Describe any object, scene, or character/i)
      ).toBeInTheDocument()
    })

    // Sign out
    fireEvent.click(screen.getByRole('button', { name: /profile menu/i }))
    fireEvent.click(screen.getByRole('menuitem', { name: /sign out/i }))
    unmount()

    // 2. Attempt login with wrong password
    renderAppAt('/login')
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: 'maya.lin@example.com' },
    })
    fireEvent.change(screen.getByLabelText(/^password/i), {
      target: { value: 'WrongPassword1!' },
    })
    fireEvent.click(screen.getByRole('button', { name: /sign in to polygen/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/invalid email or password/i)
    })
    expect(
      screen.queryByText(/Describe any object, scene, or character/i)
    ).not.toBeInTheDocument()

    // 3. Attempt login with correct registered password
    fireEvent.change(screen.getByLabelText(/^password/i), {
      target: { value: 'MayaSecret#99' },
    })
    fireEvent.click(screen.getByRole('button', { name: /sign in to polygen/i }))

    await waitFor(() => {
      expect(
        screen.getByText(/Describe any object, scene, or character/i)
      ).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /profile menu/i }))
    const loginMenu = screen.getByRole('menu')
    expect(within(loginMenu).getByText('Maya Lin')).toBeInTheDocument()
    expect(within(loginMenu).getByText('maya.lin@example.com')).toBeInTheDocument()
  })
})
