import { useEffect, useRef, useState, useCallback } from 'react'
import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import { useBlock, useAutoSave } from '../hooks/useBlocks'
import { useAppStore } from '../stores/appStore'
import { api } from '../lib/api'

export default function Editor() {
  const { activeBlockId, setActiveBlockId, setView } = useAppStore()
  const { block, loading } = useBlock(activeBlockId)
  const { save, saving, saved } = useAutoSave(activeBlockId)
  const [title, setTitle] = useState('')
  const titleRef = useRef(null)
  const skipNextUpdate = useRef(false)

  const editor = useEditor({
    extensions: [
      StarterKit,
      Placeholder.configure({ placeholder: 'Start writing...' }),
    ],
    content: '',
    onUpdate: ({ editor }) => {
      if (skipNextUpdate.current) {
        skipNextUpdate.current = false
        return
      }
      save({ content: editor.getText() ? editor.getHTML() : '' })
    },
    editorProps: {
      attributes: {
        class: 'prose-editor px-1 py-2',
      },
      handleKeyDown: (view, event) => {
        // Handle [[ for wikilink insertion
        if (event.key === '[') {
          const { state } = view
          const { from } = state.selection
          const textBefore = state.doc.textBetween(Math.max(0, from - 1), from)
          if (textBefore === '[') {
            event.preventDefault()
            showWikilinkPopup(view, from - 1)
            return true
          }
        }
        return false
      },
    },
  })

  const [wikilinkPopup, setWikilinkPopup] = useState(null)
  const [wikilinkQuery, setWikilinkQuery] = useState('')
  const [wikilinkResults, setWikilinkResults] = useState([])
  const [wikilinkSelectedIndex, setWikilinkSelectedIndex] = useState(0)
  const wikilinkInputRef = useRef(null)

  const showWikilinkPopup = useCallback((view, startPos) => {
    const coords = view.coordsAtPos(startPos)
    setWikilinkPopup({ startPos, x: coords.left, y: coords.bottom + 4 })
    setWikilinkQuery('')
    setWikilinkResults([])
    setWikilinkSelectedIndex(0)
    // Remove the first [
    const { state } = view
    const tr = state.tr.delete(startPos, startPos + 1)
    view.dispatch(tr)
  }, [])

  useEffect(() => {
    if (wikilinkPopup && wikilinkInputRef.current) {
      wikilinkInputRef.current.focus()
    }
  }, [wikilinkPopup])

  useEffect(() => {
    if (wikilinkQuery.length > 0) {
      api.searchTitles(wikilinkQuery).then(setWikilinkResults).catch(() => {})
    } else {
      setWikilinkResults([])
    }
    setWikilinkSelectedIndex(0)
  }, [wikilinkQuery])

  const insertWikilink = useCallback((title) => {
    if (!editor || !wikilinkPopup) return
    const { startPos } = wikilinkPopup
    // Insert the wikilink text
    const linkText = `[[${title}]]`
    editor.chain().focus().insertContentAt(startPos, linkText).run()
    setWikilinkPopup(null)
    // Trigger save
    save({ content: editor.getHTML(), title: document.querySelector('.title-input')?.value })
  }, [editor, wikilinkPopup, save])

  const handleWikilinkKeyDown = useCallback((e) => {
    if (e.key === 'Escape') {
      setWikilinkPopup(null)
      editor?.commands.focus()
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const selected = wikilinkResults[wikilinkSelectedIndex]
      insertWikilink(selected ? selected.title : wikilinkQuery)
    } else if (e.key === 'ArrowDown') {
      e.preventDefault()
      setWikilinkSelectedIndex((i) => Math.min(i + 1, wikilinkResults.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setWikilinkSelectedIndex((i) => Math.max(i - 1, 0))
    }
  }, [wikilinkResults, wikilinkSelectedIndex, wikilinkQuery, insertWikilink, editor])

  // Set editor content when block loads
  useEffect(() => {
    if (block && editor) {
      setTitle(block.title)
      skipNextUpdate.current = true
      editor.commands.setContent(block.content || '')
    }
  }, [block?.id, editor])

  const handleTitleChange = (e) => {
    const newTitle = e.target.value
    setTitle(newTitle)
    save({ title: newTitle })
  }

  const handleTitleKeyDown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      editor?.commands.focus()
    }
  }

  if (!activeBlockId) {
    return (
      <div className="flex-1 flex items-center justify-center text-muted">
        <div className="text-center">
          <p className="text-lg mb-2">No note selected</p>
          <p className="text-sm">Select a note from the sidebar or create a new one</p>
        </div>
      </div>
    )
  }

  if (loading) {
    return <div className="flex-1 flex items-center justify-center text-muted">Loading...</div>
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden relative">
      {/* Toolbar */}
      <div className="flex items-center justify-between px-6 py-2 border-b border-border text-xs text-muted">
        <span>Note</span>
        <span>{saving ? 'Saving...' : saved ? 'Saved' : ''}</span>
      </div>

      {/* Title */}
      <div className="px-6 pt-6">
        <input
          ref={titleRef}
          type="text"
          value={title}
          onChange={handleTitleChange}
          onKeyDown={handleTitleKeyDown}
          className="title-input w-full bg-transparent text-3xl font-semibold text-text focus:outline-none font-editor"
          placeholder="Untitled"
        />
      </div>

      {/* Editor */}
      <div className="flex-1 px-6 py-4 overflow-y-auto">
        <EditorContent editor={editor} />
      </div>

      {/* Wikilink popup */}
      {wikilinkPopup && (
        <div
          className="fixed z-50 bg-surface border border-border rounded-lg shadow-xl p-2 min-w-[240px]"
          style={{ left: wikilinkPopup.x, top: wikilinkPopup.y }}
        >
          <input
            ref={wikilinkInputRef}
            type="text"
            value={wikilinkQuery}
            onChange={(e) => setWikilinkQuery(e.target.value)}
            onKeyDown={handleWikilinkKeyDown}
            className="w-full bg-base border border-border rounded px-2 py-1 text-sm text-text placeholder-muted focus:outline-none focus:border-accent"
            placeholder="Link to..."
          />
          {wikilinkResults.length > 0 && (
            <div className="mt-1 max-h-32 overflow-y-auto">
              {wikilinkResults.map((r, i) => (
                <button
                  key={r.id}
                  onClick={() => insertWikilink(r.title)}
                  className={`w-full text-left px-2 py-1 text-sm rounded ${
                    i === wikilinkSelectedIndex ? 'bg-overlay text-accent' : 'text-text hover:bg-overlay'
                  }`}
                >
                  {r.title}
                </button>
              ))}
            </div>
          )}
          {wikilinkQuery && wikilinkResults.length === 0 && (
            <div className="mt-1 px-2 py-1 text-xs text-muted">
              Press Enter to create &quot;{wikilinkQuery}&quot;
            </div>
          )}
        </div>
      )}
    </div>
  )
}
