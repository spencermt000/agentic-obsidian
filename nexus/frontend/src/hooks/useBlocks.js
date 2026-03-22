import { useState, useEffect, useCallback, useRef } from 'react'
import { api } from '../lib/api'

export function useBlocks() {
  const [blocks, setBlocks] = useState([])
  const [loading, setLoading] = useState(true)

  const fetchBlocks = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.listBlocks()
      setBlocks(data)
    } catch (e) {
      console.error('Failed to fetch blocks:', e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchBlocks() }, [fetchBlocks])

  return { blocks, loading, refresh: fetchBlocks }
}

export function useBlock(id) {
  const [block, setBlock] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!id) { setBlock(null); setLoading(false); return }
    setLoading(true)
    api.getBlock(id).then(setBlock).catch(console.error).finally(() => setLoading(false))
  }, [id])

  return { block, loading, setBlock }
}

export function useAutoSave(blockId) {
  const timerRef = useRef(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  const save = useCallback((data) => {
    if (!blockId) return
    if (timerRef.current) clearTimeout(timerRef.current)
    setSaved(false)
    timerRef.current = setTimeout(async () => {
      setSaving(true)
      try {
        await api.updateBlock(blockId, data)
        setSaved(true)
        setTimeout(() => setSaved(false), 1500)
      } catch (e) {
        console.error('Auto-save failed:', e)
      } finally {
        setSaving(false)
      }
    }, 500)
  }, [blockId])

  return { save, saving, saved }
}
