/**
 * assembler.ts — Utterance Assembler
 *
 * Converts a stream of VAD audio segments into complete conversational turns.
 *
 * The problem this solves:
 *   VAD ends a segment after SILENCE_MS of quiet. But a user thinking
 *   mid-sentence ("Analyze TCS... [pause] ...and compare with Infosys")
 *   would produce two segments. The assembler decides whether a new segment
 *   continues the current turn or starts a new one.
 *
 * Strategy:
 *   - Each segment is transcribed via browser SpeechRecognition
 *   - If the transcript ends with a sentence-ending punctuation cue OR
 *     a configurable timeout elapses → flush as a complete turn
 *   - Otherwise → accumulate and wait for continuation
 *
 * For JARVIS stock-market use, most commands are short and decisive
 * ("Analyze TCS", "What's NIFTY doing?") so the default timeout is short.
 * Multi-part commands ("Analyze TCS and compare with Infosys") are handled
 * by the continuation window.
 */

export type AssemblerConfig = {
  /** Max ms to wait for a continuation segment before flushing (default 1800ms) */
  continuationWindowMs?: number
  /** Flush immediately on these sentence-ending patterns */
  sentenceEndPatterns?: RegExp[]
}

export type AssemblerHandlers = {
  /** A complete turn is ready — send to JARVIS */
  onTurn: (transcript: string) => void
  /** Interim partial transcript for live display */
  onInterim: (partial: string) => void
}

const DEFAULT_SENTENCE_END = /[.!?]$|\b(thanks?|thank you|okay|ok|done|go|now|please)\s*$/i

export type Assembler = {
  /** Feed a new transcribed segment */
  addSegment: (text: string, isFinal: boolean) => void
  /** Force-flush whatever is accumulated */
  flush: () => void
  /** Reset without flushing */
  reset: () => void
}

export function makeAssembler(
  handlers: AssemblerHandlers,
  config: AssemblerConfig = {}
): Assembler {
  const continuationMs = config.continuationWindowMs ?? 1800
  const sentenceEnd = config.sentenceEndPatterns ?? [DEFAULT_SENTENCE_END]

  let accumulated = ''
  let flushTimer: ReturnType<typeof setTimeout> | null = null

  const clearTimer = () => {
    if (flushTimer !== null) {
      clearTimeout(flushTimer)
      flushTimer = null
    }
  }

  const flush = () => {
    clearTimer()
    const text = accumulated.trim()
    accumulated = ''
    if (text) handlers.onTurn(text)
  }

  const scheduleFlush = () => {
    clearTimer()
    flushTimer = setTimeout(flush, continuationMs)
  }

  const isSentenceComplete = (text: string): boolean => {
    return sentenceEnd.some((re) => re.test(text.trim()))
  }

  return {
    addSegment: (text: string, isFinal: boolean) => {
      if (!text.trim()) return

      if (!isFinal) {
        // Interim: show partial but don't accumulate
        handlers.onInterim(accumulated ? `${accumulated} ${text}` : text)
        return
      }

      // Final segment: accumulate
      accumulated = accumulated ? `${accumulated} ${text}` : text
      handlers.onInterim(accumulated)

      if (isSentenceComplete(accumulated)) {
        // Sentence clearly complete — flush immediately
        flush()
      } else {
        // Wait for possible continuation
        scheduleFlush()
      }
    },

    flush,

    reset: () => {
      clearTimer()
      accumulated = ''
    },
  }
}

// ── Echo detection ────────────────────────────────────────────────────────────
/**
 * Detect if a transcript is likely an echo of JARVIS's own speech.
 * Used as a final backstop after VAD guard boost.
 *
 * Checks if the transcript is a substring of the last JARVIS utterance.
 * Case-insensitive, strips punctuation for comparison.
 */
export function isEcho(transcript: string, lastJarvisUtterance: string): boolean {
  if (!transcript || !lastJarvisUtterance) return false
  const clean = (s: string) =>
    s.toLowerCase().replace(/[^a-z0-9\s]/g, '').replace(/\s+/g, ' ').trim()
  const t = clean(transcript)
  const j = clean(lastJarvisUtterance)
  if (!t || !j) return false
  // Echo if transcript is contained in last utterance (allowing for partial capture)
  return j.includes(t) && t.length > 8
}
