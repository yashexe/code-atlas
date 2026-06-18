import { useCallback, useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'

import { api } from '../api'
import AtlasMap from '../components/AtlasMap'
import { DetailPanel, OverviewPanel } from '../components/NodePanel'
import { LENS_LEGENDS } from '../lenses'
import type { GraphNode, GraphPayload, Insights, Lens, RepoInfo } from '../types'

const LENSES = Object.keys(LENS_LEGENDS) as Lens[]

export default function AtlasPage() {
  const { repoId: repoIdParam } = useParams()
  const repoId = Number(repoIdParam)
  const [params, setParams] = useSearchParams()
  const prefix = params.get('at') ?? ''

  const [repo, setRepo] = useState<RepoInfo | null>(null)
  const [graph, setGraph] = useState<GraphPayload | null>(null)
  const [insights, setInsights] = useState<Insights | null>(null)
  const [lens, setLens] = useState<Lens>('ownership')
  const [showFlows, setShowFlows] = useState(false)
  const [selectedPath, setSelectedPath] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<{ path: string }[]>([])

  const ready = repo?.status === 'ready'

  // poll repo status until ready; keep polling slowly after for refreshes
  useEffect(() => {
    let alive = true
    const tick = () => api.repos.get(repoId).then((r) => alive && setRepo(r)).catch(() => {})
    tick()
    const t = setInterval(tick, 2500)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [repoId])

  useEffect(() => {
    if (!ready) return
    api.graph(repoId, prefix).then(setGraph).catch(() => {})
  }, [repoId, prefix, ready, repo?.last_ingested_at])

  useEffect(() => {
    if (!ready) return
    api.insights(repoId).then(setInsights).catch(() => {})
  }, [repoId, ready, repo?.last_ingested_at])

  // file search
  useEffect(() => {
    if (!query.trim() || !ready) {
      setHits([])
      return
    }
    const t = setTimeout(() => {
      api.searchFiles(repoId, query.trim()).then(setHits).catch(() => {})
    }, 200)
    return () => clearTimeout(t)
  }, [query, repoId, ready])

  const navigate = useCallback(
    (p: string) => {
      setSelectedPath(null)
      setParams(p ? { at: p } : {}, { replace: false })
    },
    [setParams],
  )

  const onSelect = useCallback((node: GraphNode | null) => {
    setSelectedPath(node ? node.path : null)
  }, [])

  if (repo && repo.status === 'error') {
    return (
      <div className="splash">
        <div className="box">
          <h2>Survey failed</h2>
          <p className="msg">{repo.error}</p>
          <button className="btn primary" onClick={() => api.repos.refresh(repoId)}>
            Retry survey
          </button>
        </div>
      </div>
    )
  }

  if (!ready || !graph) {
    return (
      <div className="splash">
        <div className="box">
          <div className="sweep" />
          <h2>Surveying {repo?.full_name ?? '…'}</h2>
          <p className="msg">{repo?.job?.message ?? 'waiting for the expedition to start'}</p>
          <div className="bar">
            <i style={{ width: `${Math.round((repo?.job?.progress ?? 0) * 100)}%` }} />
          </div>
        </div>
      </div>
    )
  }

  const legend = LENS_LEGENDS[lens]

  return (
    <div className="atlas">
      <div className="mapwrap">
        <AtlasMap
          payload={graph}
          lens={lens}
          showFlows={showFlows}
          selectedPath={selectedPath}
          onSelect={onSelect}
          onNavigate={navigate}
        />
        <div className="maptools">
          <div className="crumbs">
            <button onClick={() => navigate('')}>{repo!.full_name.split('/')[1]}</button>
            {graph.breadcrumbs.map((c) => (
              <span key={c.prefix}>
                <span className="sep"> / </span>
                {c.prefix === prefix ? (
                  <span className="here">{c.label}</span>
                ) : (
                  <button onClick={() => navigate(c.prefix)}>{c.label}</button>
                )}
              </span>
            ))}
          </div>
          <div className="lensbar">
            {LENSES.map((l) => (
              <button key={l} className={l === lens ? 'on' : ''} onClick={() => setLens(l)}>
                {LENS_LEGENDS[l].label}
              </button>
            ))}
          </div>
          <div className="lensbar">
            <button className={showFlows ? 'on' : ''} onClick={() => setShowFlows((v) => !v)}>
              ⇉ Flows
            </button>
          </div>
          <div className="searchbox">
            <input
              className="field"
              placeholder="find a file…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            {!!hits.length && (
              <div className="searchhits">
                {hits.map((h) => (
                  <button
                    key={h.path}
                    onClick={() => {
                      const dir = h.path.includes('/') ? h.path.slice(0, h.path.lastIndexOf('/')) : ''
                      navigate(dir)
                      setSelectedPath(h.path)
                      setQuery('')
                    }}
                  >
                    {h.path}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
        <div className="legend">
          <div>LENS · {legend.label.toUpperCase()}</div>
          <div className="swatches">
            {legend.stops.map((s, i) => (
              <span className="sw" key={i} style={{ background: s }} />
            ))}
          </div>
          <div className="hint">
            {legend.note}
            <br />
            red ring = bus-factor-1 under churn · select a node to light its flows · double-click a
            territory to enter it
          </div>
        </div>
      </div>
      {selectedPath ? (
        <DetailPanel
          repoId={repoId}
          path={selectedPath}
          onOpenPath={setSelectedPath}
          onEnterModule={navigate}
        />
      ) : (
        <OverviewPanel insights={insights} repoName={repo!.full_name} onOpenPath={setSelectedPath} />
      )}
    </div>
  )
}
