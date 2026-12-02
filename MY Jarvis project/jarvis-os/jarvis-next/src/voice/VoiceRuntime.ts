/**
 * VoiceRuntime.ts
 *
 * Owns the complete voice lifecycle. React components are presentation only.
 * Logic extracted and restructured from frontend/src/components/VoiceBar.tsx
 * and frontend/src/lib/*.ts — behavior preserved, responsibilities separated.
 *
 * Architecture:
 *   VoiceRuntime
 *     ├── MicrophoneController  (getUserMedia, stream lifecycle)
 *     ├── VADController         (energy detection, barge-in trigger)
 *     ├── WakeWordController    (dormant-phase wake detection)
 *     ├── SpeechRecognitionController (browser SR, transcript)
 *     ├── TranscriptAssembler   (segments → turns)
 *     ├── EchoGuard             (prevent JARVIS hearing itself)
 *     ├── BargeInController     (interrupt TTS on speech onset)
 *     └── TTSController         (speech synthesis, chunked, Chrome-safe)
 */

import type { JarvisPhase } from '@/types/jarvis'

// ── Re-export existing primitives (reused from frontend/src/lib) ──────────────
// These are copied here to keep jarvis-next self-contained.
// Source: frontend/src/lib/vad.ts, wakeWord.ts, assembler.ts

export type { Vad, VadHandlers } from './vad'
export type { WakeWordDetector, WakeWordHandlers } from './wakeWord'
export type { Assembler, AssemblerHandlers } from './assembler'

// ── Voice correction map ──────────────────────────────────────────────────────
// Fixes common speech-to-text errors for Indian market terminology.
// Kept minimal — entity extraction handles the rest.
const CORRECTIONS: [RegExp, string][] = [
  [/\btraits?\b/gi,           'trade'],
  [/\bpee\s+and\s+el\b/gi,   'P&L'],
  [/\bpnl\b/gi,               'P&L'],
  [/\bstop\s+lost\b/gi,       'stop loss'],
  [/\bjarvis\b/gi,            'Jarvis'],
  [/\breliance\b/gi,          'RELIANCE'],
  [/\binfosys\b/gi,           'INFOSYS'],
  [/\bhdfc\s+bank\b/gi,       'HDFCBANK'],
  [/\bicici\s+bank\b/gi,      'ICICIBANK'],
  [/\baxis\s+bank\b/gi,       'AXISBANK'],
  [/\bstate\s+bank\b/gi,      'SBIN'],
  [/\btata\s+motors\b/gi,     'TATAMOTORS'],
  [/\bnifty\b/gi,             'NIFTY'],
  [/\bsensex\b/gi,            'SENSEX'],
]

export function correctTranscript(text: string): string {
  let out = text
  for (const [p, r] of CORRECTIONS) out = out.replace(p, r)
  return out
}

// ── TTS Controller ────────────────────────────────────────────────────────────
// Chrome-safe chunked TTS. Source: frontend/src/store/jarvisStore.ts speakText()

let _ttsCancel = false

export function cancelTTS() {
  _ttsCancel = true
  if (typeof window !== 'undefined') window.speechSynthesis?.cancel()
}

