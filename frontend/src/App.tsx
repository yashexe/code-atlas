import { useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useParams } from 'react-router-dom'

import { api } from './api'
import AtlasPage from './pages/AtlasPage'
import HomePage from './pages/HomePage'
import PullsPage from './pages/PullsPage'

function RepoNav() {
  const { repoId } = useParams()
  if (!repoId) return null
  return (
    <nav>
      <NavLink to={`/repo/${repoId}`} end className={({ isActive }) => (isActive ? 'active' : '')}>
        Map
      </NavLink>
      <NavLink to={`/repo/${repoId}/pulls`} className={({ isActive }) => (isActive ? 'active' : '')}>
        Pull Requests
      </NavLink>
    </nav>
  )
}

export default function App() {
  const [login, setLogin] = useState<string | null>(null)
  useEffect(() => {
    api.me().then((u) => setLogin(u.login)).catch(() => setLogin(null))
  }, [])

  return (
    <div className="app">
      <div className="graticule" />
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="rose">✦</span> Code Atlas
        </Link>
        <Routes>
          <Route path="/repo/:repoId/*" element={<RepoNav />} />
          <Route path="*" element={null} />
        </Routes>
        <div className="spacer" />
        {login && <span className="userchip">⌖ {login}</span>}
      </header>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/repo/:repoId" element={<AtlasPage />} />
        <Route path="/repo/:repoId/pulls" element={<PullsPage />} />
      </Routes>
    </div>
  )
}
