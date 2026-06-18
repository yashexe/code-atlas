import { FormEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api } from '../api'
import type { RepoInfo } from '../types'
import { timeAgo } from '../util'

export default function HomePage() {
  const [repos, setRepos] = useState<RepoInfo[]>([])
  const [input, setInput] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = () => api.repos.list().then(setRepos).catch(() => {})

  useEffect(() => {
    load()
    const t = setInterval(load, 3000)
    return () => clearInterval(t)
  }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!input.trim()) return
    setBusy(true)
    setError(null)
    try {
      await api.repos.add(input.trim())
      setInput('')
      load()
    } catch (err: any) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="home">
      <div className="kicker">Navigation charts for software</div>
      <h1>
        Every codebase is a <em>territory</em>.<br />
        Chart it.
      </h1>
      <p className="lede">
        Code Atlas ingests a repository and draws its living map — ownership, dependencies,
        knowledge concentration, AI-maintained territory, and the risk hiding in every pull request.
      </p>
      <form className="addform" onSubmit={submit}>
        <input
          className="field"
          placeholder="owner/repository or GitHub URL"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button className="btn primary" disabled={busy}>
          {busy ? 'Charting…' : 'Chart it'}
        </button>
      </form>
      {error && <p className="formerr">⚠ {error}</p>}

      <div className="repolist">
        {repos.map((r, i) => (
          <Link
            className="repocard"
            to={`/repo/${r.id}`}
            key={r.id}
            style={{ animationDelay: `${0.2 + i * 0.05}s` }}
          >
            <div className="row">
              <span className="name">{r.full_name}</span>
              <span className={`chip ${r.status}`}>{r.status}</span>
            </div>
            <div className="meta">
              <span>⎇ {r.default_branch}</span>
              {r.head_sha && <span>{r.head_sha.slice(0, 8)}</span>}
              <span>surveyed {timeAgo(r.last_ingested_at)}</span>
              {r.notes?.prs && <span>◌ {r.notes.prs}</span>}
            </div>
            {(r.status === 'ingesting' || r.status === 'pending') && (
              <div className="bar">
                <i style={{ width: `${Math.round((r.job?.progress ?? 0) * 100)}%` }} />
              </div>
            )}
            {r.status === 'error' && <div className="err">⚠ {r.error}</div>}
          </Link>
        ))}
        {!repos.length && (
          <p className="empty">no charts yet — add a repository above to begin the survey</p>
        )}
      </div>
    </main>
  )
}
