import { useEffect, useRef } from 'react'
import { bridge } from './transport/bridge'
import { useStore } from './kernel/store'
import type { OutboundMessage } from './transport/protocol'
import { PhaseIndicator } from './interface/PhaseIndicator'
import { Transcript } from './interface/Transcript'
import { InputBar } from './interface/InputBar'
import { createSpeaker } from './perception/tts'
import type { TTSController } from './perception/tts'

// Pending assistant turn id — set on first chunk, cleared on response
let _pendingId: string | null = null
// Active TTS speaker — one per assistant turn, cancelled on barge-in
let _speaker: TTSController | null = null

export default function App() {
  const {
    setPhase, setConnected,
    addUserTurn, startAssistantTurn, appendChunk, finaliseAssistantTurn, setError,
    setPartialTranscript, setTtsActive,
  } = useStore()
  const initialisedRef = useRef(false)

  useEffect(() => {
    if (initialisedRef.current) return
    initialisedRef.current = true

    bridge.connect(
      (msg: OutboundMessage) => {
        console.debug('[app] ws_msg', msg.type, msg.turn_id ?? '', msg.phase ?? '')

        // ---- existing message types ----

        if (msg.type === 'phase' && msg.phase) {
          // Don't let backend DORMANT overwrite frontend 'speaking' phase
          // while TTS is still playing — guard mode depends on this.
          if (msg.phase === 'dormant' && _speaker) return
          setPhase(msg.phase as any)
        }

        if (msg.type === 'chunk' && msg.turn_id && msg.text) {
          if (_pendingId === null) {
            _pendingId = msg.turn_id
            startAssistantTurn(msg.turn_id)
            _speaker?.cancel()
            _speaker = createSpeaker(msg.turn_id)
            setTtsActive(true, msg.turn_id)
            setPhase('speaking')
            console.info('[app] tts_start', { turn_id: msg.turn_id })
          }
          appendChunk(msg.turn_id, msg.text)
          _speaker?.push(msg.text)
        }

        if (msg.type === 'response' && msg.turn_id) {
          if (_pendingId) {
            finaliseAssistantTurn(msg.turn_id, msg.provider ?? undefined)
            _pendingId = null
            _speaker?.end().then(() => {
              console.info('[app] tts_end', { turn_id: msg.turn_id })
              setTtsActive(false, null)
              setPhase('dormant')
              _speaker = null
            })
          }
        }

        if (msg.type === 'error') {
          console.warn('[app] error', msg.error)
          if (_pendingId) {
            setError(_pendingId, msg.error ?? 'Unknown error')
            _pendingId = null
          }
          _speaker?.cancel()
          _speaker = null
          setTtsActive(false, null)
          setPhase('dormant')
        }

        // ---- Phase 4: perception ----

        if (msg.type === 'transcription_partial' && msg.text) {
          setPartialTranscript(msg.text)
        }

        if (msg.type === 'transcription_final' && msg.text && msg.turn_id) {
          console.info('[app] transcription_final', { turn_id: msg.turn_id, text: msg.text })
          setPartialTranscript('')
          addUserTurn(`user-${msg.turn_id}`, msg.text, 'voice')
        }
      },
      (connected) => {
        setConnected(connected)
        if (!connected) setPhase('offline')
      }
    )

    return () => bridge.disconnect()
  }, [])

  const handleSend = (text: string, source: 'text' | 'file' | 'screen' | 'clipboard' = 'text') => {
    const turnId = crypto.randomUUID()
    addUserTurn(turnId, text, source)
    _pendingId = null
    // Cancel any in-progress TTS on barge-in
    if (_speaker) {
      _speaker.cancel()
      _speaker = null
      setTtsActive(false, null)
    }
    bridge.send(text, turnId)
  }

  const handleCancel = () => {
    bridge.cancel()
    _speaker?.cancel()
    _speaker = null
    setTtsActive(false, null)
    if (_pendingId) {
      finaliseAssistantTurn(_pendingId)
      _pendingId = null
    }
  }

  return (
    <div style={{
      height: '100dvh', display: 'flex', flexDirection: 'column',
      background: '#020208', color: '#c0c0e0',
    }}>
      {/* Header */}
      <div style={{
        padding: '12px 20px',
        borderBottom: '1px solid #1a1a3e',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        background: '#050510',
      }}>
        <span style={{
          fontFamily: 'monospace', fontSize: 14, letterSpacing: 3,
          color: '#3b82f6', fontWeight: 'bold',
        }}>
          J.A.R.V.I.S
        </span>
        <PhaseIndicator />
      </div>

      {/* Transcript */}
      <Transcript />

      {/* Input */}
      <InputBar onSend={handleSend} onCancel={handleCancel} />
    </div>
  )
}
