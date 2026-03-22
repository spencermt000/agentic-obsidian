import { useState, useEffect } from 'react'
import { useBlocks } from '../hooks/useBlocks'
import { useSearch } from '../hooks/useSearch'
import { useAppStore } from '../stores/appStore'
import { api } from '../lib/api'

function FolderTree({ folders, blocks, openBlock, activeBlockId, onRefresh, selectedIds, onToggleSelect }) {
  const [expanded, setExpanded] = useState({})
  const [renamingId, setRenamingId] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const [dragOverId, setDragOverId] = useState(null)

  const toggle = (id) => setExpanded((prev) => ({ ...prev, [id]: !prev[id] }))

  const childFolders = (parentId) => folders.filter((f) => f.parent_id === parentId)
  const folderBlocks = (folderId) => blocks.filter((b) => b.folder_id === folderId)
  const rootBlocks = blocks.filter((b) => !b.folder_id)

  const handleRename = async (folder) => {
    if (renameValue.trim() && renameValue !== folder.name) {
      await api.updateFolder(folder.id, { name: renameValue.trim() })
      onRefresh()
    }
    setRenamingId(null)
  }

  const handleDeleteFolder = async (e, folderId) => {
    e.stopPropagation()
    await api.deleteFolder(folderId)
    onRefresh()
  }

  const handleNoteDragStart = (e, blockId) => {
    // If this block is part of a multi-selection, drag all selected
    if (selectedIds.size > 1 && selectedIds.has(blockId)) {
      e.dataTransfer.setData('text/plain', JSON.stringify([...selectedIds]))
      e.dataTransfer.setData('application/x-nexus-assemble', 'true')
    } else {
      e.dataTransfer.setData('text/plain', blockId)
    }
    e.dataTransfer.effectAllowed = 'move'
  }

  const handleFolderDragOver = (e, folderId) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    setDragOverId(folderId)
  }

  const handleFolderDragLeave = () => {
    setDragOverId(null)
  }

  const handleFolderDrop = async (e, folderId) => {
    e.preventDefault()
    setDragOverId(null)
    const raw = e.dataTransfer.getData('text/plain')
    // Check if it's a multi-select (JSON array)
    try {
      const ids = JSON.parse(raw)
      if (Array.isArray(ids)) {
        for (const id of ids) await api.updateBlock(id, { folder_id: folderId })
        onRefresh()
        return
      }
    } catch {}
    if (raw) {
      await api.updateBlock(raw, { folder_id: folderId })
      onRefresh()
    }
  }

  const handleRootDragOver = (e) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    setDragOverId('root')
  }

  const handleRootDragLeave = () => {
    setDragOverId(null)
  }

  const handleRootDrop = async (e) => {
    e.preventDefault()
    setDragOverId(null)
    const raw = e.dataTransfer.getData('text/plain')
    try {
      const ids = JSON.parse(raw)
      if (Array.isArray(ids)) {
        for (const id of ids) await api.updateBlock(id, { folder_id: '' })
        onRefresh()
        return
      }
    } catch {}
    if (raw) {
      await api.updateBlock(raw, { folder_id: '' })
      onRefresh()
    }
  }

  const handleNoteClick = (e, blockId) => {
    if (e.metaKey || e.ctrlKey) {
      e.preventDefault()
      onToggleSelect(blockId)
    } else {
      openBlock(blockId)
    }
  }

  const noteButton = (b, depth = 0) => {
    const isSelected = selectedIds.has(b.id)
    return (
      <button
        key={b.id}
        draggable
        onDragStart={(e) => handleNoteDragStart(e, b.id)}
        onClick={(e) => handleNoteClick(e, b.id)}
        className={`w-full text-left py-1 text-sm rounded truncate block cursor-grab active:cursor-grabbing ${
          isSelected ? 'bg-accent/20 text-accent' :
          b.id === activeBlockId ? 'bg-overlay text-accent' : 'text-text hover:bg-overlay'
        }`}
        style={{ paddingLeft: depth > 0 ? `${depth * 12 + 20}px` : undefined }}
      >
        {isSelected && <span className="inline-block w-3 text-xs text-accent mr-1">*</span>}
        {b.title || 'Untitled'}
      </button>
    )
  }

  const renderFolder = (folder, depth = 0) => {
    const children = childFolders(folder.id)
    const notes = folderBlocks(folder.id)
    const isExpanded = expanded[folder.id]
    const isRenaming = renamingId === folder.id
    const isDragOver = dragOverId === folder.id

    return (
      <div key={folder.id}>
        <div
          className={`flex items-center gap-1 px-2 py-1 text-sm rounded cursor-pointer group transition-colors ${
            isDragOver ? 'bg-accent/20 border border-accent/50' : 'hover:bg-overlay border border-transparent'
          }`}
          style={{ paddingLeft: `${depth * 12 + 8}px` }}
          onClick={() => toggle(folder.id)}
          onDoubleClick={() => { setRenamingId(folder.id); setRenameValue(folder.name) }}
          onDragOver={(e) => handleFolderDragOver(e, folder.id)}
          onDragLeave={handleFolderDragLeave}
          onDrop={(e) => handleFolderDrop(e, folder.id)}
        >
          <span className="text-muted text-xs w-4">{isExpanded ? 'v' : '>'}</span>
          {isRenaming ? (
            <input
              autoFocus
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              onBlur={() => handleRename(folder)}
              onKeyDown={(e) => { if (e.key === 'Enter') handleRename(folder); if (e.key === 'Escape') setRenamingId(null) }}
              onClick={(e) => e.stopPropagation()}
              className="flex-1 bg-base border border-border rounded px-1 text-xs text-text focus:outline-none focus:border-accent"
            />
          ) : (
            <span className="flex-1 truncate text-text">{folder.name}</span>
          )}
          <button
            onClick={(e) => handleDeleteFolder(e, folder.id)}
            className="opacity-0 group-hover:opacity-100 text-muted hover:text-text text-xs px-1"
          >
            x
          </button>
        </div>
        {isExpanded && (
          <>
            {children.map((child) => renderFolder(child, depth + 1))}
            {notes.map((b) => noteButton(b, depth + 1))}
          </>
        )}
      </div>
    )
  }

  const rootFolders = childFolders(null)

  return (
    <div
      className={`space-y-0.5 ${dragOverId === 'root' ? 'bg-overlay/50 rounded' : ''}`}
      onDragOver={handleRootDragOver}
      onDragLeave={handleRootDragLeave}
      onDrop={handleRootDrop}
    >
      {rootFolders.map((f) => renderFolder(f))}
      {rootBlocks.map((b) => (
        <button
          key={b.id}
          draggable
          onDragStart={(e) => handleNoteDragStart(e, b.id)}
          onClick={(e) => handleNoteClick(e, b.id)}
          className={`w-full text-left px-2 py-1 text-sm rounded truncate cursor-grab active:cursor-grabbing ${
            selectedIds.has(b.id) ? 'bg-accent/20 text-accent' :
            b.id === activeBlockId ? 'bg-overlay text-accent' : 'text-text hover:bg-overlay'
          }`}
        >
          {selectedIds.has(b.id) && <span className="inline-block w-3 text-xs text-accent mr-1">*</span>}
          {b.title || 'Untitled'}
        </button>
      ))}
    </div>
  )
}

