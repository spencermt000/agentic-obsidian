import { useState, useEffect } from 'react'
import { api } from '../lib/api'
import { useAppStore } from '../stores/appStore'
import ChatPanel from './ChatPanel'

function AnnotationsTab({ activeBlockId }) {
  const [metadata, setMetadata] = useState([])
  const [summaryZoom, setSummaryZoom] = useState('oneliner')

  useEffect(() => {
    if (!activeBlockId) { setMetadata([]); return }
    api.getMetadata(activeBlockId).then(setMetadata).catch(console.error)
  }, [activeBlockId])

  const agentMeta = metadata.filter((m) => m.key.startsWith('agent:'))
  const summaries = {}
  const tags = []
  let importance = null
  let lastAnalyzed = null
  const otherMeta = []

  for (const m of agentMeta) {
    if (m.key === 'agent:summary:oneliner') summaries.oneliner = m.value
    else if (m.key === 'agent:summary:paragraph') summaries.paragraph = m.value
    else if (m.key === 'agent:summary:full') summaries.full = m.value
    else if (m.key === 'agent:tags') {
      try { tags.push(...JSON.parse(m.value)) } catch {}
    }
    else if (m.key === 'agent:importance') importance = parseFloat(m.value)
    else if (m.key === 'agent:last_analyzed') lastAnalyzed = m.value
    else otherMeta.push(m)
  }

  if (agentMeta.length === 0) {
    return <p className="text-xs text-muted px-1">No agent annotations yet</p>
  }

  const zoomLevels = ['oneliner', 'paragraph', 'full'].filter((z) => summaries[z])

  return (
    <div className="space-y-3">
      {/* Summaries */}
      {zoomLevels.length > 0 && (
        <div>
          <div className="flex items-center gap-1 mb-1">
            <span className="text-xs font-medium text-muted uppercase">Summary</span>
            <div className="flex gap-1 ml-auto">
              {zoomLevels.map((z) => (
                <button
                  key={z}
                  onClick={() => setSummaryZoom(z)}
                  className={`text-xs px-1.5 py-0.5 rounded ${
                    summaryZoom === z ? 'bg-accent/20 text-accent' : 'text-muted hover:text-text'
                  }`}
                >
                  {z === 'oneliner' ? 'S' : z === 'paragraph' ? 'M' : 'L'}
                </button>
              ))}
            </div>
          </div>
          <p className="text-sm text-text leading-relaxed">
            {summaries[summaryZoom] || summaries[zoomLevels[0]]}
          </p>
        </div>
      )}

      {/* Tags */}
      {tags.length > 0 && (
        <div>
          <span className="text-xs font-medium text-muted uppercase block mb-1">Tags</span>
          <div className="flex flex-wrap gap-1">
            {tags.map((tag) => (
              <span key={tag} className="text-xs px-2 py-0.5 rounded-full bg-accent/15 text-accent">
                {tag}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Importance */}
      {importance !== null && (
        <div>
          <span className="text-xs font-medium text-muted uppercase block mb-1">Importance</span>
          <div className="flex items-center gap-2">
            <div className="flex-1 h-1.5 rounded-full bg-base overflow-hidden">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${importance * 100}%`,
                  background: importance > 0.7 ? '#a6e3a1' : importance > 0.4 ? '#f9e2af' : '#6c7086',
                }}
              />
            </div>
            <span className="text-xs text-muted">{(importance * 100).toFixed(0)}%</span>
          </div>
        </div>
      )}

      {/* Last analyzed */}
      {lastAnalyzed && (
        <div className="text-xs text-muted">
          Last analyzed: {new Date(lastAnalyzed).toLocaleString()}
        </div>
      )}

      {/* Other agent metadata */}
      {otherMeta.length > 0 && (
        <div>
          <span className="text-xs font-medium text-muted uppercase block mb-1">Other</span>
          {otherMeta.map((m) => (
            <div key={m.key} className="text-xs text-muted">
              <span className="text-accent">{m.key.replace('agent:', '')}</span>: {m.value}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function BacklinksPanel() {
  const { activeBlockId, setActiveBlockId } = useAppStore()
  const [backlinks, setBacklinks] = useState([])
  const [tab, setTab] = useState('backlinks')

  useEffect(() => {
    if (!activeBlockId) { setBacklinks([]); return }
    api.getBacklinks(activeBlockId).then(setBacklinks).catch(console.error)
  }, [activeBlockId])

  return (
    <div className="w-70 bg-surface border-l border-border flex flex-col overflow-hidden">
      {/* Tab bar */}
      <div className="flex border-b border-border">
        {['backlinks', 'annotations', 'chat'].map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 px-2 py-3 text-xs font-medium uppercase tracking-wider ${
              tab === t ? 'text-accent border-b-2 border-accent' : 'text-muted hover:text-text'
            }`}
          >
            {t === 'chat' ? 'Chat' : t === 'backlinks' ? 'Links' : 'AI'}
          </button>
        ))}
      </div>

      {tab === 'chat' ? (
        <ChatPanel />
      ) : (
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {tab === 'backlinks' ? (
            !activeBlockId ? (
              <p className="text-xs text-muted px-1">Select a note</p>
            ) : backlinks.length === 0 ? (
              <p className="text-xs text-muted px-1">No backlinks yet</p>
            ) : (
              backlinks.map((b) => (
                <button
                  key={b.id}
                  onClick={() => setActiveBlockId(b.id)}
                  className="w-full text-left p-2 rounded hover:bg-overlay group"
                >
                  <span className="text-sm text-accent group-hover:underline">{b.title || 'Untitled'}</span>
                  <span className="block text-xs text-muted mt-0.5 truncate">
                    {b.content?.slice(0, 80) || 'Empty note'}
                  </span>
                </button>
              ))
            )
          ) : (
            activeBlockId ? (
              <AnnotationsTab activeBlockId={activeBlockId} />
            ) : (
              <p className="text-xs text-muted px-1">Select a note</p>
            )
          )}
        </div>
      )}
    </div>
  )
}
