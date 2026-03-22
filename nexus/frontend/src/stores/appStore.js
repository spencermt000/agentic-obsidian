import { create } from 'zustand'

export const useAppStore = create((set) => ({
  // Current view: 'editor' | 'graph' | 'proposals'
  view: 'editor',
  setView: (view) => set({ view }),

  // Active block being edited
  activeBlockId: null,
  setActiveBlockId: (id) => set({ activeBlockId: id }),

  // Sidebar visibility
  sidebarOpen: true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),

  // Backlinks panel visibility
  backlinksOpen: true,
  toggleBacklinks: () => set((s) => ({ backlinksOpen: !s.backlinksOpen })),

  // Command palette
  commandPaletteOpen: false,
  setCommandPaletteOpen: (open) => set({ commandPaletteOpen: open }),

  // Pending proposal count (for sidebar badge)
  pendingProposalCount: 0,
  setPendingProposalCount: (count) => set({ pendingProposalCount: count }),
}))
