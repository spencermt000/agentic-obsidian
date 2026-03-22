import { useState, useEffect, useCallback, useRef } from 'react'
import { api } from '../lib/api'
import { useAppStore } from '../stores/appStore'

const PHASE_LABELS = { diverge: 'Diverge', discuss: 'Discuss', converge: 'Converge' }
const PHASE_COLORS = { diverge: '#89b4fa', discuss: '#f9e2af', converge: '#a6e3a1' }

const PROVIDER_OPTIONS = [
  { value: 'anthropic', label: 'Anthropic (Claude)', defaultModel: 'claude-sonnet-4-20250514' },
  { value: 'openai', label: 'OpenAI (GPT)', defaultModel: 'gpt-4o' },
  { value: 'gemini', label: 'Google (Gemini)', defaultModel: 'gemini-2.5-flash' },
  { value: 'ollama', label: 'Ollama (Local)', defaultModel: 'llama3.1' },
]

function NewSessionForm({ onCreated }) {
  const activeBlockId = useAppStore((s) => s.activeBlockId)
  const [task, setTask] = useState('')
  const [useCurrentBlock, setUseCurrentBlock] = useState(true)
  const [agents, setAgents] = useState([
    { name: 'Agent A', provider: '', model: '', api_key: '', persona: '' },
    { name: 'Agent B', provider: '', model: '', api_key: '', persona: '' },
  ])
  const [creating, setCreating] = useState(false)

  const updateAgent = (i, field, value) => {
    const updated = [...agents]
    updated[i] = { ...updated[i], [field]: value }
    setAgents(updated)
  }

  const addAgent = () => {
    setAgents([...agents, { name: `Agent ${String.fromCharCode(65 + agents.length)}`, provider: '', model: '', api_key: '', persona: '' }])
  }

  const removeAgent = (i) => {
    if (agents.length <= 2) return
    setAgents(agents.filter((_, idx) => idx !== i))
  }

  const handleCreate = async () => {
    if (!task.trim()) return
    setCreating(true)
    try {
      const session = await api.createSession({
        target_block_id: useCurrentBlock ? activeBlockId : null,
        task: task.trim(),
        agents: agents.map((a) => ({
          name: a.name,
          provider: a.provider || null,
          model: a.model,
          api_key: a.api_key,
          persona: a.persona,
        })),
      })
      // Auto-run after creation
      await api.runSession(session.id)
      onCreated(session.id)
    } catch (e) {
      console.error(e)
    }
    setCreating(false)
  }

  return (
    <div className="space-y-4">
      <div>
        <label className="block text-xs font-medium mb-1" style={{ color: '#6c7086' }}>Task / Prompt</label>
        <textarea value={task} onChange={(e) => setTask(e.target.value)} rows={3}
          placeholder="What should the agents discuss? e.g., 'Brainstorm improvements to this project plan'"
          className="w-full text-sm px-3 py-2 rounded resize-none"
          style={{ background: '#1e1e2e', color: '#cdd6f4', border: '1px solid #313244', outline: 'none' }} />
      </div>

      {activeBlockId && (
        <label className="flex items-center gap-2 text-sm" style={{ color: '#cdd6f4' }}>
          <input type="checkbox" checked={useCurrentBlock} onChange={(e) => setUseCurrentBlock(e.target.checked)} />
          Focus on currently open note
        </label>
      )}

      <div>
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-medium" style={{ color: '#6c7086' }}>AGENTS</span>
          <button onClick={addAgent} className="text-xs px-2 py-0.5 rounded" style={{ color: '#89b4fa', border: '1px solid #89b4fa40' }}>
            + Add
          </button>
        </div>

        <div className="space-y-3">
          {agents.map((agent, i) => (
            <div key={i} className="rounded-lg p-3 space-y-2" style={{ background: '#1e1e2e', border: '1px solid #313244' }}>
              <div className="flex items-center gap-2">
                <input value={agent.name} onChange={(e) => updateAgent(i, 'name', e.target.value)}
                  className="flex-1 text-sm px-2 py-1 rounded font-medium"
                  style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244' }} />
                {agents.length > 2 && (
                  <button onClick={() => removeAgent(i)} className="text-xs px-1" style={{ color: '#f38ba8' }}>x</button>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <select value={agent.provider} onChange={(e) => updateAgent(i, 'provider', e.target.value)}
                  className="text-xs px-2 py-1 rounded" style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244' }}>
                  <option value="">Default provider</option>
                  {PROVIDER_OPTIONS.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
                </select>
                <input value={agent.model} onChange={(e) => updateAgent(i, 'model', e.target.value)}
                  placeholder="Model (default)" className="text-xs px-2 py-1 rounded"
                  style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244' }} />
              </div>

              <input value={agent.persona} onChange={(e) => updateAgent(i, 'persona', e.target.value)}
                placeholder="Persona (optional, e.g., 'You are a senior engineer focused on scalability')"
                className="w-full text-xs px-2 py-1 rounded"
                style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244' }} />
            </div>
          ))}
        </div>
      </div>

      <button onClick={handleCreate} disabled={creating || !task.trim()}
        className="w-full py-2 rounded text-sm font-medium disabled:opacity-40"
        style={{ background: '#89b4fa', color: '#1e1e2e' }}>
        {creating ? 'Starting session...' : 'Start Roundtable'}
      </button>
    </div>
  )
}

function SessionDetail({ sessionId, onBack }) {
  const [session, setSession] = useState(null)
  const [loading, setLoading] = useState(true)
  const pollRef = useRef(null)

  const fetchSession = useCallback(async () => {
    try {
      const data = await api.getSession(sessionId)
      setSession(data)
      // Stop polling when session is done
      if (data.status === 'completed' || data.status?.startsWith('error')) {
        if (pollRef.current) clearInterval(pollRef.current)
      }
    } catch (e) {
      console.error(e)
    }
    setLoading(false)
  }, [sessionId])

  useEffect(() => {
    fetchSession()
    // Poll every 3 seconds while running
    pollRef.current = setInterval(fetchSession, 3000)
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [fetchSession])

  if (loading) return <p className="text-sm" style={{ color: '#6c7086' }}>Loading...</p>
  if (!session) return <p className="text-sm" style={{ color: '#f38ba8' }}>Session not found</p>

  const isRunning = session.status === 'running'
  const isError = session.status?.startsWith('error')

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="flex items-center gap-2">
        <button onClick={onBack} className="text-xs" style={{ color: '#6c7086' }}>Back</button>
        <span className="text-xs font-medium px-2 py-0.5 rounded"
          style={{
            background: isRunning ? '#f9e2af20' : isError ? '#f38ba820' : '#a6e3a120',
            color: isRunning ? '#f9e2af' : isError ? '#f38ba8' : '#a6e3a1',
          }}>
          {isRunning ? `Running: ${PHASE_LABELS[session.phase] || session.phase}` : session.status}
        </span>
      </div>

      <div className="text-sm" style={{ color: '#cdd6f4' }}>{session.task}</div>

      <div className="flex gap-1">
        {session.agents.map((a, i) => (
          <span key={i} className="text-xs px-2 py-0.5 rounded" style={{ background: '#89b4fa15', color: '#89b4fa' }}>
            {a.name}
          </span>
        ))}
      </div>

      {/* Turns */}
      <div className="space-y-3">
        {(session.turns || []).map((turn) => (
          <div key={turn.id} className="rounded-lg p-3" style={{ background: '#1e1e2e', border: '1px solid #313244' }}>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-xs font-medium" style={{ color: '#cdd6f4' }}>{turn.agent_name}</span>
              <span className="text-xs px-1.5 py-0.5 rounded" style={{
                background: `${PHASE_COLORS[turn.phase] || '#6c7086'}20`,
                color: PHASE_COLORS[turn.phase] || '#6c7086',
              }}>
                {PHASE_LABELS[turn.phase] || turn.phase}
              </span>
            </div>
            <div className="text-sm whitespace-pre-wrap leading-relaxed" style={{ color: '#a6adc8' }}>
              {turn.content}
            </div>
            {turn.tool_calls && turn.tool_calls.length > 0 && (
              <div className="mt-2 pt-2" style={{ borderTop: '1px solid #313244' }}>
                <span className="text-xs" style={{ color: '#6c7086' }}>
                  Tools: {turn.tool_calls.map((t) => t.tool).join(', ')}
                </span>
              </div>
            )}
          </div>
        ))}

        {isRunning && (
          <div className="text-center py-4">
            <span className="text-sm" style={{ color: '#f9e2af' }}>
              Agents are {session.phase === 'diverge' ? 'analyzing independently' : session.phase === 'discuss' ? 'discussing' : 'synthesizing'}...
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

export default function SessionView() {
  const [view, setView] = useState('list') // 'list' | 'new' | session_id
  const [sessions, setSessions] = useState([])

  const fetchSessions = useCallback(async () => {
    try {
      const data = await api.listSessions()
      setSessions(data)
    } catch {}
  }, [])

  useEffect(() => { fetchSessions() }, [fetchSessions])

  return (
    <div className="flex-1 flex flex-col overflow-hidden" style={{ background: '#1e1e2e' }}>
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b" style={{ borderColor: '#313244' }}>
        <h1 className="text-lg font-semibold" style={{ color: '#cdd6f4' }}>
          Agent Roundtable
        </h1>
        {view !== 'new' && (
          <button onClick={() => setView('new')} className="text-sm px-3 py-1 rounded font-medium"
            style={{ background: '#89b4fa', color: '#1e1e2e' }}>
            New Session
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-4">
        {view === 'new' ? (
          <NewSessionForm onCreated={(id) => { setView(id); fetchSessions() }} />
        ) : view === 'list' ? (
          sessions.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full gap-3">
              <p className="text-sm" style={{ color: '#6c7086' }}>No sessions yet</p>
              <button onClick={() => setView('new')} className="text-sm px-3 py-1.5 rounded"
                style={{ color: '#89b4fa', border: '1px solid #89b4fa40' }}>
                Start a Roundtable
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              {sessions.map((s) => (
                <button key={s.id} onClick={() => setView(s.id)}
                  className="w-full text-left p-3 rounded-lg" style={{ background: '#282838', border: '1px solid #313244' }}>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-medium" style={{ color: '#cdd6f4' }}>
                      {s.task.slice(0, 60)}{s.task.length > 60 ? '...' : ''}
                    </span>
                    <span className="text-xs px-1.5 py-0.5 rounded" style={{
                      background: s.status === 'completed' ? '#a6e3a120' : s.status === 'running' ? '#f9e2af20' : '#6c708620',
                      color: s.status === 'completed' ? '#a6e3a1' : s.status === 'running' ? '#f9e2af' : '#6c7086',
                    }}>
                      {s.status}
                    </span>
                  </div>
                  <div className="flex gap-1">
                    {(s.agents || []).map((a, i) => (
                      <span key={i} className="text-xs" style={{ color: '#6c7086' }}>{a.name}{i < s.agents.length - 1 ? ', ' : ''}</span>
                    ))}
                  </div>
                </button>
              ))}
            </div>
          )
        ) : (
          <SessionDetail sessionId={view} onBack={() => { setView('list'); fetchSessions() }} />
        )}
      </div>
    </div>
  )
}
