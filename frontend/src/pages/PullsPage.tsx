import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { api } from '../api'
import type { PRDetail, PRSummary } from '../types'
import { fmt, initials, pct, riskColor, timeAgo } from '../util'

const FACTOR_LABELS: Record<string, string> = {
  size: 'Diff size',
  breadth: 'Files touched',
  concentration: 'Knowledge concentration',
  bus_factor_1: 'Bus-factor-1 territory',
  unfamiliarity: 'Author unfamiliarity',
  ai_share: 'AI-maintained code',
}

function RiskBar({ score }: { score: number | null }) {
  return (
    <div className="riskcell">
      <div className="bar">
        <i style={{ width: `${score ?? 0}%`, background: riskColor(score) }} />
      </div>
      <span className="rv" style={{ color: riskColor(score) }}>
        {score == null ? '—' : Math.round(score)}
      </span>
    </div>
  )
}

export default function PullsPage() {
  const { repoId: repoIdParam } = useParams()
  const repoId = Number(repoIdParam)
  const [prs, setPrs] = useState<PRSummary[]>([])
  const [selected, setSelected] = useState<number | null>(null)
  const [detail, setDetail] = useState<PRDetail | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    api.prs(repoId).then((list) => {
      setPrs(list)
      setLoaded(true)
      if (list.length && selected == null) setSelected(list[0].number)
    }).catch(() => setLoaded(true))
  }, [repoId])

  useEffect(() => {
    if (selected == null) return
    setDetail(null)
    api.pr(repoId, selected).then(setDetail).catch(() => {})
  }, [repoId, selected])

  return (
    <div className="prspage">
      <div className="prlist">
        <h1>Pull requests, by risk</h1>
        {!prs.length && loaded && (
          <p className="empty">
            no pull requests charted — add a GITHUB_TOKEN to ingest PR and review signals
          </p>
        )}
        {!!prs.length && (
          <table className="prtable">
            <thead>
              <tr>
                <th>#</th>
                <th>Title</th>
                <th>Author</th>
                <th>State</th>
                <th>Δ</th>
                <th>Risk</th>
              </tr>
            </thead>
            <tbody>
              {prs.map((pr) => (
                <tr
                  key={pr.number}
                  className={pr.number === selected ? 'sel' : ''}
                  onClick={() => setSelected(pr.number)}
                >
                  <td className="prnum">#{pr.number}</td>
                  <td><div className="prtitle">{pr.title}</div></td>
                  <td className="mono dim">{pr.author?.login ?? '—'}</td>
                  <td><span className={`chip ${pr.state}`}>{pr.state}</span></td>
                  <td className="delta">
                    <span className="add">+{fmt(pr.additions)}</span>{' '}
                    <span className="del">−{fmt(pr.deletions)}</span>
                  </td>
                  <td><RiskBar score={pr.risk_score} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {detail && (
        <aside className="sidepanel">
          <h2>#{detail.number}</h2>
          <div className="subtitle">
            {detail.title} · {detail.author?.login ?? 'unknown'} · {timeAgo(detail.created_at)}
          </div>

          <section>
            <h3>Risk · {detail.risk_score == null ? '—' : Math.round(detail.risk_score)} / 100</h3>
            {Object.entries(detail.risk_factors).map(([key, value]) => (
              <div className="factor" key={key}>
                <div className="frow">
                  <span>{FACTOR_LABELS[key] ?? key}</span>
                  <span className="fv">{pct(value)}</span>
                </div>
                <div className="bar">
                  <i style={{ width: `${value * 100}%`, background: riskColor(value * 100) }} />
                </div>
              </div>
            ))}
          </section>

          <section>
            <h3>Recommended reviewers</h3>
            {detail.recommended_reviewers.length ? (
              detail.recommended_reviewers.map((r) => (
                <div className="ownerrow" key={r.contributor_id}>
                  {r.avatar_url ? (
                    <img src={r.avatar_url} alt="" />
                  ) : (
                    <span className="avatar-fallback">{initials(r.login, r.name)}</span>
                  )}
                  <div className="who">
                    <div className="n">{r.login || r.name}</div>
                    <div className="d">
                      {r.reasons[0] ? `owns ${pct(r.reasons[0].ownership)} of ${r.reasons[0].path.split('/').pop()}` : ''}
                      {r.recent_reviews > 0 && ` · ${r.recent_reviews} recent reviews here`}
                    </div>
                  </div>
                  <span className="share">{pct(r.score)}</span>
                </div>
              ))
            ) : (
              <p className="dim mono">no candidates — files unowned or unmapped</p>
            )}
          </section>

          {!!detail.reviews.length && (
            <section>
              <h3>Reviews so far</h3>
              <div className="pathlist">
                {detail.reviews.map((rv, i) => (
                  <div className="row" key={i}>
                    <span>{rv.reviewer}</span>
                    <span className="aux">{rv.state.toLowerCase()} · {timeAgo(rv.submitted_at)}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section>
            <h3>Files · {detail.changed_files}</h3>
            <div className="pathlist">
              {detail.files.map((f) => (
                <div className="row" key={f.path}>
                  <span>{f.path}</span>
                  <span className="aux">
                    <span style={{ color: 'var(--green)' }}>+{f.additions}</span>{' '}
                    <span style={{ color: 'var(--red)' }}>−{f.deletions}</span>
                  </span>
                </div>
              ))}
            </div>
          </section>
        </aside>
      )}
    </div>
  )
}
