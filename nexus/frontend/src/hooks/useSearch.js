import { useState, useCallback } from 'react'
import { api } from '../lib/api'

export function useSearch() {
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)

  const search = useCallback(async (q) => {
    if (!q || q.length < 1) { setResults([]); return }
    setLoading(true)
    try {
      const data = await api.search(q)
      setResults(data)
    } catch (e) {
      console.error('Search failed:', e)
    } finally {
      setLoading(false)
    }
  }, [])

  return { results, loading, search }
}