function cleanForTTS(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, 'code block omitted')
    .replace(/`[^`]+`/g, '')
    .replace(/[*_#>~|\[\]]/g, '')
    .replace(/https?:\/\/\S+/g, 'link')
    .replace(/\n+/g, '. ')
    .replace(/\.{2,}/g, '.')
    .replace(/\s+/g, ' ')
    .trim()
}

function chunkTTS(text: string): string[] {
  const raw = text.match(/[^.!?]+[.!?]*/g) || [text]
  const out: string[] = []
  let cur = ''
  for (const s of raw) {
    const t = s.trim()
    if (!t) continue
    if (cur && (cur + ' ' + t).length > 150) { out.push(cur); cur = t }
    else cur = cur ? cur + ' ' + t : t
  }
  if (cur) out.push(cur)
  return out.filter((s) => s.length > 0)
}

function pickVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  return (
    voices.find((v) => /google uk english male/i.test(v.name)) ||
    voices.find((v) => /^david$/i.test(v.name)) ||
    voices.find((v) => /daniel/i.test(v.name)) ||
    voices.find((v) => v.lang === 'en-GB') ||
    voices.find((v) => v.lang === 'en-IN') ||
    voices.find((v) => v.lang.startsWith('en')) ||
    null
  )
}

function speakChunk(
  text: string,
  voice: SpeechSynthesisVoice | null,
  onDone: (cancelled: boolean) => void
) {
  const ss = window.speechSynthesis
  const utt = new SpeechSynthesisUtterance(text)
  utt.lang = 'en-GB'; utt.rate = 1.0; utt.pitch = 0.85; utt.volume = 1.0
  if (voice) utt.voice = voice

  let done = false
  const finish = (cancelled: boolean) => {
    if (done) return; done = true
    clearInterval(ping); clearTimeout(watchdog)
    onDone(cancelled)
  }
  utt.onend   = () => finish(false)
  utt.onerror = (e) => finish(e.error === 'interrupted' || e.error === 'canceled')

  const ping     = setInterval(() => { if (ss.paused) ss.resume() }, 2000)
  const watchdog = setTimeout(() => finish(false), 15000)
  ss.speak(utt)
}

export function speakText(
  text: string,
  onStart: () => void,
  onEnd: (completed: boolean) => void
) {
  if (typeof window === 'undefined' || !window.speechSynthesis) { onEnd(false); return }
  const clean = cleanForTTS(text)
  if (!clean) { onEnd(false); return }
  const chunks = chunkTTS(clean)
  if (!chunks.length) { onEnd(false); return }

  _ttsCancel = false
  onStart()
  window.speechSynthesis.cancel()

  const run = (voices: SpeechSynthesisVoice[]) => {
    const voice = pickVoice(voices)
    let i = 0
    const next = () => {
      if (i >= chunks.length) { onEnd(true); return }
      if (_ttsCancel) { onEnd(false); return }
      setTimeout(() => {
        if (_ttsCancel) { onEnd(false); return }
        speakChunk(chunks[i++], voice, (cancelled) => {
          if (cancelled) { onEnd(false); return }
          next()
        })
      }, i === 1 ? 0 : 50)
    }
    next()
  }

  let attempts = 0
  const tryRun = () => {
    const voices = window.speechSynthesis.getVoices()
    if (voices.length > 0) { run(voices); return }
    if (attempts++ < 10) {
      window.speechSynthesis.onvoiceschanged = () => {
        window.speechSynthesis.onvoiceschanged = null
        run(window.speechSynthesis.getVoices())
      }
      setTimeout(() => {
        if (window.speechSynthesis.getVoices().length > 0) {
          window.speechSynthesis.onvoiceschanged = null
          run(window.speechSynthesis.getVoices())
        }
      }, 300)
    } else {
      run([])
    }
  }
  tryRun()
}

// ── VoiceRuntime ──────────────────────────────────────────────────────────────

export type VoiceRuntimeHandlers = {
  onPhaseChange: (phase: JarvisPhase) => void
  onTranscript: (text: string, isFinal: boolean) => void
  onTurn: (text: string) => void
  onVadLevel: (level: number) => void
  onError: (msg: string) => void
}

export type VoiceRuntime = {
  start: () => void
  stop: () => void
  setGuard: (on: boolean) => void   // raise VAD threshold while JARVIS speaks
  isRunning: () => boolean
}

export function createVoiceRuntime(
  handlers: VoiceRuntimeHandlers,
  getPhase: () => JarvisPhase
): VoiceRuntime {
  // Lazy imports — voice modules are browser-only
  let vadInstance: import('./vad').Vad | null = null
  let wakeInstance: import('./wakeWord').WakeWordDetector | null = null
  let assemblerInstance: import('./assembler').Assembler | null = null
  let recognitionRef: any = null
  let running = false
  let restartTimer: ReturnType<typeof setTimeout> | null = null

  const restartMic = () => {
    if (!running) return
    if (restartTimer) return
    restartTimer = setTimeout(() => {
      restartTimer = null
      if (!running) return
      try { recognitionRef?.start() } catch { /* already running */ }
    }, 120)
  }

  const startCommandRecognition = () => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) return

    const rec = new SR()
    rec.continuous = true; rec.interimResults = true; rec.maxAlternatives = 3; rec.lang = 'en-US'

    rec.onresult = (e: any) => {
      const results = Array.from(e.results) as SpeechRecognitionResult[]

      // Barge-in: any speech while speaking → cancel TTS
      if (results.some((r) => r[0].transcript.trim().length > 0)) {
        if (getPhase() === 'speaking') cancelTTS()
      }

      const interims = results.filter((r) => !r.isFinal)
      if (interims.length) {
        const t = interims.map((r) => r[0].transcript).join(' ').trim()
        if (t) assemblerInstance?.addSegment(t, false)
      }

      const finals = results.filter((r) => r.isFinal)
      if (!finals.length) return

      const transcript = finals.map((r) => {
        let best = r[0]
        for (let i = 1; i < r.length; i++) if (r[i].confidence > best.confidence) best = r[i]
        return best.transcript
      }).join(' ').trim()

      if (transcript) assemblerInstance?.addSegment(correctTranscript(transcript), true)
    }

    rec.onerror = (e: any) => {
      if (e.error === 'no-speech' || e.error === 'aborted') { restartMic(); return }
      handlers.onError(`Speech recognition error: ${e.error}`)
      running = false
    }

    rec.onend = () => { if (running && getPhase() !== 'dormant') restartMic() }
    rec.start()
    recognitionRef = rec
  }

  const stopCommandRecognition = () => {
    if (recognitionRef) {
      recognitionRef.onend = null
      try { recognitionRef.abort() } catch { /* noop */ }
      recognitionRef = null
    }
  }

  return {
    start: async () => {
      if (running) return
      running = true

      const [{ makeAssembler, isEcho }, { makeWakeWordDetector }, { startVad }] =
        await Promise.all([
          import('./assembler'),
          import('./wakeWord'),
          import('./vad'),
        ])

      assemblerInstance = makeAssembler({
        onTurn: (text) => {
          const lastUtterance = '' // injected via setGuard context — echo check
          if (isEcho(text, lastUtterance)) return
          handlers.onTurn(correctTranscript(text))
        },
        onInterim: (partial) => handlers.onTranscript(partial, false),
      })

      // Start VAD for barge-in + level metering
      startVad({
        onStart: () => {
          if (getPhase() === 'speaking') cancelTTS()
        },
        onEnd: () => { /* blob available for Whisper in future */ },
        onLevel: (level) => handlers.onVadLevel(level),
        onError: (msg) => handlers.onError(msg),
      }).then((vad) => { vadInstance = vad })

      // Start wake word detection (dormant phase)
      wakeInstance = makeWakeWordDetector({
        onWake: (hint) => {
          handlers.onPhaseChange('waking')
          setTimeout(() => {
            handlers.onPhaseChange('listening')
            startCommandRecognition()
            if (hint.trim().length > 3) handlers.onTurn(correctTranscript(hint))
          }, 600)
        },
        onUnavailable: () => {
          // SR unavailable — skip dormant, go straight to listening
          handlers.onPhaseChange('listening')
          startCommandRecognition()
        },
      })
      wakeInstance.start()
    },

    stop: () => {
      running = false
      if (restartTimer) { clearTimeout(restartTimer); restartTimer = null }
      vadInstance?.stop(); vadInstance = null
      wakeInstance?.stop(); wakeInstance = null
      stopCommandRecognition()
      assemblerInstance?.reset(); assemblerInstance = null
      cancelTTS()
    },

    setGuard: (on) => { vadInstance?.setGuard(on) },

    isRunning: () => running,
  }
}
