import { useEffect } from 'react'
import Sidebar from './components/Sidebar'
import Editor from './components/Editor'
import BacklinksPanel from './components/BacklinksPanel'
import GraphView from './components/GraphView'
import CommandPalette from './components/CommandPalette'
import ProposalQueue from './components/ProposalQueue'
import SessionView from './components/SessionView'
import { useAppStore } from './stores/appStore'
import { api } from './lib/api'

export default function App() {
  const { view, sidebarOpen, backlinksOpen, toggleSidebar, toggleBacklinks, setActiveBlockId, setView, setCommandPaletteOpen, setPendingProposalCount } = useAppStore()

  // Poll for pending proposal count
  useEffect(() => {
    const fetchCount = async () => {
      try {
        const proposals = await api.listProposals({ status: 'pending' })
        setPendingProposalCount(proposals.length)
      } catch {}
    }
    fetchCount()
    const interval = setInterval(fetchCount, 15000)
    return () => clearInterval(interval)
  }, [setPendingProposalCount])

  // Global keyboard shortcuts
  useEffect(() => {
    const handler = (e) => {
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key === 'n') {
        e.preventDefault()
        api.createBlock({ title: 'Untitled' }).then((b) => { setActiveBlockId(b.id); setView('editor') })
      } else if (mod && e.key === 'g') {
        e.preventDefault()
        setView(view === 'graph' ? 'editor' : 'graph')
      } else if (mod && e.key === '[') {
        e.preventDefault()
        toggleSidebar()
      } else if (mod && e.key === ']') {
        e.preventDefault()
        toggleBacklinks()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [view, toggleSidebar, toggleBacklinks, setActiveBlockId, setView, setCommandPaletteOpen])

  const renderCenter = () => {
    switch (view) {
      case 'graph': return <GraphView />
      case 'proposals': return <ProposalQueue />
      case 'sessions': return <SessionView />
      default: return <Editor />
    }
  }

  return (
    <div className="h-screen flex overflow-hidden">
      {sidebarOpen && <Sidebar />}
      {renderCenter()}
      {backlinksOpen && <BacklinksPanel />}
      <CommandPalette />
    </div>
  )
}
