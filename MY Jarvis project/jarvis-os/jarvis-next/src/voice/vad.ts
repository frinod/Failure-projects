/**
 * vad.ts — Voice Activity Detection
 *
 * Energy-based VAD using Web Audio API. No external dependencies.
 * Adapted from reference project (adewaskar/jarvis) vad.ts concepts.
 *
 * How it works:
 *   - Reads microphone energy via AnalyserNode every animation frame
 *   - Maintains a running noise floor that adapts to ambient conditions
 *   - When energy exceeds floor × TRIGGER_OVER_FLOOR for START_MS → speech confirmed
 *   - When energy drops below release threshold for SILENCE_MS → segment ends
 *   - During JARVIS speaking: GUARD_BOOST raises threshold to ignore echo
 *   - Produces audio Blob segments for transcription
 *
 * Why not just use SpeechRecognition continuously?
 *   Chrome throttles and silently kills continuous SpeechRecognition under
 *   always-on use. Energy detection is local, instant, and cannot silently fail.
 *   SpeechRecognition is only activated when VAD confirms real speech energy.
 */

export type VadHandlers = {
  /** Energy crossed into confirmed speech — instant barge-in trigger */
  onStart: () => void
  /** Speech segment ended — blob is one complete decodable audio file */
  onEnd: (audio: Blob, durationMs: number) => void
  /** 0..1 smoothed input level for waveform visualizer */
  onLevel: (level: number) => void
  /** Fatal error — microphone denied or MediaRecorder unavailable */
  onError: (message: string) => void
}

export type Vad = {
  stop: () => void
  /** Raise threshold while JARVIS speaks to ignore echo through speakers */
  setGuard: (on: boolean) => void
  isLive: () => boolean
  /** Live internals for diagnostics */
  meter: () => { energy: number; floor: number; threshold: number; speaking: boolean }
}

// ── Tuning constants ──────────────────────────────────────────────────────────

/** How far above noise floor signal must rise to count as speech */
const TRIGGER_OVER_FLOOR = 2.6
/** Extra multiplier while JARVIS is speaking — suppresses echo residue */
const GUARD_BOOST = 2.4
/** Hysteresis: falling below trigger × this ends the segment */
const RELEASE_RATIO = 0.6
/** Energy must be sustained for this long to confirm speech (not a click/knock) */
const START_MS = 110
/** Silence for this long ends the segment */
const SILENCE_MS = 650
/** Hard cap — no single segment longer than this */
const MAX_SEGMENT_MS = 20000
/** Floor adapts slowly upward (fan spinning up), quickly downward (door closing) */
const FLOOR_RISE_RATE = 0.0008
const FLOOR_FALL_RATE = 0.02

// ── MIME type selection ───────────────────────────────────────────────────────

function pickMime(): string {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  for (const m of candidates) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) {
      return m
    }
  }
  return ''
}

// ── Microphone acquisition ────────────────────────────────────────────────────

let _micStream: MediaStream | null = null

async function getMic(): Promise<MediaStream> {
  if (_micStream && _micStream.active) return _micStream
  _micStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,   // removes most JARVIS playback from mic
      noiseSuppression: true,
      autoGainControl: true,
    },
  })
  return _micStream
}

// ── Main VAD factory ──────────────────────────────────────────────────────────

