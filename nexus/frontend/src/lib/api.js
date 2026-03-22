const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  })
  if (!res.ok) {
    throw new Error(`API error: ${res.status}`)
  }
  return res.json()
}

export const api = {
  // Blocks
  listBlocks: (params = {}) => {
    const qs = new URLSearchParams(params).toString()
    return request(`/blocks${qs ? '?' + qs : ''}`)
  },
  createBlock: (data) => request('/blocks', { method: 'POST', body: JSON.stringify(data) }),
  getBlock: (id) => request(`/blocks/${id}`),
  updateBlock: (id, data) => request(`/blocks/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteBlock: (id) => request(`/blocks/${id}`, { method: 'DELETE' }),
  getBacklinks: (id) => request(`/blocks/${id}/backlinks`),
  assembleBlocks: (blockIds, title = '') => request('/blocks/assemble', {
    method: 'POST', body: JSON.stringify({ block_ids: blockIds, title })
  }),

  // Search
  search: (q) => request(`/search?q=${encodeURIComponent(q)}`),
  searchTitles: (q) => request(`/search/titles?q=${encodeURIComponent(q)}`),

  // Graph
  getGraph: () => request('/graph'),
  getLocalGraph: (id, depth = 2) => request(`/graph/local/${id}?depth=${depth}`),

  // Folders
  listFolders: () => request('/folders'),
  createFolder: (data) => request('/folders', { method: 'POST', body: JSON.stringify(data) }),
  updateFolder: (id, data) => request(`/folders/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteFolder: (id) => request(`/folders/${id}`, { method: 'DELETE' }),

  // Proposals
  listProposals: (params = {}) => {
    const qs = new URLSearchParams(params).toString()
    return request(`/proposals${qs ? '?' + qs : ''}`)
  },
  approveProposal: (id) => request(`/proposals/${id}/approve`, { method: 'PUT' }),
  rejectProposal: (id) => request(`/proposals/${id}/reject`, { method: 'PUT' }),
  bulkResolveProposals: (ids, action) => request('/proposals/bulk', {
    method: 'POST', body: JSON.stringify({ ids, action })
  }),

  // Metadata
  getMetadata: (blockId) => request(`/blocks/${blockId}/metadata`),

  // Events
  listEvents: (params = {}) => {
    const qs = new URLSearchParams(params).toString()
    return request(`/events${qs ? '?' + qs : ''}`)
  },

  // Agent
  getAgentSettings: () => request('/agent/settings'),
  updateAgentSettings: (data) => request('/agent/settings', { method: 'PUT', body: JSON.stringify(data) }),
  sendChatMessage: (data) => request('/agent/chat', { method: 'POST', body: JSON.stringify(data) }),
  listConversations: () => request('/agent/conversations'),
  getConversationMessages: (id) => request(`/agent/conversations/${id}/messages`),
  deleteConversation: (id) => request(`/agent/conversations/${id}`, { method: 'DELETE' }),
  agentAction: (data) => request('/agent/action', { method: 'POST', body: JSON.stringify(data) }),

  // Sessions (multi-agent)
  listSessions: () => request('/sessions'),
  createSession: (data) => request('/sessions', { method: 'POST', body: JSON.stringify(data) }),
  getSession: (id) => request(`/sessions/${id}`),
  runSession: (id) => request(`/sessions/${id}/run`, { method: 'POST' }),
  deleteSession: (id) => request(`/sessions/${id}`, { method: 'DELETE' }),
}
