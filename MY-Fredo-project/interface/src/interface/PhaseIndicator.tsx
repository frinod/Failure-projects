import { useStore, type Phase } from '../kernel/store'

const PHASE_COLORS: Record<Phase, string> = {
  offline:   '#444',
  booting:   '#f59e0b',
  dormant:   '#3b82f6',
  listening: '#10b981',
  thinking:  '#8b5cf6',
  executing: '#f97316',
  speaking:  '#06b6d4',
}

const PHASE_LABELS: Record<Phase, string> = {
  offline:   'OFFLINE',
  booting:   'BOOTING',
  dormant:   'DORMANT',
  listening: 'LISTENING',
  thinking:  'THINKING',
  executing: 'EXECUTING',
  speaking:  'SPEAKING',
}

export function PhaseIndicator() {
  const phase = useStore((s) => s.phase)
  const connected = useStore((s) => s.connected)
  const color = PHASE_COLORS[phase]

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
      <div style={{
        width: 10, height: 10, borderRadius: '50%',
        background: connected ? color : '#444',
        boxShadow: connected ? `0 0 8px ${color}` : 'none',
        transition: 'all 0.3s ease',
      }} />
      <span style={{
        fontSize: 11,
        fontFamily: 'monospace',
        letterSpacing: 2,
        color: connected ? color : '#444',
        transition: 'color 0.3s ease',
      }}>
        {PHASE_LABELS[phase]}
      </span>
    </div>
  )
}
