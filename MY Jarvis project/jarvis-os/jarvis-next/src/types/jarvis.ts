// ── JARVIS Phase State Machine ────────────────────────────────
export type JarvisPhase =
  | 'offline'    // audio context not yet unlocked
  | 'boot'       // startup sequence playing
  | 'dormant'    // powered, listening for wake word only
  | 'waking'     // wake word detected, spin-up animation
  | 'listening'  // VAD active, capturing speech
  | 'thinking'   // LLM / tool calls in progress
  | 'tooling'    // a market capability tool is executing
  | 'speaking'   // TTS playing response

export const PHASE_COLOR: Record<JarvisPhase, string> = {
  offline:   '#0d4a4a',
  boot:      '#17b3b3',
  dormant:   '#12908f',
  waking:    '#5cf2ef',
  listening: '#00FF99',
  thinking:  '#009DFF',
  tooling:   '#FFC857',
  speaking:  '#33F2FF',
}

// ── Structured Response Contract ─────────────────────────────
// The HUD renders based on response.type — NO keyword scanning.

export interface BaseResponse {
  text: string
  voice?: string        // optional TTS override (shorter than full text)
  metadata?: Record<string, unknown>
}

export interface ConversationResponse extends BaseResponse {
  type: 'conversation'
}

export interface MarketAnalysisResponse extends BaseResponse {
  type: 'market_analysis'
  data?: {
    indices?: { name: string; value: number; change_pct: number }[]
    regime?: string
    session?: string
  }
  actions?: ResponseAction[]
}

export interface StockAnalysisResponse extends BaseResponse {
  type: 'stock_analysis'
  symbol: string
  data?: {
    price?: number
    signal?: 'BUY' | 'SELL' | 'HOLD'
    confidence?: number
    trend?: string
    stop_loss?: number
    target1?: number
    target2?: number
    risk_reward?: number
  }
  actions?: ResponseAction[]
}

export interface ForecastResponse extends BaseResponse {
  type: 'forecast'
  symbol: string
  forecast?: {
    direction: 'UP' | 'DOWN' | 'FLAT'
    confidence: number
    prob_up: number
    prob_down: number
    horizon: string
    estimated_target?: number
  }
  actions?: ResponseAction[]
}

export interface DiscoveryResponse extends BaseResponse {
  type: 'discovery'
  results?: {
    symbol: string
    signal: string
    confidence: number
    grade: string
    reasons: string[]
  }[]
  actions?: ResponseAction[]
}

export interface PortfolioResponse extends BaseResponse {
  type: 'portfolio'
  data?: {
    total_value?: number
    pnl?: number
    pnl_pct?: number
    positions?: { symbol: string; qty: number; pnl: number }[]
  }
  actions?: ResponseAction[]
}

export interface NewsResponse extends BaseResponse {
  type: 'news'
  symbol?: string
  items?: {
    title: string
    source: string
    sentiment: 'positive' | 'negative' | 'neutral'
    published: string
  }[]
}

export interface TradeProposalResponse extends BaseResponse {
  type: 'trade_proposal'
  confirmation_required: true
  proposal: {
    confirmation_id: string
    symbol: string
    trade_type: 'BUY' | 'SELL'
    qty: number
    price: number
    stop_loss: number
    target1: number
    target2: number
    risk_reward: number
    confidence: number
  }
}

export interface SystemStatusResponse extends BaseResponse {
  type: 'system_status'
  data?: {
    llm_provider?: string
    llm_status?: 'connected' | 'degraded' | 'offline'
    market_session?: string
    tools_loaded?: number
    memory_entries?: number
  }
}

export interface ErrorResponse extends BaseResponse {
  type: 'error'
  code?: string
}

export type JarvisResponse =
  | ConversationResponse
  | MarketAnalysisResponse
  | StockAnalysisResponse
  | ForecastResponse
  | DiscoveryResponse
  | PortfolioResponse
  | NewsResponse
  | TradeProposalResponse
  | SystemStatusResponse
  | ErrorResponse

// ── Response Action ───────────────────────────────────────────
export interface ResponseAction {
  id: string
  label: string
  panel?: string    // which panel to open
  nav?: string      // which workspace to navigate to
}

// ── Voice Types ───────────────────────────────────────────────
export type VoicePhase =
  | 'idle'
  | 'dormant_listening'
  | 'wake_detected'
  | 'capturing'
  | 'processing'
  | 'speaking'
  | 'error'

export interface VoiceState {
  phase: VoicePhase
  transcript: string
  interim: string
  micAvailable: boolean
  vadLevel: number      // 0..1 for waveform
  error?: string
}

// ── Connection Status ─────────────────────────────────────────
export type ConnectionStatus =
  | 'connected'
  | 'degraded'
  | 'offline'
  | 'voice_unavailable'
  | 'llm_unavailable'
  | 'data_stale'
  | 'tool_error'

// ── Market Session ────────────────────────────────────────────
export type MarketSessionStatus =
  | 'open' | 'pre_market' | 'post_market'
  | 'closed' | 'holiday' | 'weekend' | 'unknown'

export interface MarketSession {
  status: MarketSessionStatus
  label: string
  opensInMs: number | null
  closesInMs: number | null
  lastChecked: number
}

// ── Panel Types ───────────────────────────────────────────────
export type PanelType =
  | 'forecast'
  | 'stock_analysis'
  | 'market_overview'
  | 'discovery'
  | 'portfolio'
  | 'news'
  | 'trade_proposal'
  | 'system'
  | 'research'

export interface ActivePanel {
  id: string
  type: PanelType
  title: string
  data: unknown
  priority: 'primary' | 'secondary'
  openedAt: number
}
