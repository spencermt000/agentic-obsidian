import { useState, useEffect, useCallback } from 'react'
import { api } from '../lib/api'
import { useAppStore } from '../stores/appStore'

const TYPE_LABELS = {
  create_block: 'Create Block',
  update_block: 'Update Block',
  create_edge: 'Create Edge',
}

const TYPE_COLORS = {
  create_block: 'bg-green-500/20 text-green-400',
  update_block: 'bg-blue-500/20 text-blue-400',
  create_edge: 'bg-purple-500/20 text-purple-400',
}

export default function ProposalQueue() {
  const [proposals, setProposals] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('pending')
  const setPendingProposalCount = useAppStore((s) => s.setPendingProposalCount)

  const fetchProposals = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.listProposals({ status: filter })
      setProposals(data)
      if (filter === 'pending') {
        setPendingProposalCount(data.length)
      }
    } catch (e) {
      console.error('Failed to fetch proposals', e)
    }
    setLoading(false)
  }, [filter, setPendingProposalCount])

  useEffect(() => { fetchProposals() }, [fetchProposals])

  const handleApprove = async (id) => {
    await api.approveProposal(id)
    fetchProposals()
  }

  const handleReject = async (id) => {
    await api.rejectProposal(id)
    fetchProposals()
  }

  const handleBulkApprove = async () => {
    const pendingIds = proposals.filter((p) => p.status === 'pending').map((p) => p.id)
    if (pendingIds.length === 0) return
    await api.bulkResolveProposals(pendingIds, 'approve')
    fetchProposals()
  }

  const formatTime = (iso) => {
    if (!iso) return ''
    const d = new Date(iso)
    return d.toLocaleString()
  }

  return (
    <div className="flex-1 flex flex-col overflow-hidden" style={{ background: '#1e1e2e' }}>
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b" style={{ borderColor: '#313244' }}>
        <h1 className="text-lg font-semibold" style={{ color: '#cdd6f4' }}>
          Agent Proposals
        </h1>
        <div className="flex items-center gap-3">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="text-sm px-2 py-1 rounded"
            style={{ background: '#282838', color: '#cdd6f4', border: '1px solid #313244' }}
          >
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
          {filter === 'pending' && proposals.length > 0 && (
            <button
              onClick={handleBulkApprove}
              className="text-sm px-3 py-1 rounded font-medium"
              style={{ background: '#a6e3a1', color: '#1e1e2e' }}
            >
              Approve All ({proposals.length})
            </button>
          )}
        </div>
      </div>

      {/* List */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {loading ? (
          <p className="text-sm" style={{ color: '#6c7086' }}>Loading...</p>
        ) : proposals.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-2">
            <p className="text-sm" style={{ color: '#6c7086' }}>
              No {filter} proposals
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {proposals.map((p) => (
              <div
                key={p.id}
                className="rounded-lg p-4"
                style={{ background: '#282838', border: '1px solid #313244' }}
              >
                {/* Type badge + actor + time */}
                <div className="flex items-center gap-2 mb-2">
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${TYPE_COLORS[p.proposal_type] || 'bg-gray-500/20 text-gray-400'}`}>
                    {TYPE_LABELS[p.proposal_type] || p.proposal_type}
                  </span>
                  <span className="text-xs" style={{ color: '#6c7086' }}>
                    by {p.actor}
                  </span>
                  <span className="text-xs ml-auto" style={{ color: '#6c7086' }}>
                    {formatTime(p.created_at)}
                  </span>
                </div>

                {/* Reason */}
                {p.reason && (
                  <p className="text-sm mb-2" style={{ color: '#cdd6f4' }}>
                    {p.reason}
                  </p>
                )}

                {/* Payload preview */}
                <div className="rounded p-3 mb-3 text-sm font-mono overflow-x-auto"
                     style={{ background: '#1e1e2e', color: '#a6adc8' }}>
                  {p.proposal_type === 'create_block' && (
                    <>
                      <div><span style={{ color: '#89b4fa' }}>title:</span> {p.payload.title}</div>
                      {p.payload.content && (
                        <div className="mt-1"><span style={{ color: '#89b4fa' }}>content:</span> {p.payload.content.slice(0, 200)}{p.payload.content.length > 200 ? '...' : ''}</div>
                      )}
                    </>
                  )}
                  {p.proposal_type === 'update_block' && (
                    <>
                      {p.payload.title && <div><span style={{ color: '#89b4fa' }}>new title:</span> {p.payload.title}</div>}
                      {p.payload.content && (
                        <div className="mt-1"><span style={{ color: '#89b4fa' }}>new content:</span> {p.payload.content.slice(0, 200)}{p.payload.content.length > 200 ? '...' : ''}</div>
                      )}
                      {p.target_block_id && <div className="mt-1"><span style={{ color: '#89b4fa' }}>target:</span> {p.target_block_id}</div>}
                    </>
                  )}
                  {p.proposal_type === 'create_edge' && (
                    <>
                      <div><span style={{ color: '#89b4fa' }}>edge:</span> {p.payload.source_id} → {p.payload.target_id}</div>
                      <div><span style={{ color: '#89b4fa' }}>type:</span> {p.payload.edge_type}</div>
                    </>
                  )}
                </div>

                {/* Actions */}
                {p.status === 'pending' ? (
                  <div className="flex gap-2">
                    <button
                      onClick={() => handleApprove(p.id)}
                      className="text-sm px-3 py-1 rounded font-medium"
                      style={{ background: '#a6e3a1', color: '#1e1e2e' }}
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => handleReject(p.id)}
                      className="text-sm px-3 py-1 rounded font-medium"
                      style={{ background: '#f38ba8', color: '#1e1e2e' }}
                    >
                      Reject
                    </button>
                  </div>
                ) : (
                  <div className="text-xs" style={{ color: '#6c7086' }}>
                    {p.status === 'approved' ? 'Approved' : 'Rejected'} {p.resolved_at ? `at ${formatTime(p.resolved_at)}` : ''}
                    {p.resolved_by ? ` by ${p.resolved_by}` : ''}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
