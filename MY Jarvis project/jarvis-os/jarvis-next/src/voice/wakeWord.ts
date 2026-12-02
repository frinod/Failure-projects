/**
 * wakeWord.ts — "Hey Jarvis" Wake Word Detection
 *
 * Uses browser SpeechRecognition in continuous mode to listen for the
 * wake word while JARVIS is dormant. Free, no external service required.
 *
 * Flow:
 *   dormant → user says "Hey Jarvis" → onWake() fires → phase = waking
 *   → VAD takes over for the actual command
 *
 * Why SpeechRecognition here instead of VAD?
 *   Wake word detection needs to understand the specific phrase "Hey Jarvis".
 *   VAD only detects energy — it cannot distinguish "Hey Jarvis" from any
 *   other speech. SpeechRecognition is used here for the keyword match only.
 *   Once the wake word is detected, VAD handles the actual command capture.
 *
 * Reliability:
 *   SpeechRecognition can die silently. The module auto-restarts on onend
 *   and uses a watchdog timer to detect silent failures.
 */

export type WakeWordConfig = {
  /** Wake phrase to listen for (default: "hey jarvis") */
  phrase?: string
  /** Additional accepted variants */
  variants?: string[]
  /** Language for recognition (default: "en-US") */
  lang?: string
}

export type WakeWordHandlers = {
  /** Wake word detected — transcript after wake word is passed as command hint */
  onWake: (commandHint: string) => void
  /** Recognition unavailable in this browser */
  onUnavailable: () => void
}

export type WakeWordDetector = {
  start: () => void
  stop: () => void
  isRunning: () => boolean
}

export function makeWakeWordDetector(
  handlers: WakeWordHandlers,
  config: WakeWordConfig = {}
): WakeWordDetector {
  const phrase = (config.phrase ?? 'hey jarvis').toLowerCase()
  const variants = (config.variants ?? ['jarvis', 'hey jarvis', 'ok jarvis', 'hi jarvis']).map(
    (v) => v.toLowerCase()
  )
  const lang = config.lang ?? 'en-US'

  const SR =
    typeof window !== 'undefined'
      ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      : null

  if (!SR) {
    return {
      start: () => handlers.onUnavailable(),
      stop: () => {},
      isRunning: () => false,
    }
  }

  let recognition: any = null
  let running = false
  let restarting = false
  // Watchdog: if recognition goes silent for >15s, restart it
  let watchdog: ReturnType<typeof setTimeout> | null = null

  const resetWatchdog = () => {
    if (watchdog) clearTimeout(watchdog)
    watchdog = setTimeout(() => {
      if (running && recognition) {
        try { recognition.stop() } catch { /* noop */ }
      }
    }, 15000)
  }

  const start = () => {
    if (running) return
    running = true
    _startRecognition()
  }

  const stop = () => {
    running = false
    restarting = false
    if (watchdog) { clearTimeout(watchdog); watchdog = null }
    if (recognition) {
      try {
        recognition.onend = null
        recognition.abort()
      } catch { /* noop */ }
      recognition = null
    }
  }

  const _startRecognition = () => {
    if (!running) return
    if (restarting) return
    restarting = true

    setTimeout(() => {
      restarting = false
      if (!running) return

      recognition = new SR()
      recognition.continuous = true
      recognition.interimResults = false
      recognition.maxAlternatives = 3
      recognition.lang = lang

      recognition.onstart = () => {
        resetWatchdog()
      }

      recognition.onresult = (e: any) => {
        resetWatchdog()
        const results = Array.from(e.results) as SpeechRecognitionResult[]
        const finals = results.filter((r) => r.isFinal)
        for (const result of finals) {
          // Check all alternatives for wake word
          for (let i = 0; i < result.length; i++) {
            const transcript = result[i].transcript.toLowerCase().trim()
            const matched = variants.some((v) => transcript.includes(v))
            if (matched) {
              // Extract command hint: text after the wake phrase
              let hint = transcript
              for (const v of variants) {
                const idx = transcript.indexOf(v)
                if (idx !== -1) {
                  hint = transcript.slice(idx + v.length).trim()
                  break
                }
              }
              handlers.onWake(hint)
              return
            }
          }
        }
      }

      recognition.onerror = (e: any) => {
        // no-speech and aborted are normal — just restart
        if (e.error === 'no-speech' || e.error === 'aborted') return
        // network errors: restart after delay
        if (e.error === 'network') {
          setTimeout(_startRecognition, 3000)
          return
        }
        // not-allowed: microphone denied
        if (e.error === 'not-allowed') {
          running = false
          handlers.onUnavailable()
        }
      }

      recognition.onend = () => {
        // Always restart if still running — this is the key reliability fix
        if (running) {
          _startRecognition()
        }
      }

      try {
        recognition.start()
      } catch {
        // InvalidStateError = already running, ignore
      }
    }, 150)
  }

  return {
    start,
    stop,
    isRunning: () => running,
  }
}
