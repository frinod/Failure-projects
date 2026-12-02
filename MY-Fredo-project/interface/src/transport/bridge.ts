import type { OutboundMessage } from './protocol'

const WS_URL = 'ws://127.0.0.1:8787/ws'
const RECONNECT_DELAY_MS = 2000
const PING_INTERVAL_MS = 15000

type MessageHandler = (msg: OutboundMessage) => void
type StatusHandler = (connected: boolean) => void

class Bridge {
  private ws: WebSocket | null = null
  private messageHandler: MessageHandler | null = null
  private statusHandler: StatusHandler | null = null
  private pingTimer: ReturnType<typeof setInterval> | null = null
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private stopped = false

  connect(onMessage: MessageHandler, onStatus: StatusHandler) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) return
    this.messageHandler = onMessage
    this.statusHandler = onStatus
    this.stopped = false
    this._open()
  }

  private _open() {
    if (this.stopped) return
    this.ws = new WebSocket(WS_URL)

    this.ws.onopen = () => {
      this.statusHandler?.(true)
      this.pingTimer = setInterval(() => {
        this.ws?.readyState === WebSocket.OPEN &&
          this.ws.send(JSON.stringify({ type: 'ping' }))
      }, PING_INTERVAL_MS)
    }

    this.ws.onmessage = (e) => {
      try {
        const msg: OutboundMessage = JSON.parse(e.data)
        this.messageHandler?.(msg)
      } catch {}
    }

    this.ws.onclose = () => {
      this.statusHandler?.(false)
      if (this.pingTimer) clearInterval(this.pingTimer)
      if (!this.stopped) {
        this.reconnectTimer = setTimeout(() => this._open(), RECONNECT_DELAY_MS)
      }
    }

    this.ws.onerror = () => this.ws?.close()
  }

  private _send(payload: object) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload))
    }
  }

  // ---- existing ----

  send(text: string, turnId: string) {
    this._send({ type: 'chat', text, turn_id: turnId })
  }

  cancel() {
    this._send({ type: 'cancel' })
  }

  // ---- Phase 4: audio ----

  sendAudioChunk(base64Data: string, turnId: string) {
    this._send({ type: 'audio_chunk', turn_id: turnId, data: base64Data })
  }

  sendAudioEnd(turnId: string) {
    this._send({ type: 'audio_end', turn_id: turnId })
  }

  // ---- Phase 4: vision ----

  sendVisionQuery(base64Image: string, turnId: string, prompt?: string, mimeType = 'image/jpeg') {
    this._send({
      type: 'vision_query',
      turn_id: turnId,
      data: base64Image,
      metadata: { mime_type: mimeType, prompt: prompt ?? 'What do you see on the screen?' },
    })
  }

  // ---- Phase 4: clipboard ----

  sendClipboard(text: string, turnId: string) {
    this._send({ type: 'clipboard_submit', text, turn_id: turnId })
  }

  disconnect() {
    this.stopped = true
    if (this.pingTimer) clearInterval(this.pingTimer)
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer)
    this.ws?.close()
  }
}

export const bridge = new Bridge()
