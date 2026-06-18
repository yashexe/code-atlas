import { useEffect, useState } from 'react'

import { api } from '../api'
import type { ContributorBrief, Insights, NodeDetail } from '../types'
import { fmt, initials, pct, timeAgo } from '../util'

function Avatar({ c }: { c: { login: string | null; name: string | null; avatar_url: string | null } }) {
  if (c.avatar_url) return <img src={c.avatar_url} alt="" />
  return <span className="avatar-fallback">{initials(c.login, c.name)}</span>
}

function OwnerList({ owners }: { owners: ContributorBrief[] }) {
  if (!owners.length) return <p className="dim mono">no ownership data</p>
  const top = owners[0]?.score ?? owners[0]?.share ?? 1
  return (
    <div>
      {owners.map((o) => {
        const value = o.score ?? o.share ?? 0
        const comp = o.components
        return (
          <div className="ownerrow" key={`${o.id}-${o.login}-${o.name}`}>
            <Avatar c={o} />
            <div className="who">
              <div className="n">
                {o.login || o.name || 'unknown'}
                {o.is_ai && <span className="aitag mono"> ⟡ ai</span>}
                {o.is_bot && !o.is_ai && <span className="dim mono"> · bot</span>}
              </div>
              {comp ? (
                <div className="d">
                  R {pct(comp.recency)} · P {pct(comp.proportion)} · Q {pct(comp.prs)} · V {pct(comp.reviews)}
                </div>
              ) : (
                <div className="ownerbar">
                  <i style={{ width: `${(value / (top || 1)) * 100}%` }} />
                </div>
              )}
            </div>
            <span className="share">{pct(value)}</span>
          </div>
        )
      })}
    </div>
  )
}

function Stats({ items }: { items: { k: string; v: string; tone?: string }[] }) {
  return (
    <div className="statgrid">
      {items.map((s) => (
        <div className="stat" key={s.k}>
          <div className={`v ${s.tone ?? ''}`}>{s.v}</div>
          <div className="k">{s.k}</div>
        </div>
      ))}
    </div>
  )
}

function busTone(bf: number): string {
  return bf <= 1 ? 'bad' : bf === 2 ? 'warn' : 'good'
}

function CommitList({ commits }: { commits: NodeDetail['recent_commits'] }) {
  if (!commits.length) return <p className="dim mono">no commits in window</p>
  return (
    <div>
      {commits.map((c) => (
        <div className="commitrow" key={c.sha + (c.authored_at ?? '')}>
          <div className="m">{c.message || '(no message)'}</div>
          <div className="meta">
            <span>{c.sha}</span>
            <span>{c.author}</span>
            <span>{timeAgo(c.authored_at)}</span>
            {c.is_ai && <span className="aitag">⟡ ai</span>}
          </div>
        </div>
      ))}
    </div>
  )
}

interface DetailProps {
  repoId: number
  path: string
  onOpenPath: (path: string) => void
  onEnterModule: (prefix: string) => void
}

export function DetailPanel({ repoId, path, onOpenPath, onEnterModule }: DetailProps) {
  const [detail, setDetail] = useState<NodeDetail | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setDetail(null)
    setError(null)
    api.node(repoId, path).then(setDetail).catch((e) => setError(e.message))
  }, [repoId, path])

  if (error) return <div className="sidepanel"><p className="dim mono">{error}</p></div>
  if (!detail) return <div className="sidepanel"><p className="dim mono">reading chart…</p></div>

  const m = detail.metrics
  const name = path.split('/').pop()

  if (detail.kind === 'file') {
    return (
      <aside className="sidepanel">
        <h2>{name}</h2>
        <div className="subtitle">{path} · {detail.language ?? 'unknown'} · {fmt(detail.loc)} loc</div>
        <Stats
          items={[
            { k: 'bus factor', v: String(m.bus_factor ?? 0), tone: busTone(m.bus_factor ?? 0) },
            { k: 'concentration', v: pct(m.hhi) },
            { k: 'ai share', v: pct(m.ai_share) },
            { k: 'churn 90d', v: fmt(m.churn_90d) },
            { k: 'commits', v: fmt(m.total_commits) },
            { k: 'modified', v: timeAgo(m.last_modified_at) },
          ]}
        />
        <section>
          <h3>Who knows this file</h3>
          <OwnerList owners={detail.owners} />
        </section>
        {!!detail.imports?.length && (
          <section>
            <h3>Depends on</h3>
            <div className="pathlist">
              {detail.imports.map((p) => (
                <button key={p} onClick={() => onOpenPath(p)}>{p}</button>
              ))}
            </div>
          </section>
        )}
        {!!detail.imported_by?.length && (
          <section>
            <h3>Depended on by</h3>
            <div className="pathlist">
              {detail.imported_by.map((p) => (
                <button key={p} onClick={() => onOpenPath(p)}>{p}</button>
              ))}
            </div>
          </section>
        )}
        {!!detail.symbols?.length && (
          <section>
            <h3>Symbols</h3>
            <div className="pathlist">
              {detail.symbols.map((s) => (
                <div className="row" key={`${s.kind}:${s.name}:${s.line}`}>
                  <span>{s.kind === 'class' ? '◆' : '·'} {s.name}</span>
                  <span className="aux">L{s.line}</span>
                </div>
              ))}
            </div>
          </section>
        )}
        <section>
          <h3>Recent history</h3>
          <CommitList commits={detail.recent_commits} />
        </section>
      </aside>
    )
  }

  return (
    <aside className="sidepanel">
      <h2><em>{name}/</em></h2>
      <div className="subtitle">{path} · module · {detail.files} files · {fmt(detail.loc)} loc</div>
      <Stats
        items={[
          { k: 'bus-1 files', v: String(m.bus_factor_1_files ?? 0), tone: (m.bus_factor_1_files ?? 0) > 0 ? 'warn' : 'good' },
          { k: 'ai share', v: pct(m.ai_share) },
          { k: 'churn 90d', v: fmt(m.churn_90d) },
        ]}
      />
      <section>
        <button className="btn" onClick={() => onEnterModule(path)}>Enter module →</button>
      </section>
      <section>
        <h3>Who knows this module</h3>
        <OwnerList owners={detail.owners} />
      </section>
      {!!detail.hotspots?.length && (
        <section>
          <h3>Hotspots</h3>
          <div className="pathlist">
            {detail.hotspots.map((h) => (
              <button key={h.path} onClick={() => onOpenPath(h.path)}>
                {h.path.slice(path.length + 1)}
                <span className="aux">bus {h.bus_factor} · churn {fmt(h.churn_90d)}</span>
              </button>
            ))}
          </div>
        </section>
      )}
      <section>
        <h3>Recent history</h3>
        <CommitList commits={detail.recent_commits} />
      </section>
    </aside>
  )
}

