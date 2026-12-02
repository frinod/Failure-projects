/**
 * Microphone capture with Voice Activity Detection.
 *
 * Architecture from reference: single shared MediaStream, energy-based VAD,
 * partial transcripts go to UI only, final transcript triggers Brain once.
 *
 * Guard mode raises the trigger threshold while JARVIS is speaking so his
 * own voice leaking past echo cancellation does not register as user input.
 */

import { bridge } from '../transport/bridge'

const TRIGGER_OVER_FLOOR = 2.6
const GUARD_BOOST = 2.4
const RELEASE_RATIO = 0.6
const START_MS = 110
const SILENCE_MS = 650
const MAX_MS = 20_000
const FLOOR_UP = 0.0008
const FLOOR_DOWN = 0.02

export type MicHandlers = {
  onPartialTranscript: (text: string) => void
  onFinalTranscript: (text: string, turnId: string) => void
  onSpeechStart: () => void
  onError: (msg: string) => void
  onLevel: (level: number) => void
  isGuarded: () => boolean  // true while JARVIS is speaking
}

export type MicController = {
  stop: () => void
  live: () => boolean
}

let _stream: MediaStream | null = null

async function getStream(): Promise<MediaStream> {
  // If the existing stream has any ended tracks, release it and get a fresh one
  if (_stream && _stream.getTracks().some(t => t.readyState === 'ended')) {
    _stream = null
  }
  if (_stream) return _stream
  _stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  return _stream
}

function pickMime(): string {
  for (const m of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) return m
  }
  return ''
}

export async function startMic(h: MicHandlers): Promise<MicController> {
  let stream: MediaStream
  try {
    stream = await getStream()
  } catch (err) {
    h.onError(
      err instanceof DOMException && err.name === 'NotAllowedError'
        ? 'Microphone access denied.'
        : 'No microphone available.',
    )
    return { stop: () => {}, live: () => false }
  }

  if (typeof MediaRecorder === 'undefined') {
    h.onError('This browser cannot record audio.')
    return { stop: () => {}, live: () => false }
  }

  const mime = pickMime()
  const ctx = new AudioContext()
  void ctx.resume()
  const source = ctx.createMediaStreamSource(stream)
  const analyser = ctx.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.35
  source.connect(analyser)
  const buf = new Float32Array(analyser.fftSize)

  let stopped = false
  let floor = 0.01
  let smoothEnergy = 0
  let recorder: MediaRecorder | null = null
  let parts: Blob[] = []
  let armedAt = 0
  let speaking = false
  let speechStartedAt = 0
  let lastLoud = 0
  let currentTurnId = ''
  let raf = 0

  const rms = (): number => {
    analyser.getFloatTimeDomainData(buf)
    let sum = 0
    for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
    return Math.sqrt(sum / buf.length)
  }

  const startRecorder = (turnId: string) => {
    parts = []
    currentTurnId = turnId
    try {
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream)
    } catch {
      recorder = new MediaRecorder(stream)
    }
    recorder.ondataavailable = (e) => { if (e.data?.size) parts.push(e.data) }
    recorder.start(100) // 100ms timeslice ensures data flows even on short utterances
    console.info('[mic] recorder_start', { turn_id: turnId, mime: recorder.mimeType })
  }

  const discardRecorder = () => {
    if (!recorder) return
    try {
      recorder.ondataavailable = null
      if (recorder.state !== 'inactive') recorder.stop()
    } catch { /* gone */ }
    recorder = null
    parts = []
  }

  const endSegment = () => {
    const rec = recorder
    speaking = false
    speechStartedAt = 0
    if (!rec) return
    recorder = null
    const turnId = currentTurnId
    console.info('[mic] speech_end', { turn_id: turnId, parts: parts.length })

    const finalise = () => {
      const type = rec.mimeType || mime || 'audio/webm'
      const blob = new Blob(parts, { type })
      parts = []
      console.info('[mic] finalise', { turn_id: turnId, blob_size: blob.size })
      sendAudio(blob, turnId)
    }
    rec.onstop = finalise
    try {
      if (rec.state !== 'inactive') rec.stop()
      else finalise()
    } catch { finalise() }
  }

  const sendAudio = async (blob: Blob, turnId: string) => {
    if (blob.size === 0) {
      console.warn('[mic] zero-byte blob — skipping', { turn_id: turnId })
      return
    }
    console.info('[mic] sendAudio', { turn_id: turnId, bytes: blob.size, mime: blob.type })
    const arrayBuffer = await blob.arrayBuffer()
    const bytes = new Uint8Array(arrayBuffer)

    const toBase64 = (buf: Uint8Array): string => {
      let binary = ''
      const len = buf.length
      for (let i = 0; i < len; i++) binary += String.fromCharCode(buf[i])
      return btoa(binary)
    }

    const CHUNK = 64 * 1024
    let chunkCount = 0
    for (let i = 0; i < bytes.length; i += CHUNK) {
      const slice = bytes.subarray(i, i + CHUNK)
      bridge.sendAudioChunk(toBase64(slice), turnId)
      chunkCount++
    }
    console.info('[mic] audio_end', { turn_id: turnId, chunks: chunkCount })
    bridge.sendAudioEnd(turnId)
  }

  const tick = () => {
    if (stopped) return
    raf = requestAnimationFrame(tick)

    const energy = rms()
    smoothEnergy += (energy - smoothEnergy) * 0.5
    h.onLevel(Math.min(1, smoothEnergy * 12))

    if (!speaking && armedAt === 0) {
      const rate = smoothEnergy > floor ? FLOOR_UP : FLOOR_DOWN
      floor += (smoothEnergy - floor) * rate
      floor = Math.max(floor, 0.0015)
    }

    const guard = h.isGuarded()
    const threshold = floor * TRIGGER_OVER_FLOOR * (guard ? GUARD_BOOST : 1)
    const release = threshold * RELEASE_RATIO
    const now = performance.now()

    if (!speaking) {
      if (smoothEnergy > threshold) {
        if (armedAt === 0) {
          armedAt = now
          startRecorder(crypto.randomUUID())
        } else if (now - armedAt >= START_MS) {
          speaking = true
          speechStartedAt = armedAt
          lastLoud = now
          console.info('[mic] speech_start', { turn_id: currentTurnId, floor: floor.toFixed(4), threshold: threshold.toFixed(4), energy: smoothEnergy.toFixed(4), guarded: guard })
          h.onSpeechStart()
        }
      } else if (armedAt !== 0) {
        armedAt = 0
        discardRecorder()
      }
    } else {
      if (smoothEnergy > release) lastLoud = now
      const quietFor = now - lastLoud
      const runFor = now - speechStartedAt
      if (quietFor >= SILENCE_MS || runFor >= MAX_MS) {
        armedAt = 0
        endSegment()
      }
    }
  }

  tick()

  return {
    stop: () => {
      stopped = true
      cancelAnimationFrame(raf)
      discardRecorder()
      try { source.disconnect(); void ctx.close() } catch { /* noop */ }
    },
    live: () => !stopped,
  }
}