export async function startVad(handlers: VadHandlers): Promise<Vad> {
  // Capability check
  if (typeof window === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    handlers.onError('Microphone API not available in this browser.')
    return _deadVad()
  }
  if (typeof MediaRecorder === 'undefined') {
    handlers.onError('MediaRecorder not available — voice input unavailable.')
    return _deadVad()
  }

  let stream: MediaStream
  try {
    stream = await getMic()
  } catch (err) {
    const msg =
      err instanceof DOMException && err.name === 'NotAllowedError'
        ? 'Microphone access denied — please allow microphone access and try again.'
        : 'No microphone available.'
    handlers.onError(msg)
    return _deadVad()
  }

  const mime = pickMime()
  const audioCtx = new AudioContext()
  // Some browsers start AudioContext suspended even after a user gesture
  void audioCtx.resume()

  const source = audioCtx.createMediaStreamSource(stream)
  const analyser = audioCtx.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.35
  source.connect(analyser)

  const timeDomainBuf = new Float32Array(analyser.fftSize)

  // ── State ─────────────────────────────────────────────────────────────────
  let stopped = false
  let guard = false
  let noiseFloor = 0.01
  let smoothEnergy = 0
  let currentThreshold = 0

  // Segment state
  let recorder: MediaRecorder | null = null
  let recordedChunks: Blob[] = []
  let armedAt = 0          // when energy first rose above threshold
  let speaking = false
  let speechStartedAt = 0
  let lastLoudAt = 0
  let rafHandle = 0

  // ── RMS energy ────────────────────────────────────────────────────────────
  const rms = (): number => {
    analyser.getFloatTimeDomainData(timeDomainBuf)
    let sum = 0
    for (let i = 0; i < timeDomainBuf.length; i++) {
      sum += timeDomainBuf[i] * timeDomainBuf[i]
    }
    return Math.sqrt(sum / timeDomainBuf.length)
  }

  // ── Recorder helpers ──────────────────────────────────────────────────────
  const startRecorder = () => {
    recordedChunks = []
    try {
      recorder = mime
        ? new MediaRecorder(stream, { mimeType: mime })
        : new MediaRecorder(stream)
    } catch {
      recorder = new MediaRecorder(stream)
    }
    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) recordedChunks.push(e.data)
    }
    recorder.start()
  }

  const discardRecorder = () => {
    if (!recorder) return
    try {
      recorder.ondataavailable = null
      if (recorder.state !== 'inactive') recorder.stop()
    } catch { /* already stopped */ }
    recorder = null
    recordedChunks = []
  }

  const endSegment = () => {
    const rec = recorder
    const startedAt = speechStartedAt
    speaking = false
    speechStartedAt = 0
    if (!rec) return
    recorder = null

    const finalise = () => {
      const type = rec.mimeType || mime || 'audio/webm'
      const blob = new Blob(recordedChunks, { type })
      recordedChunks = []
      const durationMs = startedAt ? performance.now() - startedAt : 0
      handlers.onEnd(blob, durationMs)
    }

    rec.onstop = finalise
    try {
      if (rec.state !== 'inactive') rec.stop()
      else finalise()
    } catch {
      finalise()
    }
  }

  // ── Main analysis loop ────────────────────────────────────────────────────
  const tick = () => {
    if (stopped) return
    rafHandle = requestAnimationFrame(tick)

    const energy = rms()
    // Smooth energy with fast attack, slow decay
    smoothEnergy += (energy - smoothEnergy) * 0.5
    handlers.onLevel(Math.min(1, smoothEnergy * 12))

    // Adapt noise floor only when not in speech / armed state
    if (!speaking && armedAt === 0) {
      const rate = smoothEnergy > noiseFloor ? FLOOR_RISE_RATE : FLOOR_FALL_RATE
      noiseFloor += (smoothEnergy - noiseFloor) * rate
      noiseFloor = Math.max(noiseFloor, 0.0015)
    }

    currentThreshold = noiseFloor * TRIGGER_OVER_FLOOR * (guard ? GUARD_BOOST : 1)
    const releaseThreshold = currentThreshold * RELEASE_RATIO
    const now = performance.now()

    if (!speaking) {
      if (smoothEnergy > currentThreshold) {
        if (armedAt === 0) {
          // Onset: start recording immediately to capture first phoneme
          armedAt = now
          startRecorder()
        } else if (now - armedAt >= START_MS) {
          // Confirmed speech — fire barge-in trigger
          speaking = true
          speechStartedAt = armedAt
          lastLoudAt = now
          handlers.onStart()
        }
      } else if (armedAt !== 0) {
        // Rose and fell without confirming — click, knock, lip smack
        armedAt = 0
        discardRecorder()
      }
    } else {
      if (smoothEnergy > releaseThreshold) lastLoudAt = now
      const silentFor = now - lastLoudAt
      const runningFor = now - speechStartedAt
      if (silentFor >= SILENCE_MS || runningFor >= MAX_SEGMENT_MS) {
        armedAt = 0
        endSegment()
      }
    }
  }

  tick()

  return {
    stop: () => {
      stopped = true
      cancelAnimationFrame(rafHandle)
      discardRecorder()
      try {
        source.disconnect()
        void audioCtx.close()
      } catch { /* noop */ }
    },
    setGuard: (on: boolean) => { guard = on },
    isLive: () => !stopped,
    meter: () => ({
      energy: smoothEnergy,
      floor: noiseFloor,
      threshold: currentThreshold,
      speaking,
    }),
  }
}

// ── No-op VAD returned on error ───────────────────────────────────────────────

function _deadVad(): Vad {
  return {
    stop: () => {},
    setGuard: () => {},
    isLive: () => false,
    meter: () => ({ energy: 0, floor: 0, threshold: 0, speaking: false }),
  }
}
