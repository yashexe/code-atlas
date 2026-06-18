import cytoscape, { Core } from 'cytoscape'
import { hierarchy, pack } from 'd3-hierarchy'
import { useEffect, useRef } from 'react'

import { nodeColor } from '../lenses'
import type { GraphNode, GraphPayload, Lens } from '../types'

interface Props {
  payload: GraphPayload
  lens: Lens
  showFlows: boolean
  selectedPath: string | null
  onSelect: (node: GraphNode | null) => void
  onNavigate: (prefix: string) => void
}

const PACK_SIZE = 1100
const LABELED_FILES = 12 // files labeled at rest, by size; the rest appear on zoom/hover
const ZOOM_LABEL_THRESHOLD = 1.4

interface Placed {
  x: number
  y: number
  r: number
}

/** Deterministic territory layout: in-scope nodes circle-packed into one region
 * (big things gravitate to the center), out-of-scope context nodes parked in a
 * dimmed satellite column on the left. Same input → same map, every visit. */
function computePositions(nodes: GraphNode[]): Map<string, Placed> {
  const out = new Map<string, Placed>()
  const byWeight = (a: GraphNode, b: GraphNode) => b.loc - a.loc || a.path.localeCompare(b.path)
  const inScope = nodes.filter((n) => !n.context).sort(byWeight)
  const context = nodes.filter((n) => n.context).sort(byWeight)

  if (inScope.length) {
    const root = hierarchy<{ children?: GraphNode[]; loc?: number; kind?: string }>(
      { children: inScope },
    ).sum((d) => {
      if (!('id' in d)) return 0
      const floor = d.kind === 'module' ? 160 : 30
      return Math.max(d.loc ?? 0, floor)
    })
    const packed = pack<{ children?: GraphNode[] }>().size([PACK_SIZE, PACK_SIZE]).padding(16)(
      root as never,
    )
    for (const child of packed.children ?? []) {
      const data = child.data as unknown as GraphNode
      out.set(data.id, { x: child.x, y: child.y, r: child.r })
    }
  }

  context.forEach((n, i) => {
    const r = Math.min(24, 10 + Math.sqrt(Math.max(n.loc, 1)) * 0.3)
    out.set(n.id, { x: -170, y: 60 + i * 62, r })
  })
  return out
}

function applyHighlight(cy: Core, id: string | null) {
  cy.batch(() => {
    cy.elements().removeClass('lit faded dimedge')
    if (!id) return
    const el = cy.getElementById(id)
    if (!el.length) return
    const hood = el.closedNeighborhood()
    cy.nodes().not(hood.nodes()).addClass('faded')
    cy.edges().addClass('dimedge')
    el.connectedEdges().removeClass('dimedge').addClass('lit')
    hood.nodes().addClass('lit')
  })
}