interface OverviewProps {
  insights: Insights | null
  repoName: string
  onOpenPath: (path: string) => void
}

export function OverviewPanel({ insights, repoName, onOpenPath }: OverviewProps) {
  if (!insights) return <div className="sidepanel"><p className="dim mono">surveying…</p></div>
  const s = insights.summary
  return (
    <aside className="sidepanel">
      <h2><em>{repoName.split('/')[1]}</em></h2>
      <div className="subtitle">{repoName} · expedition overview</div>
      <Stats
        items={[
          { k: 'files', v: fmt(s.files) },
          { k: 'lines', v: fmt(s.loc) },
          { k: 'commits', v: fmt(s.commits) },
          { k: 'contributors', v: fmt(s.contributors) },
          { k: 'ai share', v: pct(s.ai_share), tone: s.ai_share > 0.4 ? 'warn' : '' },
          { k: 'bus-1 files', v: fmt(s.bus_factor_1_files), tone: s.bus_factor_1_files > 0 ? 'warn' : 'good' },
        ]}
      />
      <section>
        <h3>Knowledge risks · bus factor 1</h3>
        {insights.knowledge_risks.length ? (
          <div className="pathlist">
            {insights.knowledge_risks.map((f) => (
              <button key={f.path} onClick={() => onOpenPath(f.path)}>
                {f.path}
                <span className="aux">churn {fmt(f.churn_90d)}</span>
              </button>
            ))}
          </div>
        ) : (
          <p className="dim mono">none under active churn</p>
        )}
      </section>
      <section>
        <h3>Hotspots · concentrated &amp; busy</h3>
        <div className="pathlist">
          {insights.hotspots.map((f) => (
            <button key={f.path} onClick={() => onOpenPath(f.path)}>
              {f.path}
              <span className="aux">{pct(f.hhi)} · {fmt(f.churn_90d)}</span>
            </button>
          ))}
        </div>
      </section>
      {!!insights.ai_hotspots.length && (
        <section>
          <h3>AI-maintained territory</h3>
          <div className="pathlist">
            {insights.ai_hotspots.map((f) => (
              <button key={f.path} onClick={() => onOpenPath(f.path)}>
                {f.path}
                <span className="aux aitag">{pct(f.ai_share)}</span>
              </button>
            ))}
          </div>
        </section>
      )}
      <section>
        <h3>Crew · knowledge share</h3>
        {insights.contributors.map((c, i) => (
          <div className="ownerrow" key={`${c.login ?? c.name}-${i}`}>
            <Avatar c={c} />
            <div className="who">
              <div className="n">
                {c.login || c.name}
                {c.is_ai && <span className="aitag mono"> ⟡ ai</span>}
              </div>
              <div className="ownerbar">
                <i style={{ width: `${(c.knowledge_share / (insights.contributors[0]?.knowledge_share || 1)) * 100}%` }} />
              </div>
            </div>
            <span className="share">{pct(c.knowledge_share)}</span>
          </div>
        ))}
      </section>
    </aside>
  )
}
