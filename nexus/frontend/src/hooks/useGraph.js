import { useState, useEffect } from 'react'
import { api } from '../lib/api'

export function useGraph() {
  const [graph, setGraph] = useState({ nodes: [], edges: [] })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getGraph()
      .then(setGraph)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  return { graph, loading }
}
