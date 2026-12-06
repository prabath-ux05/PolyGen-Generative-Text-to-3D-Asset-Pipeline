import { useState } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Sidebar from './components/Sidebar/Sidebar.jsx'
import Navbar from './components/Navbar/Navbar.jsx'
import Dashboard from './pages/Dashboard/Dashboard.jsx'
import CreateModel from './pages/CreateModel/CreateModel.jsx'
import MyAssets from './pages/MyAssets/MyAssets.jsx'
import GenerationHistory from './pages/GenerationHistory/GenerationHistory.jsx'
import Templates from './pages/Templates/Templates.jsx'
import Settings from './pages/Settings/Settings.jsx'
import HelpSupport from './pages/HelpSupport/HelpSupport.jsx'
import Login from './pages/Auth/Login.jsx'
import SignUp from './pages/Auth/SignUp.jsx'
import {
  ProtectedRoute,
  PublicOnlyRoute,
  HomeRoute,
} from './components/Auth/RouteGuards.jsx'
import { AuthProvider } from './context/AuthContext.jsx'
import { ToastProvider } from './context/ToastContext.jsx'
import { AssetProvider } from './context/AssetContext.jsx'
import './styles/app.css'

const pageTitles = {
  '/dashboard': 'Dashboard',
  '/': 'Dashboard',
  '/create': 'Create 3D Model',
  '/assets': 'My Assets',
  '/history': 'Generation History',
  '/templates': 'Templates',
  '/settings': 'Settings',
  '/profile': 'Profile',
  '/help': 'Help & Support',
}

function AuthenticatedAppShell() {
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <div className="app-layout">
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="app-main">
        <Navbar
          pageTitles={pageTitles}
          onMenuToggle={() => setSidebarOpen(!sidebarOpen)}
        />
        <main className="app-content">
          <Routes>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/create" element={<CreateModel />} />
            <Route path="/assets" element={<MyAssets />} />
            <Route path="/history" element={<GenerationHistory />} />
            <Route path="/templates" element={<Templates />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/profile" element={<Settings initialTab="profile" />} />
            <Route path="/help" element={<HelpSupport />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <AssetProvider>
          <Routes>
            {/* ── Public Landing & Authentication Pages ── */}
            <Route path="/" element={<HomeRoute />} />
            <Route
              path="/login"
              element={
                <PublicOnlyRoute>
                  <Login />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/signup"
              element={
                <PublicOnlyRoute>
                  <SignUp />
                </PublicOnlyRoute>
              }
            />

            {/* ── Protected Authenticated Workspace ── */}
            <Route
              path="/*"
              element={
                <ProtectedRoute>
                  <AuthenticatedAppShell />
                </ProtectedRoute>
              }
            />
          </Routes>
        </AssetProvider>
      </ToastProvider>
    </AuthProvider>
  )
}

export default App
