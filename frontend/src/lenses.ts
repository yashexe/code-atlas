import type { GraphNode, Lens } from './types'

function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]
}

function mix(a: string, b: string, t: number): string {
  const [r1, g1, b1] = hexToRgb(a)
  const [r2, g2, b2] = hexToRgb(b)
  const c = (x: number, y: number) => Math.round(x + (y - x) * t)
  return `rgb(${c(r1, r2)}, ${c(g1, g2)}, ${c(b1, b2)})`
}

/** three-stop ramp: a → b → c */
function ramp(a: string, b: string, c: string, t: number): string {
  return t < 0.5 ? mix(a, b, t * 2) : mix(b, c, (t - 0.5) * 2)
}

const GREEN = '#5fd68b'
const AMBER = '#ffb454'
const RED = '#ff6470'
const SLATE = '#3b4a5c'
const CYAN = '#53c2ff'
const VIOLET = '#b18cff'

const LANGUAGE_COLORS: Record<string, string> = {
  python: '#5fd68b',
  typescript: '#53c2ff',
  javascript: '#ffd866',
  go: '#66d9ef',
  rust: '#ff9e64',
  ruby: '#ff6470',
  java: '#e8926a',
  c: '#9aa5ce',
  cpp: '#9aa5ce',
  csharp: '#b18cff',
  html: '#ff8c69',
  css: '#7aa2f7',
  markdown: '#5f7186',
  yaml: '#5f7186',
  json: '#5f7186',
  shell: '#a6da95',
}

const clamp01 = (t: number) => Math.max(0, Math.min(1, t))

export function nodeColor(node: GraphNode, lens: Lens, maxChurn: number): string {
  switch (lens) {
    case 'ownership':
      // concentration: spread knowledge is green, single-owner is red
      return ramp(GREEN, AMBER, RED, clamp01((node.hhi - 0.25) / 0.7))
    case 'busfactor':
      if (!node.bus_factor) return SLATE
      return node.bus_factor <= 1 ? RED : node.bus_factor === 2 ? AMBER : GREEN
    case 'ai':
      return mix(SLATE, VIOLET, clamp01(node.ai_share))
    case 'activity': {
      const t = maxChurn > 0 ? Math.log1p(node.churn_90d) / Math.log1p(maxChurn) : 0
      return mix(SLATE, CYAN, clamp01(t))
    }
    case 'terrain':
    default:
      if (node.kind === 'module') return '#22344c'
      return LANGUAGE_COLORS[node.language ?? ''] ?? SLATE
  }
}

export const LENS_LEGENDS: Record<Lens, { label: string; stops: string[]; note: string }> = {
  terrain: { label: 'Terrain', stops: ['#22344c', CYAN, GREEN, '#ffd866'], note: 'color = language · size = lines of code' },
  ownership: { label: 'Ownership', stops: [GREEN, AMBER, RED], note: 'green = shared knowledge · red = single owner' },
  busfactor: { label: 'Bus factor', stops: [RED, AMBER, GREEN], note: 'red = bus factor 1 · green = 3+' },
  ai: { label: 'AI share', stops: [SLATE, VIOLET], note: 'violet = maintained by AI agents' },
  activity: { label: 'Activity', stops: [SLATE, CYAN], note: 'bright = high churn, trailing 90 days' },
}
