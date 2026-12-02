import { create } from 'zustand'
import type { ClipboardContent } from '../perception/clipboard'

export type Phase =
  | 'offline'
  | 'booting'
  | 'dormant'
  | 'listening'
  | 'thinking'
  | 'executing'
  | 'speaking'

export interface Turn {
  id: string
  role: 'user' | 'assistant'
  content: string
  streaming?: boolean
  provider?: string
  source?: 'text' | 'voice' | 'file' | 'screen' | 'clipboard'
}

interface JarvisState {
  phase: Phase
  connected: boolean
  turns: Turn[]

  // Phase 4 — perception state
  micActive: boolean
  micLevel: number
  partialTranscript: string
  ttsActive: boolean
  ttsTurnId: string | null
  pendingClipboard: ClipboardContent | null

  // Existing actions
  setPhase: (phase: Phase) => void
  setConnected: (connected: boolean) => void
  addUserTurn: (id: string, text: string, source?: Turn['source']) => void
  startAssistantTurn: (id: string) => void
  appendChunk: (id: string, chunk: string) => void
  finaliseAssistantTurn: (id: string, provider?: string) => void
  setError: (id: string, error: string) => void

  // Phase 4 actions
  setMicActive: (active: boolean) => void
  setMicLevel: (level: number) => void
  setPartialTranscript: (text: string) => void
  setTtsActive: (active: boolean, turnId?: string | null) => void
  setPendingClipboard: (content: ClipboardContent | null) => void
}

export const useStore = create<JarvisState>((set) => ({
  phase: 'offline',
  connected: false,
  turns: [],
  micActive: false,
  micLevel: 0,
  partialTranscript: '',
  ttsActive: false,
  ttsTurnId: null,
  pendingClipboard: null,

  setPhase: (phase) => set({ phase }),
  setConnected: (connected) => set({ connected }),

  addUserTurn: (id, text, source = 'text') =>
    set((s) => ({
      turns: [...s.turns, { id, role: 'user', content: text, source }],
    })),

  startAssistantTurn: (id) =>
    set((s) => ({
      turns: [...s.turns, { id, role: 'assistant', content: '', streaming: true }],
    })),

  appendChunk: (id, chunk) =>
    set((s) => ({
      turns: s.turns.map((t) =>
        t.id === id ? { ...t, content: t.content + chunk } : t
      ),
    })),

  finaliseAssistantTurn: (id, provider) =>
    set((s) => ({
      turns: s.turns.map((t) =>
        t.id === id ? { ...t, streaming: false, provider } : t
      ),
    })),

  setError: (id, error) =>
    set((s) => ({
      turns: s.turns.map((t) =>
        t.id === id ? { ...t, content: `⚠ ${error}`, streaming: false } : t
      ),
    })),

  setMicActive: (micActive) => set({ micActive }),
  setMicLevel: (micLevel) => set({ micLevel }),
  setPartialTranscript: (partialTranscript) => set({ partialTranscript }),
  setTtsActive: (ttsActive, ttsTurnId = null) => set({ ttsActive, ttsTurnId }),
  setPendingClipboard: (pendingClipboard) => set({ pendingClipboard }),
}))
