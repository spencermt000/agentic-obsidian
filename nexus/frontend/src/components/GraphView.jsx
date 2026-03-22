import { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import { useGraph } from '../hooks/useGraph'
import { useAppStore } from '../stores/appStore'

const TYPE_COLORS = {
  note: '#0066ff',
  canvas: '#ff6600',
}

export default function GraphView() {
  const svgRef = useRef(null)
  const { graph, loading } = useGraph()
  const { setActiveBlockId, setView } = useAppStore()

  useEffect(() => {
    if (loading || !svgRef.current || graph.nodes.length === 0) return

    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()

    const width = svgRef.current.clientWidth
    const height = svgRef.current.clientHeight

    const g = svg.append('g')

    // Zoom
    svg.call(
      d3.zoom().scaleExtent([0.1, 4]).on('zoom', (e) => g.attr('transform', e.transform))
    )

    const simulation = d3.forceSimulation(graph.nodes)
      .force('link', d3.forceLink(graph.edges).id((d) => d.id).distance(80))
      .force('charge', d3.forceManyBody().strength(-200))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide().radius(30))

    const link = g.append('g')
      .selectAll('line')
      .data(graph.edges)
      .join('line')
      .attr('stroke', '#333333')
      .attr('stroke-width', 1)

    const node = g.append('g')
      .selectAll('g')
      .data(graph.nodes)
      .join('g')
      .call(d3.drag()
        .on('start', (e, d) => { if (!e.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y })
        .on('drag', (e, d) => { d.fx = e.x; d.fy = e.y })
        .on('end', (e, d) => { if (!e.active) simulation.alphaTarget(0); d.fx = null; d.fy = null })
      )

    node.append('circle')
      .attr('r', (d) => 5 + Math.min(d.connections * 2, 15))
      .attr('fill', (d) => TYPE_COLORS[d.type] || '#0066ff')
      .attr('stroke', '#0a0a0a')
      .attr('stroke-width', 2)
      .attr('cursor', 'pointer')
      .on('click', (e, d) => {
        setActiveBlockId(d.id)
        setView('editor')
      })

    node.append('text')
      .text((d) => d.title || 'Untitled')
      .attr('x', 0)
      .attr('y', (d) => -(8 + Math.min(d.connections * 2, 15)))
      .attr('text-anchor', 'middle')
      .attr('fill', '#f0f0f0')
      .attr('font-size', '11px')
      .attr('font-family', 'Inter, sans-serif')
      .attr('pointer-events', 'none')

    simulation.on('tick', () => {
      link
        .attr('x1', (d) => d.source.x)
        .attr('y1', (d) => d.source.y)
        .attr('x2', (d) => d.target.x)
        .attr('y2', (d) => d.target.y)
      node.attr('transform', (d) => `translate(${d.x},${d.y})`)
    })

    return () => simulation.stop()
  }, [graph, loading, setActiveBlockId, setView])

  if (loading) {
    return <div className="flex-1 flex items-center justify-center text-muted">Loading graph...</div>
  }

  if (graph.nodes.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center text-muted">
        <p>No notes yet. Create some to see the graph.</p>
      </div>
    )
  }

  return (
    <div className="flex-1 relative">
      <div className="absolute top-3 left-3 z-10 bg-surface/80 backdrop-blur rounded px-3 py-1.5 text-xs text-muted border border-border">
        {graph.nodes.length} nodes &middot; {graph.edges.length} edges
      </div>
      <svg ref={svgRef} className="w-full h-full" />
    </div>
  )
}
