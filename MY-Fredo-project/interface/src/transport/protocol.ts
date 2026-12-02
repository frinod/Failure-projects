export type MessageType =
  // Client → Server (existing)
  | 'chat'
  | 'ping'
  | 'cancel'
  // Client → Server (Phase 4)
  | 'audio_chunk'
  | 'audio_end'
  | 'vision_query'
  | 'clipboard_submit'
  // Server → Client (existing)
  | 'chunk'
  | 'response'
  | 'phase'
  | 'error'
  | 'pong'
  // Server → Client (Phase 4)
  | 'transcription_partial'
  | 'transcription_final'
  | 'perception_result'

export interface InboundMessage {
  type: MessageType
  text?: string
  turn_id?: string
  data?: string           // base64 payload
  metadata?: Record<string, unknown>
}

export interface OutboundMessage {
  type: MessageType
  text?: string
  turn_id?: string
  provider?: string
  phase?: string
  error?: string
  metadata?: Record<string, unknown>
}
