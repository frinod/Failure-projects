# Perception Layer Specification

## Overview

The perception layer handles all sensory input. It runs continuously and pushes typed events to the kernel event bus. It never calls the brain directly.

---

## Voice Pipeline

### Architecture

```
Microphone (browser)
    │
    ▼
Voice Activity Detector (browser, local WASM)
    │  onSpeechStart → event bus: speech_start
    │  onSpeechEnd(blob) → queue
    ▼
Utterance Queue (ordered, single-drain)
    │
    ▼
STT Provider (ElevenLabs Scribe / Whisper / browser)
    │
    ▼
Echo Filter (bag-of-words comparison vs current TTS output)
    │
    ▼
Utterance Assembler (accumulate segments, detect sentence end)
    │  onUtterance → event bus: utterance
    │  onPartial → event bus: partial_transcript
    ▼
Wake Word Filter (in dormant mode: only pass if wake word present)
    │
    ▼
Event Bus
```

### Voice Activity Detection

The VAD runs in the browser (WASM or Web Audio API energy detection). It:
- Detects speech onset → fires `speech_start` event immediately (barge-in trigger)
- Captures audio segment when speech ends → queues for transcription
- Reports mic level continuously → drives reactor animation

**Key parameters:**
```typescript
VAD_CONFIG = {
  silenceThresholdMs: 600,     // Quiet gap that ends a segment
  guardThresholdMultiplier: 2, // Raise threshold while JARVIS is speaking
  selfGuardMs: 350,            // Ignore barge-in within 350ms of JARVIS starting
}
```

### Wake Word Detection

Two implementations, auto-selected:

**Porcupine (preferred)**:
- Runs offline in WASM
- "Jarvis" is a built-in keyword
- Requires free Picovoice access key
- Near-zero false positive rate

**Browser SpeechRecognition (fallback)**:
- No key required
- Accepts: "Jarvis", "Jarvys", "Jervis", "Travis", "Java's", "Jarv"
- Higher false positive rate
- Requires Chrome/Edge

### STT Providers

**ElevenLabs Scribe (preferred)**:
- POST audio blob to backend `/stt` endpoint
- Backend calls ElevenLabs API
- Returns transcript JSON
- Requires ElevenLabs API key

**Whisper Local (alternative)**:
- Backend runs Whisper model locally
- No API key required
- Higher latency than Scribe
- Better privacy

**Browser SpeechRecognition (fallback)**:
- Zero setup, zero cost
- Chrome/Edge only
- Unreliable under continuous use (heartbeat watchdog required)
- Audio goes to Google

**Auto-selection**: At boot, the frontend calls `GET /health`. The backend reports `{ stt: bool, tts: bool }` based on available keys. The frontend picks the best available engine.

### Utterance Assembly

Segments from VAD are not utterances. People pause mid-sentence. The assembler:

1. Accumulates segments into a buffer
2. After each segment, decides: is this thought finished?
3. Decision based on: last word (function word = not finished), punctuation, segment count, time since first segment
4. Fires `utterance` event when thought is complete

```python
ASSEMBLER_CONFIG = {
  settle_ms: 250,      # Wait after a finished-looking sentence
  continue_ms: 1600,   # Wait after an unfinished-looking sentence
  max_hold_ms: 6000,   # Never hold longer than this
}
```

### Echo Cancellation

JARVIS hears himself through the microphone. The echo filter:
- Compares heard text against currently-spoken TTS text
- Uses bag-of-words (not string distance — recogniser mangles playback)
- Filters out content words that appear in both
- Always passes override words: "stop", "wait", "cancel", "no", "jarvis"

---

## Camera Pipeline

### Architecture

```
Camera (browser MediaDevices API)
    │
    ├── Live stream → rolling buffer (last N seconds)
    │
    └── On request from backend:
            │  look: capture single frame
            │  watch: capture grid of frames
            ▼
        WebSocket → backend → model
```

### Frame Capture

The camera is in the browser. The backend requests frames via WebSocket:

```
Backend → Browser: { type: 'capture', id, mode: 'look'|'watch', reason, seconds, when }
Browser → Backend: { type: 'reply', id, data: base64, mimeType }
```

**look**: Single JPEG frame, captured immediately.

**watch**: Grid of frames over `seconds` seconds. Frames are composited into a single image (grid layout) with timestamps. The model sees the whole clip as one image.

**past**: Read from the rolling buffer (last N seconds). Only available while the camera blade is open.

### Privacy

- Camera is never on unless the user has opened the camera blade OR JARVIS has been asked to look.
- The hardware indicator light is on whenever the camera is active.
- The interface shows a "looking" indicator with the reason.
- No frames are stored beyond the rolling buffer.
- The rolling buffer is cleared when the camera blade is closed.

---

## Screen Capture

**screenshot.capture**: Takes a screenshot of the current screen or a specific window.

- Uses OS screenshot API (Python `mss` library on backend, or browser `getDisplayMedia`)
- Returns JPEG image
- Effect level: `read_only` (reads screen, changes nothing)
- No continuous capture; single-shot only

---

## OCR

**ocr.extract_text**: Extracts text from an image.

- Uses `pytesseract` (local) or a vision model
- Input: image path or base64 data
- Output: extracted text with confidence scores

---

## Multimodal Input

The perception layer can combine inputs:

```
Voice: "What does this say?" + Camera: [image of text]
→ Combined input: { text: "What does this say?", image: base64 }
→ Routed to a vision-capable model
```

The brain receives a `MultimodalInput` event when both voice and visual input are available for the same turn.
