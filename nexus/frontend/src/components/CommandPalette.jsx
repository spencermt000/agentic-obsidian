import { useState, useEffect, useRef, useCallback } from 'react'
import { useAppStore } from '../stores/appStore'
import { api } from '../lib/api'

export default function CommandPalette() {
  const { commandPaletteOpen, setCommandPaletteOpen, setActiveBlockId, setView, activeBlockId } = useAppStore()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [selectedIndex, setSelectedIndex] = useState(0)
  const inputRef = useRef(null)

  const commands = [
    { id: 'new', label: 'New note', action: async () => {
      const block = await api.createBlock({ title: 'Untitled' })
      setActiveBlockId(block.id)
      setView('editor')
    }},
    { id: 'folder', label: 'New folder', action: async () => {
      await api.createFolder({ name: 'New Folder' })
    }},
    { id: 'graph', label: 'Graph view', action: () => setView('graph') },
    { id: 'proposals', label: 'Agent queue', action: () => setView('proposals') },
    { id: 'sessions', label: 'Agent roundtable', action: () => setView('sessions') },
    { id: 'summarize', label: 'Summarize current note', action: async () => {
      if (!activeBlockId) return
      try { await api.agentAction({ action: 'summarize', block_id: activeBlockId }) } catch (e) { console.error(e) }
    }},
    { id: 'tag', label: 'Auto-tag current note', action: async () => {
      if (!activeBlockId) return
      try { await api.agentAction({ action: 'tag', block_id: activeBlockId }) } catch (e) { console.error(e) }
    }},
    { id: 'topic_index', label: 'Generate topic index', action: async () => {
      try { await api.agentAction({ action: 'topic_index' }) } catch (e) { console.error(e) }
    }},
    { id: 'embed_all', label: 'Rebuild embeddings', action: async () => {
      try {
        const res = await fetch('/api/embeddings/embed-all', { method: 'POST' })
        const data = await res.json()
        console.log(`Embedded ${data.embedded} blocks`)
      } catch (e) { console.error(e) }
    }},
  ]

  useEffect(() => {
    if (!commandPaletteOpen) return
    setQuery('')
    setResults(commands)
    setSelectedIndex(0)
    setTimeout(() => inputRef.current?.focus(), 50)
  }, [commandPaletteOpen])

  useEffect(() => {
    if (!query) {
      setResults(commands)
      return
    }
    const q = query.toLowerCase()
    const filtered = commands.filter((c) => c.label.toLowerCase().includes(q))

    // Also search blocks
    api.searchTitles(query).then((blocks) => {
      const blockResults = blocks.map((b) => ({
        id: b.id,
        label: `Open: ${b.title}`,
        action: () => { setActiveBlockId(b.id); setView('editor') },
      }))
      setResults([...filtered, ...blockResults])
    }).catch(() => setResults(filtered))
    setSelectedIndex(0)
  }, [query])

  const execute = useCallback((item) => {
    setCommandPaletteOpen(false)
    item.action()
  }, [setCommandPaletteOpen])

  const handleKeyDown = (e) => {
    if (e.key === 'Escape') setCommandPaletteOpen(false)
    else if (e.key === 'ArrowDown') { e.preventDefault(); setSelectedIndex((i) => Math.min(i + 1, results.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setSelectedIndex((i) => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter' && results[selectedIndex]) { e.preventDefault(); execute(results[selectedIndex]) }
  }

  // Global keyboard shortcut
  useEffect(() => {
    const handler = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        setCommandPaletteOpen(!commandPaletteOpen)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [commandPaletteOpen, setCommandPaletteOpen])

  if (!commandPaletteOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[20vh]" onClick={() => setCommandPaletteOpen(false)}>
      <div className="fixed inset-0 bg-black/50" />
      <div className="relative bg-surface border border-border rounded-xl shadow-2xl w-[480px] overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <input
          ref={inputRef}
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          className="w-full bg-transparent px-4 py-3 text-sm text-text placeholder-muted focus:outline-none border-b border-border"
          placeholder="Type a command or search..."
        />
        <div className="max-h-64 overflow-y-auto p-1">
          {results.map((r, i) => (
            <button
              key={r.id}
              onClick={() => execute(r)}
              className={`w-full text-left px-3 py-2 text-sm rounded ${
                i === selectedIndex ? 'bg-overlay text-accent' : 'text-text hover:bg-overlay'
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
