import { useState, useEffect, useRef, useCallback } from 'react'
import { api } from '../lib/api'
import { useAppStore } from '../stores/appStore'

const PROVIDERS = [
  { value: 'anthropic', label: 'Anthropic (Claude)', needsKey: true, placeholder: 'claude-sonnet-4-20250514' },
  { value: 'openai', label: 'OpenAI (GPT)', needsKey: true, placeholder: 'gpt-4o' },
  { value: 'gemini', label: 'Google (Gemini)', needsKey: true, placeholder: 'gemini-2.5-flash' },
  { value: 'ollama', label: 'Ollama (Local)', needsKey: false, placeholder: 'llama3.1', defaultUrl: 'http://localhost:11434' },
  { value: 'lmstudio', label: 'LM Studio (Local)', needsKey: false, placeholder: '(loaded model)', defaultUrl: 'http://localhost:1234/v1' },
  { value: 'openai_compatible', label: 'OpenAI-Compatible (vLLM, LocalAI, etc.)', needsKey: false, placeholder: '', defaultUrl: 'http://localhost:8080/v1' },
]

function SettingsModal({ onClose }) {
  const [settings, setSettings] = useState({ provider: 'ollama', model: '', api_key: '', base_url: '' })
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    api.getAgentSettings().then((s) => setSettings({
      provider: s.provider || 'ollama',
      model: s.model || '',
      api_key: '',
      base_url: s.base_url || '',
    }))
  }, [])

  const currentProvider = PROVIDERS.find((p) => p.value === settings.provider) || PROVIDERS[3]
  const needsKey = currentProvider.needsKey
  const needsUrl = !needsKey // local providers need a URL

  const handleSave = async () => {
    setSaving(true)
    const data = { provider: settings.provider }
    if (settings.model) data.model = settings.model
    if (settings.api_key) data.api_key = settings.api_key
    if (settings.base_url) data.base_url = settings.base_url
    await api.updateAgentSettings(data)
    setSaving(false)
    onClose()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center" onClick={onClose}>
      <div className="absolute inset-0 bg-black/60" />
      <div className="relative rounded-lg p-6 w-96 space-y-4" style={{ background: '#282838', border: '1px solid #313244' }} onClick={(e) => e.stopPropagation()}>
        <h2 className="text-lg font-semibold" style={{ color: '#cdd6f4' }}>Agent Settings</h2>

        <div>
          <label className="block text-xs font-medium mb-1" style={{ color: '#6c7086' }}>Provider</label>
          <select value={settings.provider} onChange={(e) => setSettings({ ...settings, provider: e.target.value })}
            className="w-full text-sm px-2 py-1.5 rounded" style={{ background: '#1e1e2e', color: '#cdd6f4', border: '1px solid #313244' }}>
            {PROVIDERS.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1" style={{ color: '#6c7086' }}>Model {needsUrl ? '(leave empty to use loaded model)' : '(optional)'}</label>
          <input value={settings.model} onChange={(e) => setSettings({ ...settings, model: e.target.value })}
            placeholder={currentProvider.placeholder}
            className="w-full text-sm px-2 py-1.5 rounded" style={{ background: '#1e1e2e', color: '#cdd6f4', border: '1px solid #313244' }} />
        </div>

        {needsKey && (
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: '#6c7086' }}>API Key</label>
            <input type="password" value={settings.api_key} onChange={(e) => setSettings({ ...settings, api_key: e.target.value })}
              placeholder="sk-..." className="w-full text-sm px-2 py-1.5 rounded" style={{ background: '#1e1e2e', color: '#cdd6f4', border: '1px solid #313244' }} />
          </div>
        )}

        {needsUrl && (
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: '#6c7086' }}>Server URL</label>
            <input value={settings.base_url} onChange={(e) => setSettings({ ...settings, base_url: e.target.value })}
              placeholder={currentProvider.defaultUrl}
              className="w-full text-sm px-2 py-1.5 rounded" style={{ background: '#1e1e2e', color: '#cdd6f4', border: '1px solid #313244' }} />
          </div>
        )}

        <div className="flex gap-2 justify-end pt-2">
          <button onClick={onClose} className="text-sm px-3 py-1.5 rounded" style={{ color: '#6c7086' }}>Cancel</button>
          <button onClick={handleSave} disabled={saving}
            className="text-sm px-3 py-1.5 rounded font-medium" style={{ background: '#89b4fa', color: '#1e1e2e' }}>
            {saving ? 'Saving...' : 'Save'}
          </button>
        </div>
      </div>
    </div>
  )
}

