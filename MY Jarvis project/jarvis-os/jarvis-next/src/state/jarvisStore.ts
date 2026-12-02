import { create } from 'zustand'
import type {
  JarvisPhase,
  JarvisResponse,
  VoiceState,
  ConnectionStatus,
  MarketSession,
  ActivePanel,
  PanelType,
} from '@/types/jarvis'

export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000'
export const WS_URL  = API_URL.replace('http', 'ws')

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: number
  response?: JarvisResponse   // structured response when available
}

interface JarvisStore {
  // ── Runtime phase ─────────────────────────────────────────
  phase: JarvisPhase
  setPhase: (phase: JarvisPhase) => void

  // ── Connection ────────────────────────────────────────────
  connectionStatus: ConnectionStatus
  setConnectionStatus: (s: ConnectionStatus) => void

  // ── Market session ────────────────────────────────────────
  marketSession: MarketSession
  setMarketSession: (s: MarketSession) => void

  // ── Voice ─────────────────────────────────────────────────
  voiceState: VoiceState
  setVoiceState: (s: Partial<VoiceState>) => void
  lastJarvisUtterance: string
  setLastJarvisUtterance: (t: string) => void

  // ── Conversation ──────────────────────────────────────────
  messages: Message[]
  addUserMessage: (content: string) => string   // returns id
  addAssistantMessage: (id: string, content: string, response?: JarvisResponse) => void
  appendToken: (id: string, token: string) => void
  clearMessages: () => void

  // ── Active tool ───────────────────────────────────────────
  activeToolName: string | null
  setActiveToolName: (name: string | null) => void

  // ── LLM info ──────────────────────────────────────────────
  llmProvider: string
  llmModel: string
  llmStatus: 'connected' | 'disconnected' | 'loading'
  availableProviders: string[]
  setLLMInfo: (info: { provider?: string; model?: string; status?: 'connected' | 'disconnected' | 'loading'; available?: string[] }) => void

  // ── Panels ────────────────────────────────────────────────
  activePanels: ActivePanel[]
  openPanel: (type: PanelType, title: string, data: unknown, priority?: 'primary' | 'secondary') => void
  closePanel: (id: string) => void
  clearPanels: () => void

  // ── Selected symbol (context for market tools) ────────────
  selectedSymbol: string | null
  setSelectedSymbol: (symbol: string | null) => void

  // ── System stats ──────────────────────────────────────────
  systemStats: { cpu: number; memory: number; uptime: string; toolsLoaded: number }
  setSystemStats: (s: Partial<JarvisStore['systemStats']>) => void

  // ── Backend polling ───────────────────────────────────────
  fetchStatus: () => Promise<void>
  startPolling: () => () => void

  // ── Send message (WebSocket → HTTP fallback) ──────────────
  sendMessage: (content: string, opts?: {
    toolContext?: string
    intent?: string
    symbols?: string[]
  }) => Promise<void>
}

