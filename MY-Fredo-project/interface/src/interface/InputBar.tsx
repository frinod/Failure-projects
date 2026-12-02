import { useState, useRef, type KeyboardEvent, type ChangeEvent } from 'react'
import { useStore } from '../kernel/store'
import { bridge } from '../transport/bridge'
import { startMic } from '../perception/mic'
import type { MicController } from '../perception/mic'
import { uploadFile, UploadError } from '../perception/upload'
import { captureScreen, ScreenCaptureError } from '../perception/screen'
import { readClipboard, ClipboardError } from '../perception/clipboard'

interface Props {
  onSend: (text: string, source?: 'text' | 'file' | 'screen' | 'clipboard') => void
  onCancel: () => void
}

export function InputBar({ onSend, onCancel }: Props) {
  const [text, setText] = useState('')
  const [uploadStatus, setUploadStatus] = useState<string | null>(null)
  const phase = useStore((s) => s.phase)
  const connected = useStore((s) => s.connected)
  const micActive = useStore((s) => s.micActive)
  const partialTranscript = useStore((s) => s.partialTranscript)
  const pendingClipboard = useStore((s) => s.pendingClipboard)
  const { setMicActive, setMicLevel, setPartialTranscript, setPendingClipboard } = useStore()

  const inputRef = useRef<HTMLInputElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const micRef = useRef<MicController | null>(null)
  // Always-current phase ref so mic callbacks (closures) read live state
  const phaseRef = useRef(phase)
  phaseRef.current = phase

  const isThinking = phase === 'thinking' || phase === 'executing' || phase === 'speaking'
  const canSend = connected && !isThinking && text.trim().length > 0

  const handleSend = () => {
    if (!canSend) return
    onSend(text.trim(), 'text')
    setText('')
  }

  const handleKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend() }
    if (e.key === 'Escape' && isThinking) onCancel()
  }

  // ---- Mic ----
  const toggleMic = async () => {
    if (micActive) {
      micRef.current?.stop()
      micRef.current = null
      setMicActive(false)
      setMicLevel(0)
      setPartialTranscript('')
      return
    }
    try {
      setMicActive(true)
      micRef.current = await startMic({
        onPartialTranscript: (t) => setPartialTranscript(t),
        onFinalTranscript: (_t, _id) => setPartialTranscript(''),
        onSpeechStart: () => {
          // Barge-in: read live phase via ref, not stale closure
          const p = phaseRef.current
          if (p === 'thinking' || p === 'executing' || p === 'speaking') onCancel()
        },
        onError: (msg) => {
          setMicActive(false)
          micRef.current = null
          setUploadStatus(`Mic: ${msg}`)
          setTimeout(() => setUploadStatus(null), 4000)
        },
        onLevel: (level) => setMicLevel(level),
        // Read live phase via ref so guard activates correctly after mic starts
        isGuarded: () => phaseRef.current === 'speaking',
      })
    } catch {
      setMicActive(false)
    }
  }

  // ---- File upload ----
  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''
    setUploadStatus(`Reading ${file.name}…`)
    try {
      const result = await uploadFile(file)
      setUploadStatus(null)
      onSend(`[File: ${result.filename}]\n${result.text}`, 'file')
    } catch (err) {
      const msg = err instanceof UploadError ? err.message : 'Upload failed'
      setUploadStatus(msg)
      setTimeout(() => setUploadStatus(null), 5000)
    }
  }

  // ---- Screen capture ----
  const handleScreen = async () => {
    setUploadStatus('Capturing screen…')
    try {
      const result = await captureScreen()
      const turnId = crypto.randomUUID()
      bridge.sendVisionQuery(result.base64, turnId, 'What do you see on the screen?', result.mimeType)
      setUploadStatus(null)
    } catch (err) {
      const msg = err instanceof ScreenCaptureError ? err.message : 'Screen capture failed'
      setUploadStatus(msg)
      setTimeout(() => setUploadStatus(null), 4000)
    }
  }

  // ---- Clipboard ----
  const handleClipboard = async () => {
    try {
      const content = await readClipboard()
      setPendingClipboard(content)
    } catch (err) {
      const msg = err instanceof ClipboardError ? err.message : 'Clipboard unavailable'
      setUploadStatus(msg)
      setTimeout(() => setUploadStatus(null), 4000)
    }
  }

  const handleClipboardAnalyze = () => {
    if (!pendingClipboard) return
    onSend(pendingClipboard.text, 'clipboard')
    setPendingClipboard(null)
  }

  const btnStyle = (active = false, color = '#3b82f6') => ({
    padding: '8px 10px', borderRadius: 8,
    border: `1px solid ${active ? color : '#1a1a3e'}`,
    background: active ? `${color}22` : 'transparent',
    color: active ? color : '#555',
    fontFamily: 'monospace', fontSize: 11,
    cursor: connected ? 'pointer' : 'default',
    letterSpacing: 1, transition: 'all 0.2s',
  })

  return (
    <div style={{ background: '#050510', borderTop: '1px solid #1a1a3e' }}>

      {/* Clipboard pending banner */}
      {pendingClipboard && (
        <div style={{
          padding: '8px 16px', background: '#0d0d1a',
          borderBottom: '1px solid #1a1a3e',
          display: 'flex', alignItems: 'center', gap: 8,
          fontFamily: 'monospace', fontSize: 12, color: '#a0a0c0',
        }}>
          <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            📋 {pendingClipboard.preview}
          </span>
          <button onClick={handleClipboardAnalyze} style={btnStyle(true, '#3b82f6')}>ANALYZE</button>
          <button onClick={() => setPendingClipboard(null)} style={btnStyle(false)}>✕</button>
        </div>
      )}

      {/* Partial transcript display */}
      {partialTranscript && (
        <div style={{
          padding: '6px 16px', background: '#0a0a1a',
          borderBottom: '1px solid #1a1a3e',
          fontFamily: 'monospace', fontSize: 12, color: '#555',
          fontStyle: 'italic',
        }}>
          🎤 {partialTranscript}
        </div>
      )}

      {/* Status bar */}
      {uploadStatus && (
        <div style={{
          padding: '4px 16px', background: '#0d0d1a',
          borderBottom: '1px solid #1a1a3e',
          fontFamily: 'monospace', fontSize: 11, color: '#f97316',
        }}>
          {uploadStatus}
        </div>
      )}

      {/* Main input row */}
      <div style={{ padding: '12px 16px', display: 'flex', gap: 8, alignItems: 'center' }}>

        {/* Perception buttons */}
        <button onClick={toggleMic} disabled={!connected} title="Voice input" style={btnStyle(micActive, '#3b82f6')}>
          🎤
        </button>
        <button onClick={() => fileRef.current?.click()} disabled={!connected} title="Upload file" style={btnStyle(false)}>
          📎
        </button>
        <button onClick={handleScreen} disabled={!connected} title="Analyze screen" style={btnStyle(false)}>
          🖥
        </button>
        <button onClick={handleClipboard} disabled={!connected} title="Read clipboard" style={btnStyle(false)}>
          📋
        </button>

        <input ref={fileRef} type="file" style={{ display: 'none' }}
          accept=".pdf,.docx,.xlsx,.csv,.txt,.jpg,.jpeg,.png,.webp"
          onChange={handleFileChange}
        />

        {/* Text input */}
        <input
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKey}
          placeholder={connected ? 'Speak to JARVIS…' : 'Connecting…'}
          disabled={!connected}
          style={{
            flex: 1, background: '#0d0d1a', border: '1px solid #1a1a3e',
            borderRadius: 8, padding: '10px 14px', color: '#c0c0e0',
            fontFamily: 'monospace', fontSize: 13, outline: 'none',
            transition: 'border-color 0.2s',
          }}
          onFocus={(e) => (e.target.style.borderColor = '#3b82f6')}
          onBlur={(e) => (e.target.style.borderColor = '#1a1a3e')}
        />

        {isThinking ? (
          <button onClick={onCancel} style={{
            padding: '10px 16px', borderRadius: 8, border: '1px solid #f97316',
            background: 'transparent', color: '#f97316', fontFamily: 'monospace',
            fontSize: 12, cursor: 'pointer', letterSpacing: 1,
          }}>CANCEL</button>
        ) : (
          <button onClick={handleSend} disabled={!canSend} style={{
            padding: '10px 16px', borderRadius: 8, border: 'none',
            background: canSend ? '#1d4ed8' : '#1a1a3e',
            color: canSend ? '#e0e0ff' : '#333',
            fontFamily: 'monospace', fontSize: 12,
            cursor: canSend ? 'pointer' : 'default',
            letterSpacing: 1, transition: 'all 0.2s',
          }}>SEND</button>
        )}
      </div>
    </div>
  )
}
