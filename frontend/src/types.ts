export interface JobInfo {
  id: number
  type: string
  status: string
  progress: number
  message: string | null
}

export interface RepoInfo {
  id: number
  full_name: string
  owner: string
  name: string
  default_branch: string
  head_sha: string | null
  status: string
  error: string | null
  notes: Record<string, string>
  last_ingested_at: string | null
  job: JobInfo | null
}

export interface ContributorBrief {
  id?: number
  login: string | null
  name: string | null
  avatar_url: string | null
  is_bot?: boolean
  is_ai?: boolean
  share?: number
  score?: number
  components?: Record<string, number> | null
}

export interface GraphNode {
  id: string
  kind: 'module' | 'file'
  context: boolean
  path: string
  label: string
  language: string | null
  files: number
  loc: number
  commits: number
  churn_30d: number
  churn_90d: number
  hhi: number
  ai_share: number
  bus_factor: number
  last_modified_at: string | null
  top_owner: ContributorBrief | null
}

export interface GraphEdge {
  source: string
  target: string
  weight: number
}

export interface GraphPayload {
  repo: { id: number; full_name: string; status: string }
  prefix: string
  breadcrumbs: { label: string; prefix: string }[]
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface CommitBrief {
  sha: string
  message: string
  author: string | null
  authored_at: string | null
  is_ai: boolean
}

export interface NodeDetail {
  kind: 'file' | 'module'
  path: string
  language?: string | null
  loc: number
  files?: number
  metrics: Record<string, any>
  owners: ContributorBrief[]
  symbols?: { name: string; kind: string; line: number }[]
  imports?: string[]
  imported_by?: string[]
  external_imports?: string[]
  knowledge_risks?: string[]
  hotspots?: { path: string; hhi: number; churn_90d: number; bus_factor: number }[]
  recent_commits: CommitBrief[]
}

export interface PRSummary {
  number: number
  title: string
  state: string
  author: ContributorBrief | null
  created_at: string | null
  merged_at: string | null
  additions: number
  deletions: number
  changed_files: number
  risk_score: number | null
}

export interface ReviewerRec {
  contributor_id: number
  login: string | null
  name: string | null
  avatar_url: string | null
  score: number
  recent_reviews: number
  reasons: { path: string; ownership: number }[]
}

export interface PRDetail extends PRSummary {
  risk_factors: Record<string, number>
  files: { path: string; additions: number; deletions: number }[]
  reviews: { reviewer: string | null; state: string; submitted_at: string | null }[]
  recommended_reviewers: ReviewerRec[]
}

export interface Insights {
  summary: {
    files: number
    loc: number
    commits: number
    pull_requests: number
    open_prs: number
    contributors: number
    ai_share: number
    bus_factor_1_files: number
  }
  hotspots: InsightFile[]
  knowledge_risks: InsightFile[]
  ai_hotspots: InsightFile[]
  contributors: {
    login: string | null
    name: string | null
    avatar_url: string | null
    is_bot: boolean
    is_ai: boolean
    knowledge_share: number
    commits: number
  }[]
}

export interface InsightFile {
  path: string
  hhi: number
  bus_factor: number
  ai_share: number
  churn_90d: number
  total_commits: number
}

export type Lens = 'terrain' | 'ownership' | 'busfactor' | 'ai' | 'activity'