export default function AtlasMap({
  payload,
  lens,
  showFlows,
  selectedPath,
  onSelect,
  onNavigate,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const cyRef = useRef<Core | null>(null)
  const onSelectRef = useRef(onSelect)
  const onNavigateRef = useRef(onNavigate)
  onSelectRef.current = onSelect
  onNavigateRef.current = onNavigate

  useEffect(() => {
    const cy = cytoscape({
      container: containerRef.current,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            'background-color': 'data(color)',
            'background-opacity': 0.95,
            width: 'data(size)',
            height: 'data(size)',
            shape: 'ellipse',
            label: 'data(label)',
            color: '#92a7bd',
            'font-family': '"Spline Sans Mono", monospace',
            'font-size': 10,
            'text-valign': 'bottom',
            'text-margin-y': 6,
            'text-wrap': 'ellipsis',
            'text-max-width': '130',
            'text-opacity': 0,
            'min-zoomed-font-size': 7,
            'border-width': 1,
            'border-color': 'rgba(180, 210, 240, 0.22)',
            'transition-property': 'background-color, opacity',
            'transition-duration': 180,
          } as any,
        },
        {
          // module = territory: translucent landmass with a drawn border and a
          // big centered name, sized to its area — like a region on a chart
          selector: 'node[kind = "module"]',
          style: {
            'background-opacity': 0.13,
            'border-width': 1.5,
            'border-style': 'dashed',
            'border-color': 'data(color)',
            'font-size': 'data(fontSize)',
            'text-valign': 'center',
            'text-margin-y': 0,
            'text-max-width': 'data(size)',
            color: '#c3d2e2',
            'text-outline-width': 2,
            'text-outline-color': '#0a101b',
            'text-outline-opacity': 0.85,
          } as any,
        },
        {
          selector: 'node[?showLabel], node.zoomlbl, node.hov, node.lit, node:selected',
          style: { 'text-opacity': 1 } as any,
        },
        {
          selector: 'node[?dim]',
          style: { opacity: 0.3 },
        },
        {
          selector: 'node[?risky]',
          style: {
            'outline-width': 3,
            'outline-color': 'rgba(255, 100, 112, 0.55)',
            'outline-offset': 3,
          } as any,
        },
        {
          selector: 'node.faded',
          style: { opacity: 0.25 },
        },
        {
          selector: 'node:selected',
          style: {
            'border-width': 3,
            'border-style': 'solid',
            'border-color': '#ffb454',
            color: '#f2f6fa',
          },
        },
        {
          // edges are ambient by default — the chart shows structure at rest,
          // flows on demand (hover/selection or the flows toggle)
          selector: 'edge',
          style: {
            width: 'data(width)',
            'curve-style': 'straight',
            'line-color': 'rgb(110, 150, 190)',
            'target-arrow-color': 'rgb(110, 150, 190)',
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.6,
            opacity: 0.07,
          },
        },
        {
          selector: 'edge.flowson',
          style: { opacity: 0.4 },
        },
        {
          selector: 'edge.dimedge',
          style: { opacity: 0.03 },
        },
        {
          selector: 'edge.lit',
          style: {
            opacity: 0.85,
            'line-color': '#53c2ff',
            'target-arrow-color': '#53c2ff',
            width: 'data(litWidth)',
          } as any,
        },
      ],
    })

    cy.on('tap', 'node', (evt) => onSelectRef.current(evt.target.data('node')))
    cy.on('tap', (evt) => {
      if (evt.target === cy) onSelectRef.current(null)
    })
    cy.on('dblclick', 'node', (evt) => {
      const node: GraphNode = evt.target.data('node')
      if (node.kind === 'module') onNavigateRef.current(node.path)
    })
    cy.on('mouseover', 'node', (evt) => evt.target.addClass('hov'))
    cy.on('mouseout', 'node', (evt) => evt.target.removeClass('hov'))
    cy.on('zoom', () => {
      const on = cy.zoom() > ZOOM_LABEL_THRESHOLD
      cy.batch(() => cy.nodes().toggleClass('zoomlbl', on))
    })

    cyRef.current = cy
    return () => {
      cy.destroy()
      cyRef.current = null
    }
  }, [])

  // rebuild when the visible slice of the map changes
  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    const positions = computePositions(payload.nodes)
    const maxChurn = Math.max(0, ...payload.nodes.map((n) => n.churn_90d))
    const labelCutoff = [...payload.nodes.filter((n) => n.kind === 'file' && !n.context)]
      .sort((a, b) => b.loc - a.loc)
      .slice(0, LABELED_FILES)
      .map((n) => n.id)

    cy.elements().remove()
    cy.add([
      ...payload.nodes.map((n) => {
        const p = positions.get(n.id) ?? { x: 0, y: 0, r: 14 }
        return {
          group: 'nodes' as const,
          data: {
            id: n.id,
            kind: n.kind,
            label: n.kind === 'module' ? n.label.toUpperCase() : n.label,
            node: n,
            color: nodeColor(n, lens, maxChurn),
            size: p.r * 2,
            fontSize: Math.max(13, Math.min(34, p.r * 0.3)),
            dim: n.context ? 1 : 0,
            // alarm rings only on file nodes — a module-level ring would fire
            // on nearly every territory in a young repo and mean nothing
            risky: n.kind === 'file' && !n.context && n.bus_factor === 1 && n.churn_90d > 0 ? 1 : 0,
            showLabel: n.kind === 'module' || labelCutoff.includes(n.id) ? 1 : 0,
          },
          position: { x: p.x, y: p.y },
        }
      }),
      ...payload.edges.map((e) => ({
        group: 'edges' as const,
        data: {
          id: `${e.source}->${e.target}`,
          source: e.source,
          target: e.target,
          width: Math.min(4, 0.8 + Math.log2(e.weight) * 0.7),
          litWidth: Math.min(5, 1.4 + Math.log2(e.weight) * 0.8),
        },
      })),
    ])
    cy.edges().toggleClass('flowson', showFlows)
    cy.fit(undefined, 50)
  }, [payload])

  // recolor in place when the lens changes
  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    const maxChurn = Math.max(0, ...payload.nodes.map((n) => n.churn_90d))
    cy.batch(() => {
      cy.nodes().forEach((el) => {
        const n: GraphNode = el.data('node')
        el.data('color', nodeColor(n, lens, maxChurn))
      })
    })
  }, [lens])

  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    cy.edges().toggleClass('flowson', showFlows)
  }, [showFlows])

  // reflect selection (map tap, search, or panel links) and light its flows
  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    cy.$(':selected').unselect()
    let found: string | null = null
    if (selectedPath) {
      for (const prefix of ['f:', 'm:']) {
        const el = cy.getElementById(prefix + selectedPath)
        if (el.length) {
          el.select()
          found = prefix + selectedPath
          break
        }
      }
    }
    applyHighlight(cy, found)
  }, [selectedPath, payload])

  return <div className="cy" ref={containerRef} />
}
