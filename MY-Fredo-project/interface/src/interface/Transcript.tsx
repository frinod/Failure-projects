import { useEffect, useRef } from 'react'
import { useStore } from '../kernel/store'

export function Transcript() {
  const turns = useStore((s) => s.turns)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns])

  if (turns.length === 0) {
    return (
      <div style={{
        flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: '#333', fontFamily: 'monospace', fontSize: 13, letterSpacing: 1,
      }}>
        AWAITING INPUT
      </div>
    )
  }

  return (
    <div style={{
      flex: 1, overflowY: 'auto', padding: '16px 20px',
      display: 'flex', flexDirection: 'column', gap: 16,
    }}>
      {turns.map((turn) => (
        <div key={turn.id} style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: turn.role === 'user' ? 'flex-end' : 'flex-start',
        }}>
          <div style={{
            maxWidth: '75%',
            padding: '10px 14px',
            borderRadius: turn.role === 'user' ? '12px 12px 2px 12px' : '12px 12px 12px 2px',
            background: turn.role === 'user' ? '#1a1a2e' : '#0d0d1a',
            border: `1px solid ${turn.role === 'user' ? '#2a2a4e' : '#1a1a3e'}`,
            color: turn.role === 'user' ? '#a0a0c0' : '#c0c0e0',
            fontFamily: 'monospace',
            fontSize: 13,
            lineHeight: 1.6,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
          }}>
            {turn.content}
            {turn.streaming && (
              <span style={{
                display: 'inline-block', width: 8, height: 13,
                background: '#3b82f6', marginLeft: 2,
                animation: 'blink 1s step-end infinite',
                verticalAlign: 'text-bottom',
              }} />
            )}
          </div>
          {turn.provider && (
            <span style={{
              fontSize: 10, color: '#333', fontFamily: 'monospace',
              marginTop: 3, letterSpacing: 1,
            }}>
              via {turn.provider}
            </span>
          )}
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