function MessageBubble({ msg }) {
  const isUser = msg.role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${isUser ? '' : ''}`}
        style={{
          background: isUser ? '#89b4fa20' : '#28283800',
          border: isUser ? '1px solid #89b4fa40' : '1px solid #31324400',
          color: '#cdd6f4',
        }}>
        <div className="whitespace-pre-wrap break-words">{msg.content}</div>
        {msg.tool_calls && msg.tool_calls.length > 0 && (
          <div className="mt-2 pt-2" style={{ borderTop: '1px solid #313244' }}>
            <span className="text-xs" style={{ color: '#6c7086' }}>
              Used {msg.tool_calls.length} tool{msg.tool_calls.length > 1 ? 's' : ''}:
              {' '}{msg.tool_calls.map((t) => t.tool).join(', ')}
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

export default function ChatPanel() {
  const activeBlockId = useAppStore((s) => s.activeBlockId)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [showSettings, setShowSettings] = useState(false)
  const [conversations, setConversations] = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [error, setError] = useState('')
  const messagesEndRef = useRef(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(scrollToBottom, [messages])

  const loadConversations = useCallback(async () => {
    try {
      const data = await api.listConversations()
      setConversations(data)
    } catch {}
  }, [])

  useEffect(() => { loadConversations() }, [loadConversations])

  const loadConversation = async (id) => {
    try {
      const data = await api.getConversationMessages(id)
      setConversationId(id)
      setMessages(data.messages.map((m) => ({
        role: m.role,
        content: m.content,
        tool_calls: m.tool_calls,
      })))
      setShowHistory(false)
    } catch (e) {
      console.error(e)
    }
  }

  const newConversation = () => {
    setConversationId(null)
    setMessages([])
    setError('')
    setShowHistory(false)
  }

  const handleSend = async () => {
    if (!input.trim() || loading) return
    const userMsg = input.trim()
    setInput('')
    setError('')
    setMessages((prev) => [...prev, { role: 'user', content: userMsg }])
    setLoading(true)

    try {
      const result = await api.sendChatMessage({
        message: userMsg,
        active_block_id: activeBlockId,
        conversation_id: conversationId,
      })
      setConversationId(result.conversation_id)
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: result.response,
        tool_calls: result.tool_calls_made,
      }])
    } catch (e) {
      const errMsg = e.message || 'Failed to get response'
      setError(errMsg)
      setMessages((prev) => prev.slice(0, -1)) // Remove user message on error
    }
    setLoading(false)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  // Conversation history dropdown
  if (showHistory) {
    return (
      <div className="flex flex-col h-full" style={{ background: '#1e1e2e' }}>
        <div className="flex items-center justify-between px-3 py-2 border-b" style={{ borderColor: '#313244' }}>
          <span className="text-xs font-medium" style={{ color: '#6c7086' }}>CONVERSATIONS</span>
          <div className="flex gap-1">
            <button onClick={newConversation} className="text-xs px-2 py-1 rounded" style={{ color: '#89b4fa' }}>New</button>
            <button onClick={() => setShowHistory(false)} className="text-xs px-2 py-1 rounded" style={{ color: '#6c7086' }}>Back</button>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-center py-4" style={{ color: '#6c7086' }}>No conversations yet</p>
          ) : conversations.map((c) => (
            <button key={c.id} onClick={() => loadConversation(c.id)}
              className={`w-full text-left p-2 rounded text-sm truncate ${c.id === conversationId ? 'text-accent' : ''}`}
              style={{ color: c.id === conversationId ? '#89b4fa' : '#cdd6f4', background: c.id === conversationId ? '#89b4fa15' : 'transparent' }}>
              {c.title || 'Untitled'}
              <span className="block text-xs" style={{ color: '#6c7086' }}>{new Date(c.updated_at).toLocaleDateString()}</span>
            </button>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full" style={{ background: '#1e1e2e' }}>
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b" style={{ borderColor: '#313244' }}>
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium" style={{ color: '#6c7086' }}>CHAT</span>
          {conversationId && (
            <button onClick={newConversation} className="text-xs px-1.5 py-0.5 rounded" style={{ color: '#89b4fa', border: '1px solid #89b4fa40' }}>
              New
            </button>
          )}
        </div>
        <div className="flex gap-1">
          <button onClick={() => { setShowHistory(true); loadConversations() }}
            className="text-xs px-1.5 py-0.5 rounded" style={{ color: '#6c7086' }}>History</button>
          <button onClick={() => setShowSettings(true)}
            className="text-xs px-1.5 py-0.5 rounded" style={{ color: '#6c7086' }}>Settings</button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-2">
            <p className="text-sm" style={{ color: '#6c7086' }}>Ask about your notes</p>
            <p className="text-xs" style={{ color: '#45475a' }}>The agent can search, read, and annotate your knowledge base</p>
          </div>
        ) : (
          messages.map((msg, i) => <MessageBubble key={i} msg={msg} />)
        )}
        {loading && (
          <div className="flex justify-start">
            <div className="rounded-lg px-3 py-2 text-sm" style={{ color: '#6c7086' }}>
              Thinking...
            </div>
          </div>
        )}
        {error && (
          <div className="text-xs px-2 py-1 rounded" style={{ color: '#f38ba8', background: '#f38ba815' }}>
            {error}
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="p-3 border-t" style={{ borderColor: '#313244' }}>
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about your notes..."
            rows={1}
            className="flex-1 text-sm px-3 py-2 rounded resize-none"
            style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244', outline: 'none' }}
          />
          <button onClick={handleSend} disabled={loading || !input.trim()}
            className="px-3 py-2 rounded text-sm font-medium disabled:opacity-40"
            style={{ background: '#89b4fa', color: '#1e1e2e' }}>
            Send
          </button>
        </div>
      </div>

      {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
    </div>
  )
}
