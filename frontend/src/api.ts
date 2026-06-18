import type {
  GraphPayload,
  Insights,
  NodeDetail,
  PRDetail,
  PRSummary,
  RepoInfo,
} from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`/api${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!resp.ok) {
    let detail = resp.statusText
    try {
      detail = (await resp.json()).detail ?? detail
    } catch {
      /* keep statusText */
    }
    throw new Error(detail)
  }
  return resp.json() as Promise<T>
}

export const api = {
  me: () => request<{ login: string; name: string | null }>('/auth/me'),
  repos: {
    list: () => request<RepoInfo[]>('/repos'),
    add: (fullName: string) =>
      request<RepoInfo>('/repos', { method: 'POST', body: JSON.stringify({ full_name: fullName }) }),
    get: (id: number) => request<RepoInfo>(`/repos/${id}`),
    refresh: (id: number) => request<RepoInfo>(`/repos/${id}/refresh`, { method: 'POST' }),
    remove: (id: number) => request<{ ok: boolean }>(`/repos/${id}`, { method: 'DELETE' }),
  },
  graph: (repoId: number, prefix = '') =>
    request<GraphPayload>(`/repos/${repoId}/graph?prefix=${encodeURIComponent(prefix)}`),
  node: (repoId: number, path: string) =>
    request<NodeDetail>(`/repos/${repoId}/node?path=${encodeURIComponent(path)}`),
  searchFiles: (repoId: number, q: string) =>
    request<{ id: number; path: string; language: string | null; loc: number }[]>(
      `/repos/${repoId}/files?q=${encodeURIComponent(q)}`,
    ),
  prs: (repoId: number) => request<PRSummary[]>(`/repos/${repoId}/prs`),
  pr: (repoId: number, number: number) => request<PRDetail>(`/repos/${repoId}/prs/${number}`),
  insights: (repoId: number) => request<Insights>(`/repos/${repoId}/insights`),
}