export default function Sidebar() {
  const { blocks, loading, refresh } = useBlocks()
  const { results, search } = useSearch()
  const { setActiveBlockId, setView, activeBlockId, pendingProposalCount } = useAppStore()
  const [query, setQuery] = useState('')
  const [folders, setFolders] = useState([])
  const [selectedIds, setSelectedIds] = useState(new Set())
  const [assembling, setAssembling] = useState(false)

  const fetchFolders = async () => {
    try {
      const data = await api.listFolders()
      setFolders(data)
    } catch (e) {
      console.error('Failed to fetch folders:', e)
    }
  }

  useEffect(() => { fetchFolders() }, [])

  const refreshAll = () => { refresh(); fetchFolders() }

  const recentBlocks = blocks.slice(0, 10)

  useEffect(() => {
    if (query) search(query)
  }, [query, search])

  const openBlock = (id) => {
    setSelectedIds(new Set()) // clear selection on normal click
    setActiveBlockId(id)
    setView('editor')
  }

  const toggleSelect = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const handleAssemble = async () => {
    if (selectedIds.size < 2) return
    setAssembling(true)
    try {
      const block = await api.assembleBlocks([...selectedIds])
      refresh()
      setSelectedIds(new Set())
      setActiveBlockId(block.id)
      setView('editor')
    } catch (e) {
      console.error('Assemble failed:', e)
    }
    setAssembling(false)
  }

  const createNote = async () => {
    const block = await api.createBlock({ title: 'Untitled' })
    refresh()
    openBlock(block.id)
  }

  const createFolder = async () => {
    await api.createFolder({ name: 'New Folder' })
    fetchFolders()
  }

  // Handle drop on the assemble zone
  const handleAssembleDrop = async (e) => {
    e.preventDefault()
    const raw = e.dataTransfer.getData('text/plain')
    let ids = []
    try {
      const parsed = JSON.parse(raw)
      if (Array.isArray(parsed)) ids = parsed
    } catch {
      if (raw) ids = [raw]
    }
    // Merge with existing selection
    const allIds = new Set([...selectedIds, ...ids])
    if (allIds.size >= 2) {
      setAssembling(true)
      try {
        const block = await api.assembleBlocks([...allIds])
        refresh()
        setSelectedIds(new Set())
        setActiveBlockId(block.id)
        setView('editor')
      } catch (e) {
        console.error('Assemble failed:', e)
      }
      setAssembling(false)
    }
  }

  return (
    <div className="w-60 h-full bg-surface border-r border-border flex flex-col overflow-hidden">
      {/* Search */}
      <div className="p-3 border-b border-border">
        <input
          type="text"
          placeholder="Search..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="w-full bg-base border border-border rounded px-2.5 py-1.5 text-sm text-text placeholder-muted focus:outline-none focus:border-accent"
        />
        {query && results.length > 0 && (
          <div className="mt-2 space-y-1 max-h-48 overflow-y-auto">
            {results.map((r) => (
              <button
                key={r.id}
                onClick={() => { openBlock(r.id); setQuery('') }}
                className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay truncate text-text"
              >
                {r.title}
                {r.snippet && (
                  <span className="block text-xs text-muted truncate" dangerouslySetInnerHTML={{ __html: r.snippet }} />
                )}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Selection bar — appears when 2+ notes selected */}
      {selectedIds.size >= 2 && (
        <div
          className="p-2 border-b flex items-center gap-2"
          style={{ borderColor: '#313244', background: '#89b4fa10' }}
          onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'copy' }}
          onDrop={handleAssembleDrop}
        >
          <span className="text-xs flex-1" style={{ color: '#89b4fa' }}>
            {selectedIds.size} selected
          </span>
          <button
            onClick={handleAssemble}
            disabled={assembling}
            className="text-xs px-2 py-1 rounded font-medium"
            style={{ background: '#89b4fa', color: '#1e1e2e' }}
          >
            {assembling ? '...' : 'Assemble'}
          </button>
          <button
            onClick={() => setSelectedIds(new Set())}
            className="text-xs px-1 py-0.5"
            style={{ color: '#6c7086' }}
          >
            Clear
          </button>
        </div>
      )}

      {/* Assemble drop zone hint — appears when dragging with 1 selected */}
      {selectedIds.size === 1 && (
        <div
          className="px-3 py-1.5 border-b text-xs"
          style={{ borderColor: '#313244', color: '#6c7086' }}
        >
          Cmd+click more notes to assemble
        </div>
      )}

      {/* Quick actions */}
      <div className="p-3 space-y-1 border-b border-border">
        <button onClick={createNote} className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay text-text flex items-center gap-2">
          <span className="text-accent">+</span> New note
        </button>
        <button onClick={createFolder} className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay text-text flex items-center gap-2">
          <span className="text-accent">+</span> New folder
        </button>
        <button onClick={() => setView('graph')} className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay text-text flex items-center gap-2">
          <span className="text-accent">#</span> Graph view
        </button>
        <button onClick={() => setView('sessions')} className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay text-text flex items-center gap-2">
          <span className="text-accent">%%</span> Roundtable
        </button>
        <button onClick={() => setView('proposals')} className="w-full text-left px-2 py-1 text-sm rounded hover:bg-overlay text-text flex items-center gap-2">
          <span className="text-accent">@</span> Agent Queue
          {pendingProposalCount > 0 && (
            <span className="ml-auto text-xs px-1.5 py-0.5 rounded-full" style={{ background: '#f38ba8', color: '#1e1e2e' }}>
              {pendingProposalCount}
            </span>
          )}
        </button>
      </div>

      {/* Recent */}
      <div className="p-3 border-b border-border flex-shrink-0">
        <h3 className="text-xs font-medium text-muted uppercase tracking-wider mb-2">Recent</h3>
        <div className="space-y-0.5">
          {recentBlocks.map((b) => (
            <button
              key={b.id}
              onClick={(e) => {
                if (e.metaKey || e.ctrlKey) { toggleSelect(b.id) }
                else { openBlock(b.id) }
              }}
              className={`w-full text-left px-2 py-1 text-sm rounded truncate ${
                selectedIds.has(b.id) ? 'bg-accent/20 text-accent' :
                b.id === activeBlockId ? 'bg-overlay text-accent' : 'text-text hover:bg-overlay'
              }`}
            >
              {selectedIds.has(b.id) && <span className="inline-block w-3 text-xs text-accent mr-1">*</span>}
              {b.title || 'Untitled'}
            </button>
          ))}
        </div>
      </div>

      {/* Folder tree */}
      <div className="p-3 flex-1 overflow-y-auto min-h-0">
        <h3 className="text-xs font-medium text-muted uppercase tracking-wider mb-2">Notes</h3>
        <FolderTree
          folders={folders}
          blocks={blocks}
          openBlock={openBlock}
          activeBlockId={activeBlockId}
          onRefresh={refreshAll}
          selectedIds={selectedIds}
          onToggleSelect={toggleSelect}
        />
      </div>
    </div>
  )
}
