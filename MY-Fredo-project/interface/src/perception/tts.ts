/**
 * TTS controller — Web Speech API with turn_id isolation.
 *
 * Key properties from reference:
 * - Text is cut at sentence boundaries as it streams in
 * - Queue is an explicit array (not a promise chain) so cancel() is instant
 * - Guard mode: raises VAD threshold while speaking so JARVIS doesn't hear himself
 * - turn_id: each speaker instance is bound to one assistant turn
 */

const SENTENCE_END = /([.!?]["')\]"']?\s)|(\n\n)/
const ABBREVIATION =
  /(?:^|\s)(mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|e\.g|i\.e|approx|inc|ltd|co|no|vol|fig|dept|est|min|max|hr|hrs|a\.m|p\.m|u\.s|u\.k|no)\.$/i
const MAX_UNSPOKEN = 220

export type TTSController = {
  /** Feed a streaming text chunk. Speaks complete sentences as they arrive. */
  push: (delta: string) => void
  /** No more text — flush remainder and resolve when audio ends. */
  end: () => Promise<void>
  /** Barge-in: stop immediately. */
  cancel: () => void
  /** The turn_id this speaker is bound to. */
  turnId: string
  /** True while audio is being produced. */
  speaking: () => boolean
}

function shape(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/https?:\/\/[^\s]*/g, '')
    .replace(/[*_`#>]+/g, '')
    .replace(/^\s*[-•]\s+/gm, '')
    .replace(/([^,\s])\s+(sir)(\s*[.,!?;:]|\s*$)/gi, '$1, $2$3')
    .replace(/\s+/g, ' ')
    .trim()
}

function pickVoice(): SpeechSynthesisVoice | null {
  const voices = speechSynthesis.getVoices()
  if (!voices.length) return null
  // Prefer British male voices, matching reference scoring logic
  const scored = voices
    .filter(v => /^en/i.test(v.lang))
    .map(v => {
      const n = v.name.toLowerCase()
      let s = 0
      if (n.startsWith('daniel')) s += 100
      else if (n.includes('google uk english male')) s += 85
      else if (/\b(oliver|arthur|jamie)\b/.test(n)) s += 80
      if (n.includes('premium')) s += 30
      else if (n.includes('enhanced')) s += 20
      if (/en[-_]gb/i.test(v.lang)) s += 25
      else if (/^en/i.test(v.lang)) s += 5
      if (/grandma|grandpa|bubbles|jester|bells|boing|whisper|zarvox/.test(n)) s -= 200
      if (/\b(flo|sandy|shelley|kate|serena|samantha|zoe|allison|ava)\b/.test(n)) s -= 60
      return { v, s }
    })
    .filter(x => x.s > 0)
    .sort((a, b) => b.s - a.s)
  return scored[0]?.v ?? voices.find(v => /^en/i.test(v.lang)) ?? null
}

if (typeof speechSynthesis !== 'undefined') {
  speechSynthesis.addEventListener('voiceschanged', () => pickVoice())
}

export function createSpeaker(turnId: string): TTSController {
  const queue: string[] = []
  let buffer = ''
  let cancelled = false
  let pumping = false
  let isSpeaking = false
  let nativeInFlight = false
  let drained: Array<() => void> = []

  const settleDrained = () => {
    const waiting = drained; drained = []
    for (const r of waiting) r()
  }

  const enqueue = (sentence: string) => {
    if (cancelled) return
    const text = shape(sentence)
    if (!text) return
    queue.push(text)
    void pump()
  }

  async function pump(): Promise<void> {
    if (pumping) return
    pumping = true
    try {
      for (;;) {
        if (cancelled) break
        const text = queue.shift()
        if (!text) break
        await speakOne(text)
      }
    } finally {
      pumping = false
      if (cancelled || !queue.length) settleDrained()
    }
  }

  const speakOne = (text: string) =>
    new Promise<void>((resolve) => {
      if (cancelled) { resolve(); return }
      isSpeaking = true
      speechSynthesis.resume()

      const u = new SpeechSynthesisUtterance(text)
      const voice = pickVoice()
      if (voice) u.voice = voice
      u.lang = voice?.lang ?? 'en-GB'
      u.rate = 0.92
      u.pitch = 0.95

      let done = false
      let watchdog: ReturnType<typeof setTimeout> | null = null
      let keepalive: ReturnType<typeof setInterval> | null = null

      const finish = () => {
        if (done) return
        done = true
        nativeInFlight = false
        isSpeaking = false
        if (watchdog) clearTimeout(watchdog)
        if (keepalive) clearInterval(keepalive)
        resolve()
      }

      u.onstart = () => {
        if (watchdog) clearTimeout(watchdog)
        keepalive = setInterval(() => {
          if (done) return
          speechSynthesis.pause()
          speechSynthesis.resume()
        }, 5000)
      }
      u.onend = finish
      u.onerror = finish

      watchdog = setTimeout(() => {
        if (done) return
        speechSynthesis.cancel()
        speechSynthesis.resume()
        try { speechSynthesis.speak(u) } catch { finish() }
        watchdog = setTimeout(() => { if (!done) finish() }, 1500)
      }, 700)

      nativeInFlight = true
      speechSynthesis.speak(u)
    })

  return {
    turnId,
    speaking: () => isSpeaking,

    push(delta) {
      if (cancelled) return
      buffer += delta

      for (;;) {
        const m = SENTENCE_END.exec(buffer)
        if (!m) break
        const cut = m.index + m[0].length
        const candidate = buffer.slice(0, cut)
        if (ABBREVIATION.test(candidate.trimEnd())) {
          const rest = buffer.slice(cut)
          if (!SENTENCE_END.test(rest)) break
          const next = SENTENCE_END.exec(rest)!
          const wider = cut + next.index + next[0].length
          enqueue(buffer.slice(0, wider))
          buffer = buffer.slice(wider)
          continue
        }
        enqueue(candidate)
        buffer = buffer.slice(cut)
      }

      if (buffer.length > MAX_UNSPOKEN) {
        const cut = buffer.lastIndexOf(' ', MAX_UNSPOKEN)
        if (cut > 40) { enqueue(buffer.slice(0, cut)); buffer = buffer.slice(cut) }
      }
    },

    async end() {
      if (buffer.trim()) { enqueue(buffer); buffer = '' }
      if (cancelled) return
      if (!pumping && !queue.length) return
      await new Promise<void>((resolve) => drained.push(resolve))
    },

    cancel() {
      if (cancelled) return
      cancelled = true
      buffer = ''
      queue.length = 0
      isSpeaking = false
      if (nativeInFlight) {
        nativeInFlight = false
        speechSynthesis.cancel()
        speechSynthesis.resume()
      }
      settleDrained()
    },
  }
}
