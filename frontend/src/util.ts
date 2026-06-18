export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return '—'
  const ms = Date.now() - new Date(iso).getTime()
  const min = Math.floor(ms / 60000)
  if (min < 1) return 'just now'
  if (min < 60) return `${min}m ago`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h}h ago`
  const d = Math.floor(h / 24)
  if (d < 60) return `${d}d ago`
  return `${Math.floor(d / 30)}mo ago`
}

export function fmt(n: number | null | undefined): string {
  if (n == null) return '—'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 10_000) return `${Math.round(n / 1000)}k`
  if (n >= 1_000) return `${(n / 1000).toFixed(1)}k`
  return String(n)
}

export function pct(x: number | null | undefined): string {
  if (x == null) return '—'
  return `${Math.round(x * 100)}%`
}

export function riskColor(score: number | null): string {
  if (score == null) return 'var(--faint)'
  if (score < 33) return 'var(--green)'
  if (score < 60) return 'var(--amber)'
  return 'var(--red)'
}

export function initials(login: string | null, name: string | null): string {
  const s = login || name || '?'
  return s.slice(0, 2).toUpperCase()
}