export const useJarvisStore = create<JarvisStore>((set, get) => ({
  phase: 'offline',
  setPhase: (phase) => set({ phase }),

  connectionStatus: 'offline',
  setConnectionStatus: (connectionStatus) => set({ connectionStatus }),

  marketSession: {
    status: 'unknown',
    label: 'Checking...',
    opensInMs: null,
    closesInMs: null,
    lastChecked: 0,
  },
  setMarketSession: (marketSession) => set({ marketSession }),

  voiceState: {
    phase: 'idle',
    transcript: '',
    interim: '',
    micAvailable: false,
    vadLevel: 0,
  },
  setVoiceState: (s) => set((prev) => ({ voiceState: { ...prev.voiceState, ...s } })),
  lastJarvisUtterance: '',
  setLastJarvisUtterance: (lastJarvisUtterance) => set({ lastJarvisUtterance }),

  messages: [],
  addUserMessage: (content) => {
    const id = crypto.randomUUID()
    set((s) => ({
      messages: [...s.messages, { id, role: 'user', content, timestamp: Date.now() }],
    }))
    return id
  },
  addAssistantMessage: (id, content, response) => {
    set((s) => {
      const msgs = [...s.messages]
      const idx = msgs.findIndex((m) => m.id === id)
      const msg: Message = { id, role: 'assistant', content, timestamp: Date.now(), response }
      if (idx !== -1) msgs[idx] = msg
      else msgs.push(msg)
      return { messages: msgs }
    })
  },
  appendToken: (id, token) => {
    set((s) => {
      const msgs = [...s.messages]
      const idx = msgs.findIndex((m) => m.id === id)
      if (idx !== -1) {
        msgs[idx] = { ...msgs[idx], content: msgs[idx].content + token }
        return { messages: msgs }
      }
      // First token — create the message
      msgs.push({ id, role: 'assistant', content: token, timestamp: Date.now() })
      return { messages: msgs }
    })
  },
  clearMessages: () => set({ messages: [] }),

  activeToolName: null,
  setActiveToolName: (activeToolName) => set({ activeToolName }),

  llmProvider: '—',
  llmModel: '—',
  llmStatus: 'disconnected',
  availableProviders: [],
  setLLMInfo: (info) => set((s) => ({
    llmProvider: info.provider ?? s.llmProvider,
    llmModel: info.model ?? s.llmModel,
    llmStatus: info.status ?? s.llmStatus,
    availableProviders: info.available ?? s.availableProviders,
  })),

  activePanels: [],
  openPanel: (type, title, data, priority = 'primary') => {
    const panel: ActivePanel = {
      id: crypto.randomUUID(),
      type,
      title,
      data,
      priority,
      openedAt: Date.now(),
    }
    set((s) => ({
      // Max 3 panels — drop oldest secondary first, then oldest primary
      activePanels: [...s.activePanels, panel].slice(-3),
    }))
  },
  closePanel: (id) => set((s) => ({ activePanels: s.activePanels.filter((p) => p.id !== id) })),
  clearPanels: () => set({ activePanels: [] }),

  selectedSymbol: null,
  setSelectedSymbol: (selectedSymbol) => set({ selectedSymbol }),

  systemStats: { cpu: 0, memory: 0, uptime: '0s', toolsLoaded: 0 },
  setSystemStats: (s) => set((prev) => ({ systemStats: { ...prev.systemStats, ...s } })),

  fetchStatus: async () => {
    try {
      const res = await fetch(`${API_URL}/api/status`)
      const data = await res.json()
      get().setConnectionStatus('connected')
      get().setLLMInfo({
        provider: data.llm_provider || '—',
        status: data.llm_provider && data.llm_provider !== 'none (fallback mode)'
          ? 'connected' : 'disconnected',
        available: data.llm_providers_available || [],
      })
      const state = data.state || {}
      const uptime = state.session_duration
        ? `${Math.floor(state.session_duration / 60)}m ${Math.floor(state.session_duration % 60)}s`
        : '0s'
      get().setSystemStats({
        memory: data.memory?.total || 0,
        toolsLoaded: data.tools || 0,
        uptime,
      })
    } catch {
      get().setConnectionStatus('offline')
    }
  },

  startPolling: () => {
    get().fetchStatus()
    const id = setInterval(() => get().fetchStatus(), 30000)
    return () => clearInterval(id)
  },

  sendMessage: async (content, opts) => {
    const assistantId = crypto.randomUUID()
    get().addUserMessage(content)
    set({ phase: 'thinking' })

    const payload: Record<string, unknown> = {
      message: content,
      user_id: 'default',
      selected_stock: get().selectedSymbol,
    }
    if (opts?.toolContext) payload.tool_context = opts.toolContext
    if (opts?.intent)      payload.intent = opts.intent
    if (opts?.symbols?.length) payload.symbols = opts.symbols

    // WebSocket streaming
    try {
      const ws = new WebSocket(`${WS_URL}/api/ws/chat`)
      let fullContent = ''
      let settled = false
      const settle = () => { if (!settled) { settled = true } }

      await new Promise<void>((resolve, reject) => {
        ws.onopen = () => ws.send(JSON.stringify(payload))
        ws.onmessage = (event) => {
          const data = JSON.parse(event.data)
          if (data.type === 'token') {
            fullContent += data.content
            get().appendToken(assistantId, data.content)
            if (get().phase === 'thinking') set({ phase: 'speaking' })
          } else if (data.type === 'done') {
            // Backend may return structured response in future
            const structured: JarvisResponse | undefined = data.status?.structured_response
            get().addAssistantMessage(assistantId, fullContent, structured)
            ws.close(); settle(); resolve()
          }
        }
        ws.onerror = () => { ws.close(); reject(new Error('ws_failed')) }
        ws.onclose = () => { settle(); resolve() }
      })

      get().setLastJarvisUtterance(fullContent)
      set({ phase: 'dormant' })
      get().fetchStatus()
      return
    } catch { /* fall through to HTTP */ }

    // HTTP fallback
    try {
      const res = await fetch(`${API_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: content, selected_stock: get().selectedSymbol }),
      })
      const data = await res.json()
      get().addAssistantMessage(assistantId, data.response)
      get().setLastJarvisUtterance(data.response)
      set({ phase: 'dormant' })
      get().fetchStatus()
    } catch {
      get().addAssistantMessage(assistantId, 'Connection error. Backend offline.')
      get().setConnectionStatus('offline')
      set({ phase: 'dormant' })
    }
  },
}))
