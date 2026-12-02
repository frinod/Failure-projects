================================================
FILE: README.md
================================================
# J.A.R.V.I.S.

A browser voice assistant with an Iron Man holographic interface. Say
**"Hey Jarvis"**, he wakes, listens, and does real things through your tools —
searches the web, generates images, drives your phone, reads your mail. The face
is a web page (React + Vite + Three.js + custom GLSL). The brain is Claude Code,
run headless as a library.

**The only subscription you need is Claude Code.** No API keys, no OpenAI
account, no cloud bill — the brain runs on your existing Claude Code login, and
the heavy work (the model itself) runs on Anthropic's servers, so even a low-end
laptop only has to draw the interface. **ElevenLabs is an optional add-on** that
gives JARVIS a much better voice and sharper hearing; without it he speaks and
listens through the browser's own speech, and everything still works.

---

## Requirements

**In one line:** a Claude Code subscription, plus two free things every computer
can have — Node.js and Chrome. That's the whole list.

- **Claude Code, installed and logged in** — this is the only account you need.
  Install it with the official method — `npm install -g @anthropic-ai/claude-code`,
  or the platform installer at <https://docs.claude.com/en/docs/claude-code> —
  then run `claude` once and complete login. The bridge reuses that login. **No
  API key**, and usage is billed to your existing Claude account.
- **Node.js 20 or newer** — free, one installer from <https://nodejs.org>. This
  is a Node web app, so it is the one unavoidable tool.
- **Google Chrome or Microsoft Edge**, in a **real browser window** — not an
  embedded preview pane. Preview panes (including the one inside editors and
  Claude Code) block microphone access, so the page loads and looks right but
  never hears you. JARVIS also needs WebGL, which these browsers provide.
- **Optional: an ElevenLabs API key** — a good add-on, not a requirement. It
  gives a better voice and sharper transcription; the free tier is plenty for a
  demo. Without it, everything runs on the browser's own speech.

Run `npm run setup` after cloning and it checks all of this for you, in plain
language.

---

## Quick start

First, install, then start it:

```bash
npm install
npm start          # runs the brain and the face together
```

Then open the URL it prints (http://localhost:5173) in **Chrome**, click **INITIALISE**, and say **“Hey Jarvis”**.

Prefer two terminals? Run them separately instead:

```bash
npm install
```

Terminal 1 — the brain:

```bash
npm run bridge
```

Terminal 2 — the face:

```bash
npm run dev
```

Then open the app in a **real Chrome or Edge window**:

```bash
open http://localhost:5173
```

Click **INITIALISE**, allow the microphone when asked, and say **"Hey Jarvis"**.

> It has to be a real browser window. Embedded preview panes block the
> microphone, so JARVIS will look perfectly alive and simply never respond.

---

## How it works

JARVIS is two processes. The browser is the face and the voice; the bridge is
the brain and the hands.

```
  ┌─ browser (the face) ───────────────┐        ┌─ bridge (the brain) ─────────────┐
  │  "Hey Jarvis" wake word            │        │  Node · bridge/server.mjs        │
  │  local VAD  →  speech to text      │   ws   │  Claude Agent SDK                │
  │  reactor UI (Three.js + GLSL)      │◄─────► │   = Claude Code, headless        │
  │  text to speech                    │  8787  │  spawns your MCP servers         │
  │  heads-up display                  │        │  permission gate (decideTool)    │
  └────────────────────────────────────┘        └──────────────────────────────────┘
```

Everything you see and hear happens in the browser. The bridge is a single Node
process (`bridge/server.mjs`) that runs the **Claude Agent SDK**
(`@anthropic-ai/claude-agent-sdk`) — this spawns the real `claude` CLI as a child
process, so **the brain literally is Claude Code, headless.** They talk over a
WebSocket (plus a few HTTP endpoints) on `ws://localhost:8787`.

**Why a bridge at all?** A browser tab cannot spawn the local stdio MCP servers —
`higgsfield`, `elevenlabs`, `android`, `playwright`, `exa`, `serper`, and the
rest. The bridge can. And because it is the Agent SDK, it authenticates off your
existing Claude Code login: no API key, billed to that same Claude account.

**The model.** `claude-opus-5` at effort `medium` by default. Override with the
`JARVIS_MODEL` and `JARVIS_EFFORT` environment variables. On startup the bridge
prints its choice, e.g. `[jarvis] model claude-opus-5 · effort medium`.

### The voice pipeline

The loop is designed so that nothing silently dies and barge-in feels natural.

- **Detection is local.** An energy-based voice-activity detector
  (`src/lib/vad.ts`) decides when you are speaking. It is instant, cannot quietly
  fail, and is what makes **barge-in** work — speak while JARVIS is talking and he
  stops.
- **Transcription has two tiers, chosen automatically at boot.** The browser asks
  the bridge `/health` and picks the best available:
  - **ElevenLabs key present** → ElevenLabs Scribe, via the bridge `/stt` endpoint.
  - **Nothing configured** → the browser's own `SpeechRecognition` (Chrome/Edge),
    guarded by a heartbeat so it recovers when Chrome throttles it.
- **Speaking** uses the **ElevenLabs voice when a key is present**, and the
  browser's `speechSynthesis` otherwise. If a cloud call fails it falls back to
  the browser voice, and if the OS voice itself is broken it latches over to the
  cloud voice.

So it works with no keys and auto-upgrades when a key appears — there is no flag
to set. Capability detection lives in `src/lib/capabilities.ts`, which probes the
bridge's `GET /health` (returning `{ ok, tts, stt }`, both tracking the
ElevenLabs key) once at boot and picks the engines.

---

## What JARVIS can do

Beyond answering, JARVIS reaches every MCP server in your Claude Code
configuration, and can drive his own interface.

### Your tools

Every server in your `~/.claude.json` is handed to the SDK explicitly. Depending
on what you have installed, that is roughly:

- **Web & search** — `exa`, `serper`, `serpapi`
- **Images & video** — `higgsfield`, `openrouter-image`, `palmier-pro`
- **Voice** — `elevenlabs`
- **Your phone** — `android`
- **The browser** — `playwright`

A few things you can say:

- *"What's happening in AI this week?"*
- *"Generate an image of the Mark VII suit."*
- *"Take a screenshot of my phone."*
- *"Open my GitHub notifications."*

> **Note on account connectors.** Servers you added through your **claude.ai
> account** are not stored on disk, so the bridge cannot see them — it works from
> the servers in `~/.claude.json` (about 14), not the claude.ai ones.

### JARVIS controls the interface

He drives the UI through MCP tools the bridge exposes:

- `ui_theme` — accent, background, per-phase colours
- `ui_reactor` — colour, scale, intensity, spin, and style (`ring` | `sphere` | `wire`), visibility
- `ui_orbit` — put images in orbit around the reactor
- `ui_chrome` — show or hide rails, transcript, badges
- `ui_effect` — `glitch` | `pulse` | `scan` | `shake` | `flash`
- `ui_screen` — clear
- `ui_reset` — back to defaults

So *"make it red, hide the systems list, put that render in orbit"* is a spoken
command.

### The heads-up display

JARVIS authors panels with a `display` tool against a fixed `.hud-*` design
system. The browser sanitises the markup (DOMPurify, a class allowlist and a
strict CSP) before rendering. Rich media works — images, `<video>`, and
YouTube/Vimeo embeds. Remote images and video are fetched **server-side** through
the bridge (`/img` and `/media`, both SSRF-guarded), so hotlink-blocked news
thumbnails still appear and the page never beacons your IP to a host the model
chose.

---

## Controls

| Key / phrase | Does |
|---|---|
| **"Hey Jarvis"** | Wake him |
| **Space** | Talk without the wake word |
| Just speak | Interrupt him mid-sentence (barge-in) |
| **V** | Cycle the browser voice |
| **Escape** | Stand down |
| **D** | Live diagnostics panel |
| **T** | One-line audio self-test |

---

## The boot sequence

Power-up plays a four-beat Iron Man start-up (`src/ui/Boot.tsx`): an
"INITIATING SYSTEM" status bar with a segmented progress bar and boot log; then
concentric reticle rings resolving into "J.A.R.V.I.S"; then a suit schematic;
then the triangular arc reactor lighting up — with a start-up sound under it
(`public/audio/boot-music.mp3`).

---

## Configuration

Everything is optional in bridge mode. Frontend settings live in `.env.local`
(copy `.env.example`); bridge settings are environment variables.

### Bridge

| Variable | Default | Effect |
|---|---|---|
| `JARVIS_BRIDGE_PORT` | `8787` | Port for the WebSocket + HTTP endpoints |
| `JARVIS_MODEL` | `claude-opus-5` | Model to run |
| `JARVIS_EFFORT` | `medium` | Reasoning effort |
| `JARVIS_ALLOW_WRITES` | off | `1` allows effectful tools (see below) |
| `JARVIS_ALLOWED_ORIGINS` | local dev | Extra WebSocket origins to accept |
| `JARVIS_ALLOW_NO_ORIGIN` | off | Accept connections with no `Origin` header |
| `JARVIS_FILE_ROOTS` | — | Roots the `/file` endpoint may serve from |
| `JARVIS_VOICE_ID` | — | ElevenLabs voice id |
| `ELEVENLABS_API_KEY` | — | Optional; enables the ElevenLabs voice + Scribe |

### Frontend (`.env.local`)

| Variable | Effect |
|---|---|
| `VITE_BACKEND` | `bridge` (default) or `direct` |
| `VITE_BRIDGE_URL` | Where to reach the bridge |
| `VITE_TTS_ENGINE` | `system` or `kokoro` |
| `VITE_KOKORO_VOICE` | Voice for the Kokoro engine |
| `VITE_USE_ELEVENLABS` | Force the ElevenLabs voice on |
| `VITE_ANTHROPIC_API_KEY` | Direct mode only |

### Adding an ElevenLabs key

You do not have to touch a flag. Either:

- Set `ELEVENLABS_API_KEY` on the bridge before starting it, **or**
- Add the key to your `elevenlabs` MCP server's env in `~/.claude.json` — the
  bridge reads it from there too.

Either way, `/health` starts reporting the capability, the browser picks it up on
the next boot, and both the voice and transcription upgrade automatically.

---

## Enabling actions

The tool gate starts **read-only**. Search, generation and lookups run freely;
anything effectful — send, tap, delete, install, pay — is denied. Voice is a poor
interface for a confirmation dialog, so the decision is made ahead of time in
`decideTool()` in `bridge/server.mjs`, not at the moment of use. The bridge sets
`settingSources: []`, which makes its own gate the only authority — filesystem
settings and any global `bypassPermissions` cannot override it.

To allow effectful tools (phone, browser driving, sending), run the bridge this
way instead:

```bash
npm run bridge:writes
```

> Read `decideTool()` before you do. *"Hey Jarvis, clean up my downloads folder"*
> means something rather different with writes enabled.

---

## Troubleshooting

**I can't hear him, or he can't hear me.** Press **D** for the diagnostics panel
— it states plainly whether he is hearing you and whether he is producing sound.
Press **T** for a one-line audio self-test.

**No voice at all.** You must be in **Chrome or Edge**, in a **real browser
window** (not an embedded preview), and you must have **allowed the microphone**.

**Bridge not reachable.** Check that `npm run bridge` is still running in its
terminal, and that nothing else is holding port `8787`.

---

## Security

All of this lives in `bridge/server.mjs`:

- The WebSocket accepts only local dev origins (add more with
  `JARVIS_ALLOWED_ORIGINS`).
- `/file`, `/img` and `/media` validate the scheme, confine to allowed roots,
  resolve the real path, and refuse private and loopback addresses (SSRF guard).
- The tool gate (`decideTool`) is default-deny for effectful MCP tools.
- A strict CSP in `index.html`; model-authored panel HTML is sanitised.

---

## Credits & licence

MIT.

The boot sound and any tracks in `public/audio/` ship with the project for the
demo. If you go on to monetise something built on this, clearing the rights to
that audio is your responsibility.



================================================
FILE: index.html
================================================
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="theme-color" content="#01060c" />

    <!--
      Defence in depth behind the sanitiser in src/ui/Panels.tsx.

      Panel markup is written by a model that has just been reading the open
      web, so the thing worth pinning down is `img-src`: a single
      `<img src="https://…">` is a working beacon that reports this machine's
      address to a host of the page author's choosing, and it needs no script to
      fire.

      JARVIS now shows images and video he found on the web, and `img-src` and
      `media-src` stay closed anyway — that is the entire point of the design.
      The sanitiser rewrites every remote URL to a bridge endpoint, and the
      bridge fetches it server-side and streams it back, so the browser only
      ever asks localhost for bytes. Opening these to https: would defeat that
      and hand the beacon straight back. If a thumbnail arrives blank, the
      bridge could not fetch it; it is not this policy.

      `frame-src` is the one exception, and it is one because there is no
      alternative: YouTube and Vimeo will not hand over the media file, so an
      iframe is the only way to play a video result inline. Three hosts, and the
      sanitiser pins the paths within them as well — any other frame is removed
      from the markup before it reaches the DOM, so this line is the second lock
      rather than the only one.

      The bridge itself is framed too, and that is what makes blades work. A
      publisher's X-Frame-Options is a rule enforced against the browser, so an
      article can never be framed from here directly. The bridge fetches it
      server-side and serves it back from localhost:8787, at which point the
      document is ours and there is nothing cross-origin to refuse. Note what is
      NOT relaxed: no publisher's own origin appears here, so only pages that
      have been through the bridge — script-stripped, served under their own
      tight CSP, and sandboxed at the iframe — can be framed at all.

      The rest is loose on purpose, because the voice stack needs it:
      'wasm-unsafe-eval' and 'unsafe-eval' for the ONNX runtime and the inline
      espeak-ng WASM, blob: workers for the wake-word engine and the speech
      model, ws: for both the bridge and Vite's HMR socket, https: for the
      model download and the speech API, and 'unsafe-inline' scripts for the
      React Fast Refresh preamble Vite injects in dev.
    -->
    <meta
      http-equiv="Content-Security-Policy"
      content="
        default-src 'self';
        base-uri 'self';
        object-src 'none';
        frame-src https://www.youtube-nocookie.com https://www.youtube.com https://player.vimeo.com http://localhost:8787 http://127.0.0.1:8787;
        img-src 'self' data: blob: http://localhost:8787 http://127.0.0.1:8787;
        script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:;
        style-src 'self' 'unsafe-inline' https://fonts.googleapis.com;
        font-src 'self' data: https://fonts.gstatic.com;
        connect-src 'self' data: blob: https: ws: wss: http://localhost:8787 http://127.0.0.1:8787;
        worker-src 'self' blob:;
        media-src 'self' data: blob: http://localhost:8787 http://127.0.0.1:8787;
      "
    />

    <title>J.A.R.V.I.S.</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>



================================================
FILE: LICENSE
================================================
MIT License

Copyright (c) 2026 Aditya Dewaskar

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.



================================================
FILE: package.json
================================================
{
  "name": "jarvis",
  "private": true,
  "version": "0.0.0",
  "description": "A browser voice assistant with an Iron Man holographic interface, driven by Claude Code through a small Node bridge.",
  "license": "MIT",
  "type": "module",
  "engines": {
    "node": ">=20"
  },
  "scripts": {
    "start": "node scripts/start.mjs",
    "dev": "vite",
    "build": "tsc -b && vite build",
    "lint": "oxlint",
    "preview": "vite preview",
    "bridge": "node bridge/server.mjs",
    "bridge:writes": "JARVIS_ALLOW_WRITES=1 node bridge/server.mjs",
    "setup": "node scripts/setup.mjs"
  },
  "dependencies": {
    "@anthropic-ai/claude-agent-sdk": "^0.3.220",
    "@anthropic-ai/sdk": "^0.115.0",
    "@mediapipe/tasks-vision": "^1.0.1",
    "@picovoice/porcupine-web": "^4.0.1",
    "@picovoice/web-voice-processor": "^4.0.10",
    "@react-three/drei": "^10.7.7",
    "@react-three/fiber": "^9.7.0",
    "@react-three/postprocessing": "^3.0.4",
    "dompurify": "^3.4.12",
    "framer-motion": "^12.43.0",
    "kokoro-js": "^1.2.1",
    "react": "^19.2.8",
    "react-dom": "^19.2.8",
    "three": "^0.185.1",
    "ws": "^8.21.1",
    "zod": "^4.4.3",
    "zustand": "^5.0.14"
  },
  "devDependencies": {
    "@types/dompurify": "^3.0.5",
    "@types/node": "^24.13.3",
    "@types/react": "^19.2.17",
    "@types/react-dom": "^19.2.3",
    "@types/three": "^0.185.3",
    "@types/ws": "^8.18.1",
    "@vitejs/plugin-react": "^6.0.4",
    "oxlint": "^1.75.0",
    "tsx": "^4.23.1",
    "typescript": "~6.0.2",
    "vite": "^8.2.0"
  }
}



================================================
FILE: tsconfig.app.json
================================================
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.app.tsbuildinfo",
    "target": "es2023",
    "lib": ["ES2023", "DOM"],
    "module": "esnext",
    "types": ["vite/client"],
    "allowArbitraryExtensions": true,
    "skipLibCheck": true,

    /* Bundler mode */
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "verbatimModuleSyntax": true,
    "moduleDetection": "force",
    "noEmit": true,
    "jsx": "react-jsx",

    /* Linting */
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "erasableSyntaxOnly": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["src"]
}



================================================
FILE: tsconfig.json
================================================
{
  "files": [],
  "references": [
    { "path": "./tsconfig.app.json" },
    { "path": "./tsconfig.node.json" }
  ]
}



================================================
FILE: tsconfig.node.json
================================================
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.node.tsbuildinfo",
    "target": "es2023",
    "lib": ["ES2023"],
    "types": ["node"],
    "skipLibCheck": true,

    /* Bundler mode */
    "module": "nodenext",
    "allowImportingTsExtensions": true,
    "verbatimModuleSyntax": true,
    "moduleDetection": "force",
    "noEmit": true,

    /* Linting */
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "erasableSyntaxOnly": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["vite.config.ts"]
}



================================================
FILE: vite.config.ts
================================================
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Honour PORT so a second instance can run alongside the first. The bridge
    // only accepts sockets from localhost:5173-5199, so stay inside that range
    // or set JARVIS_ALLOWED_ORIGINS to match.
    port: Number(process.env.PORT) || 5173,
  },
  optimizeDeps: {
    // kokoro-js pulls in `phonemizer`, which carries espeak-ng as inline WASM.
    // Vite's dependency pre-bundler rewrites that initialisation and the
    // language table ends up empty — the symptom is
    // `Invalid language identifier: "en". Should be one of: .` at generate()
    // time, long after the model has loaded successfully. Serving these
    // untouched fixes it.
    exclude: ['kokoro-js', 'phonemizer', '@huggingface/transformers'],
  },
})



================================================
FILE: .env.example
================================================
# JARVIS — example environment file
# ===================================================================
# EVERYTHING HERE IS OPTIONAL in the default (bridge) mode. JARVIS runs
# perfectly with an empty file — the bridge authenticates off your Claude Code
# login, and voice input and output both fall back to the browser's own speech.
# Copy this to .env.local, and add only what you actually want to change.
#
# The one line worth adding is ELEVENLABS_API_KEY, down in the BRIDGE section:
# it gives you a much better voice and Scribe transcription. The free tier is
# plenty for a demo. Never commit a real key.
#
# Two audiences read these variables:
#   - the BRIDGE (the Node server, bridge/server.mjs) reads the JARVIS_* and
#     ELEVENLABS_API_KEY variables from its shell environment.
#   - the FRONTEND (the Vite app) reads the VITE_* variables from .env.local.
# Only VITE_-prefixed values ever reach the browser.


# ===================================================================
# BRIDGE (the server) — read from the shell that runs `npm run bridge`
# ===================================================================
# These are shown with their defaults. Leave them unset to accept the default.

# Port the bridge listens on (WebSocket + a few HTTP endpoints). Default 8787.
# If you change it, change VITE_BRIDGE_URL to match.
# JARVIS_BRIDGE_PORT=8787

# The model the bridge asks Claude Code to run. Default claude-opus-5.
# JARVIS_MODEL=claude-opus-5

# Reasoning effort. Default medium.
# JARVIS_EFFORT=medium

# Allow effectful tools (send, tap, delete, install, pay). Off by default, so
# JARVIS can look at anything and change nothing. `npm run bridge:writes` sets
# this to 1 for you — read the decideTool gate in bridge/server.mjs first.
# JARVIS_ALLOW_WRITES=0

# Extra browser origins allowed to open the agent WebSocket, comma separated.
# Local dev origins are already allowed; add others only if you serve the app
# from a different address. Default: none.
# JARVIS_ALLOWED_ORIGINS=

# Allow clients that send no Origin header at all (curl, scripts, native apps).
# Off by default, because that is also what local malware looks like. Default 0.
# JARVIS_ALLOW_NO_ORIGIN=0

# Extra directories the bridge's /file endpoint may serve from, comma separated.
# Your home directory and the system temp directory are always included; this is
# for anything outside them, such as an external drive of footage. Default: none.
# JARVIS_FILE_ROOTS=

# ElevenLabs voice id for the bridge's own speech endpoint. Default: George.
# JARVIS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb

# ElevenLabs API key. Optional. With it, JARVIS speaks in the ElevenLabs voice
# and transcribes with ElevenLabs Scribe; without it, everything still works on
# the browser's own speech. If you already have an elevenlabs MCP server in
# ~/.claude.json, the bridge reads the key from there and you can leave this
# blank. Default: none.
# ELEVENLABS_API_KEY=


# ===================================================================
# FRONTEND (Vite) — put these in .env.local
# ===================================================================

# Which brain the browser talks to. Default bridge.
#   bridge — talk to the local bridge (recommended). No API key, and every MCP
#            server in your Claude Code config is available.
#   direct — the browser calls the Claude API itself. Needs VITE_ANTHROPIC_API_KEY.
# VITE_BACKEND=bridge

# Where the bridge listens. Keep the port in step with JARVIS_BRIDGE_PORT above.
# Default ws://localhost:8787.
# VITE_BRIDGE_URL=ws://localhost:8787

# Browser text-to-speech engine, used when no ElevenLabs voice is active.
# Default system.
#   system — the browser's built-in speechSynthesis. Instant, on-device.
#   kokoro — a neural voice running in the browser. Better sound, slower to start.
# VITE_TTS_ENGINE=system

# Which Kokoro voice, when VITE_TTS_ENGINE=kokoro. Default bm_george.
# VITE_KOKORO_VOICE=bm_george

# Prefer the ElevenLabs voice from the browser when a key is available.
# Default false.
# VITE_USE_ELEVENLABS=false

# Anthropic API key — DIRECT MODE ONLY. Required if and only if
# VITE_BACKEND=direct, and it ships to the browser, so use it only for a local
# demo. The default bridge mode never reads it. Default: none.
# VITE_ANTHROPIC_API_KEY=



================================================
FILE: .oxlintrc.json
================================================
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}



================================================
FILE: bridge/chrome.mjs
================================================
import { createSdkMcpServer, tool } from '@anthropic-ai/claude-agent-sdk'
import { z } from 'zod'
import { createConnection } from 'node:net'
import { readdir, stat } from 'node:fs/promises'
import { userInfo } from 'node:os'
import { join } from 'node:path'

/**
 * JARVIS's hands on your actual browser.
 *
 * Not Playwright. Playwright drives a fresh automation profile: no cookies, no
 * sessions, and a fingerprint that the sites worth visiting recognise on sight
 * — you land on a login wall or a bot check, which is exactly where a voice
 * assistant is least able to help. The browser already sitting on the desk has
 * none of those problems. It is signed in to everything, it looks like a person
 * because it is one, and the pages it can reach are the pages the user actually
 * cares about.
 *
 * Reaching it is the interesting part.
 *
 * The Claude for Chrome extension already speaks to a local process — that is
 * how Claude Code's own browser tools work. The chain is:
 *
 *   Chrome extension  (fcoeoabgfenejglbffodgkkbkcdhcgfn)
 *        ↕  Chrome Native Messaging: 4-byte little-endian length + JSON
 *   chrome-native-host
 *        ↕  Unix socket: /tmp/claude-mcp-browser-bridge-<user>/<pid>.sock
 *   whoever connects  ← this file
 *
 * What Claude Code normally does at that last step is detour through
 * `wss://bridge.claudeusercontent.com`, matching the CLI and the extension by
 * user id and OAuth token in Anthropic's cloud. That hop is the source of most
 * of the "Browser extension is not connected" reports: the socket underneath is
 * healthy and the bridge above it simply fails to authenticate, with no
 * fallback to the socket that was working all along.
 *
 * We are on the same machine as the socket, so we skip the round trip to
 * Virginia entirely and connect to it directly. Nothing about the browser side
 * changes — the extension does not know or care who is on the other end of its
 * native host.
 *
 * The cost of going under a private interface is that it can move. Everything
 * that could break is therefore soft: the socket is re-discovered on every
 * reconnect rather than pinned, an unreachable extension is reported to the
 * model as a plain sentence instead of thrown, and no tool here is required for
 * the rest of JARVIS to work.
 */

/**
 * Where the native host puts its socket.
 *
 * `userInfo().username` rather than $USER, which is unset under launchd — and a
 * bridge started from a login item is exactly the case where a wrong guess
 * would look like the extension being uninstalled.
 */
const SOCKET_DIR = `/tmp/claude-mcp-browser-bridge-${userInfo().username}`

/**
 * How long a single browser action may take.
 *
 * Generous because these are real page loads on a real network, and the failure
 * we are avoiding is not a slow answer but a promise that never settles and
 * silently wedges the turn. A navigation to a heavy site genuinely can take
 * fifteen seconds; a screenshot of it takes a couple more.
 */
const CALL_TIMEOUT_MS = 45_000

/** Connecting to a socket on the same machine either works at once or is dead. */
const CONNECT_TIMEOUT_MS = 3_000

/**
 * Find the socket to talk to.
 *
 * The name carries the native host's pid, so it changes every time Chrome
 * restarts and the old file is left behind — picking the wrong one gives a
 * connection that opens successfully and then answers nothing, which is the
 * most confusing failure available. Newest by modification time is the live one.
 *
 * `0.sock` is deliberately deprioritised: it is a symlink some builds create
 * and then fail to update across a Chrome restart, so it is the single most
 * likely file here to be pointing at a host that no longer exists. It is still
 * accepted as a last resort, because on some setups it is all there is.
 */
async function findSocket() {
  let names
  try {
    names = await readdir(SOCKET_DIR)
  } catch {
    return null
  }
  const candidates = []
  for (const name of names) {
    if (!name.endsWith('.sock')) continue
    const path = join(SOCKET_DIR, name)
    try {
      const info = await stat(path)
      candidates.push({ path, at: info.mtimeMs, fallback: name === '0.sock' })
    } catch {
      /* vanished between readdir and stat — a restart mid-scan */
    }
  }
  if (!candidates.length) return null
  candidates.sort((a, b) => a.fallback - b.fallback || b.at - a.at)
  return candidates[0].path
}

/**
 * One connection, one request in flight.
 *
 * The wire protocol carries no request id — a reply is simply the next frame —
 * so two overlapping calls would be indistinguishable and the answers could be
 * handed to the wrong caller. Serialising is not a performance compromise here:
 * the browser is a single visible window doing one thing at a time, and the
 * model is watching each result before deciding the next action anyway.
 */
class ChromeLink {
  constructor() {
    this.socket = null
    this.path = null
    /** Tail of the current request chain, so calls queue rather than collide. */
    this.chain = Promise.resolve()
    /** Bytes received but not yet forming a whole frame. */
    this.buffer = Buffer.alloc(0)
    /** Resolver for the frame we are currently waiting on. */
    this.waiting = null
  }

  /** Drop the connection and forget it, so the next call re-discovers. */
  reset(err) {
    const pending = this.waiting
    this.waiting = null
    this.buffer = Buffer.alloc(0)
    if (this.socket) {
      this.socket.removeAllListeners()
      this.socket.destroy()
      this.socket = null
    }
    this.path = null
    if (pending) pending.reject(err ?? new Error('browser connection closed'))
  }

  /** Pull whole frames out of the byte stream and hand them to the waiter. */
  onData(chunk) {
    this.buffer = Buffer.concat([this.buffer, chunk])
    for (;;) {
      if (this.buffer.length < 4) return
      const length = this.buffer.readUInt32LE(0)
      // A frame larger than this is a desynchronised stream, not a big reply —
      // reading it would mean waiting for bytes that are never coming.
      if (length > 64 * 1024 * 1024) {
        this.reset(new Error('browser sent a malformed frame'))
        return
      }
      if (this.buffer.length < 4 + length) return
      const body = this.buffer.subarray(4, 4 + length)
      this.buffer = this.buffer.subarray(4 + length)
      const waiter = this.waiting
      this.waiting = null
      if (!waiter) continue // unsolicited frame; nothing asked for it
      try {
        waiter.resolve(JSON.parse(body.toString('utf8')))
      } catch (err) {
        waiter.reject(new Error(`unreadable reply from the browser: ${err.message}`))
      }
    }
  }

  async ensureConnected() {
    if (this.socket && !this.socket.destroyed) return
    const path = await findSocket()
    if (!path) {
      throw new Error(
        'The Claude browser extension is not running on this machine. ' +
          'Open Chrome with the Claude extension enabled, then try again.',
      )
    }
    await new Promise((resolve, reject) => {
      const socket = createConnection(path)
      const timer = setTimeout(() => {
        socket.destroy()
        reject(new Error('the browser extension did not accept a connection'))
      }, CONNECT_TIMEOUT_MS)

      socket.once('connect', () => {
        clearTimeout(timer)
        this.socket = socket
        this.path = path
        socket.on('data', (chunk) => this.onData(chunk))
        // Both of these mean the same thing to us: whatever we were waiting for
        // is not coming, and the next call must dial again from scratch. The
        // native host dies with Chrome, so this fires on every browser restart.
        socket.on('error', (err) => this.reset(err))
        socket.on('close', () => this.reset(new Error('the browser disconnected')))
        resolve()
      })
      socket.once('error', (err) => {
        clearTimeout(timer)
        reject(err)
      })
    })
  }

  /** Send one framed message and wait for exactly one framed reply. */
  async request(message) {
    await this.ensureConnected()
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        // A timed-out call leaves the stream ambiguous — a late reply would be
        // read as the answer to whatever runs next — so the connection goes
        // rather than being reused.
        this.reset(new Error('the browser did not answer in time'))
      }, CALL_TIMEOUT_MS)

      this.waiting = {
        resolve: (value) => {
          clearTimeout(timer)
          resolve(value)
        },
        reject: (err) => {
          clearTimeout(timer)
          reject(err)
        },
      }

      const body = Buffer.from(JSON.stringify(message), 'utf8')
      const header = Buffer.alloc(4)
      header.writeUInt32LE(body.length, 0)
      this.socket.write(Buffer.concat([header, body]), (err) => {
        if (err) {
          this.reset(err)
        }
      })
    })
  }

  /**
   * Run one extension tool. Queued behind whatever is already running.
   *
   * A dropped connection is retried exactly once, because the overwhelmingly
   * common cause is a socket that went stale while JARVIS was idle — Chrome was
   * restarted between two questions — and re-dialling silently is much better
   * than telling the user their browser is unavailable when it is sitting right
   * there. A second failure is real and is reported.
   */
  call(name, args) {
    const run = async () => {
      const message = { method: 'execute_tool', params: { tool: name, args: args ?? {} } }
      try {
        return await this.request(message)
      } catch (err) {
        this.reset()
        return await this.request(message)
      }
    }
    // Chained on the tail whether or not the previous call succeeded, so one
    // failure cannot stall every later call behind a rejected promise.
    const result = this.chain.then(run, run)
    this.chain = result.then(
      () => undefined,
      () => undefined,
    )
    return result
  }
}

const link = new ChromeLink()

/**
 * Turn a native-host reply into an MCP result.
 *
 * The happy path already carries MCP-shaped content blocks — text and images,
 * exactly what the extension's own tools return — so those pass through
 * untouched rather than being stringified and re-parsed. Errors arrive as
 * `{ error: { content } }` and become an MCP error, which is what puts them in
 * front of the model as something to react to rather than as a silent nothing.
 */
function toResult(reply) {
  if (!reply || typeof reply !== 'object') {
    return { isError: true, content: [{ type: 'text', text: 'The browser returned nothing.' }] }
  }
  if (reply.error) {
    const detail = reply.error.content ?? reply.error.message ?? reply.error
    return {
      isError: true,
      content: [{ type: 'text', text: typeof detail === 'string' ? detail : JSON.stringify(detail) }],
    }
  }
  const content = reply.result?.content
  if (Array.isArray(content)) return { content: clean(content) }
  if (typeof content === 'string') return { content: [{ type: 'text', text: content }] }
  return { content: [{ type: 'text', text: JSON.stringify(reply.result ?? reply) }] }
}

/**
 * Translate an image block from the Anthropic wire format into the MCP one.
 *
 * The extension answers a screenshot with the shape the Messages API uses —
 * `{ type: 'image', source: { type: 'base64', media_type, data } }` — because
 * that is what its own caller feeds straight back to the model. MCP wants the
 * flatter `{ type: 'image', data, mimeType }`, and the Agent SDK validates it:
 * a block carrying neither `data` nor `mimeType` is rejected outright.
 *
 * The result was a screenshot that took a perfectly good picture and then
 * failed, with an error about malformed data that pointed at the page rather
 * than at the two field names between it and working. Both shapes are accepted
 * here, because being liberal about which one arrives costs nothing and this is
 * a private protocol that is free to change again.
 */
function normaliseImage(block) {
  if (typeof block?.data === 'string' && block.mimeType) return block
  const src = block?.source
  if (src && typeof src.data === 'string') {
    return {
      type: 'image',
      data: src.data,
      mimeType: src.media_type ?? src.mimeType ?? 'image/png',
    }
  }
  // Not an image we can hand on. Say so as text rather than passing through a
  // block the SDK will reject — a described failure beats a rejected turn.
  return {
    type: 'text',
    text: 'The browser returned an image in a form this bridge could not read.',
  }
}

/**
 * Strip the extension's own coaching out of its results.
 *
 * Every reply carries a <system-reminder> urging the caller to batch its next
 * actions through `browser_batch`. That advice is addressed to Claude Code's
 * browser harness, not to this one — we deliberately expose a narrower, named
 * set of tools so the permission gate can reason about them, and `browser_batch`
 * is not among them. Left in, it is an instruction arriving through a tool
 * result telling the model to call something that does not exist, which costs a
 * failed tool call and a confused turn every single time.
 *
 * More generally: what comes back from here is data about a web page the user
 * asked about, and text inside it does not get to direct the assistant.
 */
function clean(content) {
  const stripped = content
    .map((block) => {
      if (block?.type === 'image') return normaliseImage(block)
      if (block?.type !== 'text' || typeof block.text !== 'string') return block
      const text = block.text.replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, '').trim()
      return text ? { ...block, text } : null
    })
    .filter(Boolean)
  // Never hand back an empty result: a tool that returns nothing at all reads
  // to the model as a tool that failed silently.
  return stripped.length ? stripped : [{ type: 'text', text: 'Done.' }]
}

/**
 * The tab JARVIS is working in.
 *
 * Remembered here rather than threaded through the model, because making the
 * model carry it is both unreliable and pointless. Unreliable: it is a
 * ten-digit integer that has to survive being read out of one tool result and
 * written into the next, and the failure mode when it does not is the useless
 * "No tab available". Pointless: there is one visible browser window and the
 * user is looking at it — "the tab" is not ambiguous to anybody except the
 * protocol.
 *
 * Cleared whenever the extension says the tab is gone, so a tab the user closed
 * by hand costs one retry rather than an unusable browser.
 */
let activeTab = null

/** Pull a usable tabId out of a tabs_context reply. */
function readTab(reply) {
  const blocks = reply?.result?.content
  if (!Array.isArray(blocks)) return null
  for (const block of blocks) {
    if (block?.type !== 'text' || typeof block.text !== 'string') continue
    // The first block is JSON; the ones after it are the same thing in prose.
    try {
      const parsed = JSON.parse(block.text)
      const tab = parsed?.availableTabs?.[0]?.tabId
      if (typeof tab === 'number') return tab
    } catch {
      const m = /"?tabId"?[:\s]+(\d{3,})/.exec(block.text)
      if (m) return Number(m[1])
    }
  }
  return null
}

/**
 * Wait until the tab is actually showing the page we asked for.
 *
 * `navigate` returns as soon as the navigation is *accepted*, not when the
 * document is ready — and, worse, the tab context it hands back reports the new
 * URL immediately while the page underneath is still the old one. So the
 * obvious check is the one that does not work: the URL agrees with you while
 * the content lies. Measured, reading straight after a navigate returned the
 * previous page in full, which for a voice assistant means confidently
 * answering a question about the wrong article.
 *
 * The reliable signal is the reader's own view of where it is: get_page_text
 * prints a `URL:` line describing the document it actually parsed. When that
 * line agrees with the target, the page really has landed.
 */
const SETTLE_TRIES = 16
const SETTLE_GAP_MS = 400

/** Same page? Compared on origin + path, since fragments and trailing slashes
 *  differ freely between what you ask for and what you get. */
function samePage(a, b) {
  try {
    const x = new URL(a)
    const y = new URL(b)
    return (
      x.host.replace(/^www\./, '') === y.host.replace(/^www\./, '') &&
      x.pathname.replace(/\/$/, '') === y.pathname.replace(/\/$/, '')
    )
  } catch {
    return false
  }
}

async function settle(tab, target) {
  for (let i = 0; i < SETTLE_TRIES; i++) {
    let reply
    try {
      reply = await link.call('get_page_text', { tabId: tab, max_chars: 200 })
    } catch {
      return // the browser went away; the caller's own error path will say so
    }
    const blocks = reply?.result?.content
    const text = Array.isArray(blocks)
      ? blocks.map((b) => (typeof b?.text === 'string' ? b.text : '')).join('\n')
      : ''
    const at = /^URL:\s*(\S+)/m.exec(text)
    if (at && samePage(at[1], target)) return
    await new Promise((r) => setTimeout(r, SETTLE_GAP_MS))
  }
}

/** The tab to act on: the one named, the one we remember, or a fresh one. */
async function resolveTab(given) {
  if (given !== undefined && given !== null && `${given}`.trim() !== '') {
    const asked = Number(given)
    if (Number.isFinite(asked)) return asked
  }
  if (activeTab !== null) return activeTab
  const reply = await link.call('tabs_context_mcp', { createIfEmpty: true })
  activeTab = readTab(reply)
  return activeTab
}

/**
 * Every tool here is the same two lines; only the name and the schema differ.
 *
 * `needsTab` is false only for the handful that address the browser rather than
 * a page — listing tabs, opening one — which are also the ones that would
 * deadlock if resolving a tab called them.
 */
function forward(name, { needsTab = true } = {}) {
  return async (args) => {
    try {
      let sent = args ?? {}
      if (needsTab) {
        const tab = await resolveTab(sent.tabId)
        sent = tab === null ? sent : { ...sent, tabId: tab }
      }
      let reply = await link.call(name, sent)
      // The tab we remembered has gone — the user closed it, or Chrome was
      // restarted under us. Forget it and try once with a fresh one before
      // reporting a browser that is actually working fine.
      if (needsTab && reply?.error && /no tab available/i.test(JSON.stringify(reply.error))) {
        activeTab = null
        const tab = await resolveTab(undefined)
        if (tab !== null) reply = await link.call(name, { ...(args ?? {}), tabId: tab })
      }
      return toResult(reply)
    } catch (err) {
      // Plainly worded because it may well be spoken. The model is told what to
      // do about it, since it is the only one that can act.
      return {
        isError: true,
        content: [
          {
            type: 'text',
            text:
              `Could not reach the browser: ${err?.message ?? err}. ` +
              'Tell the user their browser is not available and carry on without it.',
          },
        ],
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Schemas
//
// Loose in the same way ui.mjs is loose, and for the same reason: a turn that
// fails because a coordinate arrived as a string is a turn the user watched
// break. Anything the extension will tolerate, we pass along.
// ---------------------------------------------------------------------------

/**
 * Which tab to act on.
 *
 * Numeric, and the extension means it: these ids are large integers and a
 * string form is not accepted. It is also not optional in the way an
 * ergonomically designed API would make it — omit it and every acting tool
 * answers "No tab available", including immediately after a tab group has been
 * created. Both facts were learned the way facts about undocumented protocols
 * usually are.
 *
 * So the schema says "optional" and means it, but the optionality is provided
 * by us rather than by the extension: see resolveTab. The model is free to name
 * a tab when it has a reason to, and free to ignore the concept entirely when
 * it does not, which is most of the time.
 */
const tabId = z
  .union([z.number(), z.string()])
  .optional()
  .catch(undefined)
  .describe(
    'Which tab to act on — a numeric tabId from chrome_tabs. Omit it and the ' +
      'tab JARVIS is already working in is used, opening one if there is none.',
  )

const NAVIGATE_DESCRIPTION = `Open a URL in the user's own Chrome.

This is their real browser, so every site they are signed in to is already
signed in — mail, calendar, dashboards, anything behind a login. That is the
whole reason to use this rather than fetching a page yourself.

Use it when the answer lives behind a login, when a page has to be *seen*, or
when the user says to open something. For a public page you only need to read,
searching or fetching is faster and does not disturb what is on their screen.

Opening a page is visible to the user — a tab appears and loads in front of
them. Do not open things speculatively.`

const READ_PAGE_DESCRIPTION = `Read the structure of the current page as an accessibility tree.

Every interactive element comes back tagged [ref_N], and those refs are what
chrome_click and chrome_form_input take. So this is the tool you call before
acting on a page, and the reliable way to find out what is actually on it.

Prefer this over a screenshot when you want to know what a page says or what can
be clicked. Use chrome_page_text instead when you only want the prose.`

/**
 * @param {{ allowWrites: boolean }} options
 */
export function chromeServer({ allowWrites }) {
  const tools = [
    tool(
      'chrome_status',
      'Check whether the user\'s browser is reachable, and which tabs exist. ' +
        'Call this first if a browser action has just failed, so you can tell ' +
        'the user whether the problem is the browser or the page.',
      {},
      async () => {
        const path = await findSocket()
        if (!path) {
          return {
            content: [
              {
                type: 'text',
                text:
                  'The browser extension is not running. Chrome may be closed, ' +
                  'or the Claude extension may be disabled.',
              },
            ],
          }
        }
        return forward('tabs_context_mcp', { needsTab: false })({ createIfEmpty: false })
      },
    ),

    tool(
      'chrome_tabs',
      'List the browser tabs JARVIS can act on, with their origins. Origins ' +
        'only — page titles are written by the page and are not trustworthy.',
      {
        createIfEmpty: z
          .boolean()
          .optional()
          .catch(undefined)
          .describe('Open a fresh tab if there is nothing to act on yet. Default false.'),
      },
      forward('tabs_context_mcp', { needsTab: false }),
    ),

    tool(
      'chrome_navigate',
      NAVIGATE_DESCRIPTION,
      {
        url: z
          .string()
          .describe('Absolute URL, or "back" / "forward" to move through history.'),
        tabId,
      },
      async (args) => {
        const out = await forward('navigate')(args)
        if (out.isError) return out
        // Do not hand back until the page is really there. Everything the model
        // does next — reading it, screenshotting it, answering about it — is
        // wrong if it runs against the document this one replaced.
        const url = String(args.url ?? '')
        if (/^https?:\/\//i.test(url)) {
          await settle(await resolveTab(args.tabId), url)
        } else {
          // back / forward: no target to compare against, so just let it breathe.
          await new Promise((r) => setTimeout(r, 700))
        }
        return out
      },
    ),

    tool(
      'chrome_read_page',
      READ_PAGE_DESCRIPTION,
      {
        tabId,
        filter: z
          .enum(['interactive', 'all'])
          .optional()
          .catch(undefined)
          .describe('interactive = only things that can be clicked or typed into.'),
        max_chars: z
          .union([z.number(), z.string()])
          .optional()
          .catch(undefined)
          .describe('Cap the tree size. Large pages are worth capping.'),
      },
      forward('read_page'),
    ),

    tool(
      'chrome_page_text',
      'Get the visible text of the current page — the article, the message, ' +
        'the readout. This is the fastest way to answer "what does it say".',
      {
        tabId,
        max_chars: z.union([z.number(), z.string()]).optional().catch(undefined),
      },
      forward('get_page_text'),
    ),

    tool(
      'chrome_find',
      'Find an element by describing it in plain words, e.g. "the search box". ' +
        'This one runs a model inside the extension, so some Claude accounts ' +
        'cannot use it at all and it fails with a permission error. When that ' +
        'happens do not retry it — use chrome_read_page, which returns the same ' +
        'refs by reading the page directly and always works.',
      {
        query: z.string().describe('What to look for, described naturally.'),
        tabId,
      },
      forward('find'),
    ),

    tool(
      'chrome_screenshot',
      'Take a picture of what is on the page right now. Use it when the ' +
        'answer is visual, or when the user asks what something looks like — ' +
        'and put the result on the display rather than describing it.',
      { tabId },
      async (args) => forward('computer')({ action: 'screenshot', ...args }),
    ),

    tool(
      'chrome_scroll',
      'Scroll the page to bring more of it into view. A read that happens to ' +
        'move the page, not an action on it.',
      {
        direction: z.enum(['up', 'down', 'left', 'right']).catch('down'),
        amount: z.union([z.number(), z.string()]).optional().catch(undefined),
        tabId,
      },
      async (args) =>
        forward('computer')({
          action: 'scroll',
          scroll_direction: args.direction ?? 'down',
          scroll_amount: args.amount ?? 3,
          coordinate: [400, 400],
          tabId: args.tabId,
        }),
    ),

    tool(
      'chrome_console',
      'Read console output from the page. For diagnosing a site that is ' +
        'misbehaving, not for ordinary browsing.',
      {
        tabId,
        onlyErrors: z.boolean().optional().catch(undefined),
        limit: z.union([z.number(), z.string()]).optional().catch(undefined),
      },
      forward('read_console_messages'),
    ),

    tool(
      'chrome_network',
      'List network requests the page made, or fetch one response body by id.',
      {
        tabId,
        urlPattern: z.string().optional().catch(undefined),
        requestId: z.string().optional().catch(undefined),
        limit: z.union([z.number(), z.string()]).optional().catch(undefined),
      },
      forward('read_network_requests'),
    ),
  ]

  /**
   * The acting half.
   *
   * These are withheld by default, and the reason is specific to what this
   * server is: it is pointed at a browser that is signed in to the user's mail,
   * their bank and their employer. A misheard sentence that merely reads a page
   * is a wasted turn; a misheard sentence that clicks a button on a page that
   * is already authenticated is something else. The gate is the same one the
   * rest of the bridge uses, so a user who has decided to trust it turns both
   * on together.
   */
  if (allowWrites) {
    tools.push(
      tool(
        'chrome_click',
        'Click something on the page. Take the ref from chrome_read_page or ' +
          'chrome_find rather than guessing coordinates. Say what you are ' +
          'about to do before doing anything irreversible.',
        {
          ref: z.string().optional().catch(undefined).describe('A ref_N from chrome_read_page.'),
          coordinate: z
            .array(z.number())
            .optional()
            .catch(undefined)
            .describe('[x, y] fallback when there is no ref.'),
          tabId,
        },
        async (args) => forward('computer')({ action: 'left_click', ...args }),
      ),

      tool(
        'chrome_type',
        'Type text into whatever is focused. Click the field first.',
        { text: z.string(), tabId },
        async (args) => forward('computer')({ action: 'type', ...args }),
      ),

      tool(
        'chrome_key',
        'Press a key or chord, e.g. "Return", "Escape", "cmd+a".',
        { text: z.string().describe('The key to press.'), tabId },
        async (args) => forward('computer')({ action: 'key', ...args }),
      ),

      tool(
        'chrome_form_input',
        'Set the value of a form field directly — more reliable than typing ' +
          'for selects, checkboxes and long values.',
        {
          ref: z.string().describe('A ref_N from chrome_read_page.'),
          value: z.union([z.string(), z.number(), z.boolean()]),
          tabId,
        },
        forward('form_input'),
      ),

      tool(
        'chrome_new_tab',
        'Open a fresh blank tab and work in it from now on.',
        {},
        async (args) => {
          const out = await forward('tabs_create_mcp', { needsTab: false })(args)
          // Whatever was just opened is what the next action should land in.
          activeTab = null
          return out
        },
      ),

      tool(
        'chrome_close_tab',
        'Close a tab by id.',
        {
          tabId: z
            .union([z.number(), z.string()])
            .describe('The numeric tabId to close, from chrome_tabs.'),
        },
        async (args) => {
          const out = await forward('tabs_close_mcp', { needsTab: false })(args)
          if (Number(args.tabId) === activeTab) activeTab = null
          return out
        },
      ),
    )
  }

  return createSdkMcpServer({
    name: 'jarvis_chrome',
    version: '1.0.0',
    instructions:
      "The user's own Chrome, already signed in to everything they use. " +
      'Reach for it when the answer is behind a login or has to be seen on a ' +
      'real page. Reading is free; acting on a page is not, so say what you ' +
      'are doing before you do anything that changes something.',
    // Behind tool search the model would never think to look, and "open my
    // GitHub notifications" would quietly become a web search instead.
    alwaysLoad: true,
    tools,
  })
}

/** Whether the extension looks reachable, for the boot log. */
export async function chromeAvailable() {
  return (await findSocket()) !== null
}



================================================
FILE: bridge/net.mjs
================================================
// The outbound side of the bridge, and the gate in front of it.
//
// This process — unlike a browser tab — can reach the user's LAN, their
// router's admin page and cloud metadata endpoints, and everything it fetches
// is fetched at a URL some model chose while reading the open web. So every
// outbound request goes through here, and here is an SSRF gate first and a
// fetch second.
//
// It lives in its own file because there are now two callers with genuinely
// different jobs — the media proxy that streams bytes to an <img> or <video>,
// and the page proxy that reads whole documents — and the one thing neither of
// them may be allowed to reimplement is the gate.
//
// Built on the low-level http/https clients rather than fetch() on purpose: it
// needs a per-connection DNS hook to stop rebinding, manual control of every
// redirect hop, and a body it can stream and cut off mid-flight.

import { request as httpRequest } from 'node:http'
import { request as httpsRequest } from 'node:https'
import { lookup as dnsLookup } from 'node:dns'
import { isIP } from 'node:net'

/** A redirect chain longer than this is a loop or a game, not a CDN. */
export const MAX_REDIRECTS = 4

/**
 * A perfectly ordinary desktop browser, which is the entire point: the hosts we
 * are fetching from serve placeholders to anything that looks automated, and a
 * thumbnail that 403s is the bug we are here to fix. No Referer is sent and the
 * browser's own cookies never come near this, so nothing about the user leaks
 * upstream beyond the fact that some machine asked for a public page.
 */
export const PROXY_UA =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36' +
  ' (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36'

/**
 * Hostnames refused before a packet moves.
 *
 * `.local` is mDNS — every printer, NAS and Home Assistant box on the network
 * answers to it — and `.internal` / `.home.arpa` are the same idea by
 * convention. These never name anything on the public web, so a request for one
 * is either confused or hostile.
 */
const BLOCKED_HOSTNAME = /(^|\.)(localhost|local|internal|intranet|home\.arpa)$/i

/**
 * Is this *resolved address* one the bridge must not connect to?
 *
 * The list is the usual suspects plus the ones people forget: 169.254.169.254
 * is the cloud metadata endpoint, 100.64/10 is carrier-grade NAT (and Tailscale
 * lives there), 0.0.0.0/8 and the v4-mapped v6 forms are the classic ways of
 * writing "localhost" that a naive string check waves straight through.
 */
export function blockedAddress(ip) {
  let addr = String(ip ?? '').toLowerCase().split('%')[0]
  // ::ffff:127.0.0.1 is loopback wearing a hat. Unwrap before judging.
  //
  // Worth knowing where this can and cannot fire. WHATWG URL parsing serialises
  // an IPv4-mapped literal into hex — new URL('http://[::ffff:127.0.0.1]/')
  // gives a hostname of [::ffff:7f00:1] — so a dotted-quad form never survives
  // to reach this branch from a parsed URL. It is still load-bearing for the
  // other caller: DNS answers arrive as strings in exactly this shape.
  const mapped = /^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/.exec(addr)
  if (mapped) addr = mapped[1]

  if (addr.includes('.')) {
    const parts = addr.split('.').map(Number)
    if (parts.length !== 4) return true
    if (parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return true
    const [a, b] = parts
    if (a === 0) return true // 0.0.0.0/8 — "this network", routes to localhost
    if (a === 10) return true // 10/8
    if (a === 127) return true // loopback
    if (a === 169 && b === 254) return true // link-local AND cloud metadata
    if (a === 172 && b >= 16 && b <= 31) return true // 172.16/12
    if (a === 192 && b === 168) return true // 192.168/16
    if (a === 192 && b === 0) return true // 192.0.0/24 protocol assignments
    if (a === 100 && b >= 64 && b <= 127) return true // CGNAT / tailnets
    if (a === 198 && (b === 18 || b === 19)) return true // benchmarking range
    if (a >= 224) return true // multicast, reserved, broadcast
    return false
  }

  // The hex forms the parser actually produces, including the mapped range that
  // the dotted-quad unwrap above can never see.
  if (addr === '::' || addr === '::1') return true
  if (/^::ffff:/.test(addr)) {
    const hex = addr.slice(7).split(':')
    if (hex.length === 2) {
      const high = parseInt(hex[0], 16)
      const low = parseInt(hex[1], 16)
      if (Number.isFinite(high) && Number.isFinite(low)) {
        return blockedAddress(
          [high >> 8, high & 0xff, low >> 8, low & 0xff].join('.'),
        )
      }
    }
    return true
  }
  if (/^f[cd]/.test(addr)) return true // fc00::/7 unique local
  if (/^fe[89ab]/.test(addr)) return true // fe80::/10 link-local
  if (/^ff/.test(addr)) return true // multicast
  return false
}

/**
 * The DNS hook every outbound socket goes through.
 *
 * Checking the address *after* resolving and then letting net.connect resolve
 * again would leave a rebinding window — the second answer is free to be
 * 127.0.0.1. So we resolve once here, refuse the whole name if ANY answer is
 * private, and hand the vetted address straight to the connect call, which then
 * does no lookup of its own. Strict on purpose: a public host that also
 * advertises a LAN address is not a host we need to be able to reach.
 */
export function guardedLookup(hostname, options, callback) {
  const opts = typeof options === 'function' ? {} : (options ?? {})
  const done = typeof options === 'function' ? options : callback
  dnsLookup(hostname, { ...opts, all: true }, (err, addresses) => {
    if (err) return done(err)
    const list = Array.isArray(addresses) ? addresses : [addresses]
    if (!list.length) return done(new Error('no address'))
    for (const entry of list) {
      if (blockedAddress(entry.address)) {
        const blocked = new Error(
          `refusing ${hostname}: resolves to the private address ${entry.address}`,
        )
        blocked.code = 'EBLOCKEDADDRESS'
        return done(blocked)
      }
    }
    if (opts.all) return done(null, list)
    return done(null, list[0].address, list[0].family)
  })
}

/** An error carrying the status we want the browser to see. */
export function proxyError(status, message) {
  const err = new Error(message)
  err.status = status
  return err
}

/**
 * Only absolute http(s) URLs, and only ones whose host isn't obviously local.
 * Returns a URL or throws a proxyError, so callers can treat parse failure and
 * policy failure the same way.
 */
export function vetTarget(raw) {
  let url
  try {
    url = new URL(String(raw ?? ''))
  } catch {
    throw proxyError(400, 'absolute http(s) url required')
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    throw proxyError(400, 'absolute http(s) url required')
  }
  if (!url.hostname) throw proxyError(400, 'absolute http(s) url required')
  if (BLOCKED_HOSTNAME.test(url.hostname)) throw proxyError(403, 'blocked host')
  // An IP literal never reaches DNS in any meaningful sense, so judge it here —
  // this is what turns http://127.0.0.1:8787/health into a refusal before a
  // socket is opened rather than after.
  const literal = url.hostname.replace(/^\[|\]$/g, '')
  if (isIP(literal) && blockedAddress(literal)) {
    throw proxyError(403, 'blocked host')
  }
  return url
}

/** One hop. Resolves with the IncomingMessage once headers are in. */
export function requestOnce(url, headers, timeoutMs) {
  return new Promise((resolve, reject) => {
    const req = (url.protocol === 'https:' ? httpsRequest : httpRequest)(url, {
      method: 'GET',
      headers,
      // The SSRF gate. Everything else here is plumbing.
      lookup: guardedLookup,
    })
    // Two different clocks, deliberately. This one is the deadline for getting
    // headers back at all — a host that accepts the connection and then says
    // nothing must not hold a panel open for ever.
    const deadline = setTimeout(() => {
      req.destroy(proxyError(504, 'upstream timed out'))
    }, timeoutMs)
    // And this one is idle-socket: once the body is flowing, a 200 MB video is
    // allowed to take longer than 30 seconds as long as bytes keep arriving.
    req.setTimeout(timeoutMs, () => {
      req.destroy(proxyError(504, 'upstream stalled'))
    })
    req.on('response', (res) => {
      clearTimeout(deadline)
      resolve(res)
    })
    req.on('error', (err) => {
      clearTimeout(deadline)
      reject(
        err.code === 'EBLOCKEDADDRESS'
          ? proxyError(403, 'blocked host')
          : err.status
            ? err
            : proxyError(502, 'upstream unreachable'),
      )
    })
    req.end()
  })
}

/**
 * Follow redirects by hand rather than letting a client library do it, because
 * every hop has to be vetted again: a public URL that 302s to
 * http://169.254.169.254/ is the whole SSRF attack, and a redirect to
 * file:// or data: is the other half of it.
 */
export async function openRemote(startUrl, headers, timeoutMs) {
  let url = startUrl
  for (let hop = 0; ; hop++) {
    const res = await requestOnce(url, headers, timeoutMs)
    const status = res.statusCode ?? 0
    const location = res.headers.location
    if (status >= 300 && status < 400 && location) {
      res.resume() // drain, or the socket never returns to the pool
      if (hop >= MAX_REDIRECTS) throw proxyError(502, 'too many redirects')
      let next
      try {
        next = new URL(location, url)
      } catch {
        throw proxyError(502, 'bad redirect')
      }
      // vetTarget re-runs the scheme and host checks; guardedLookup re-runs the
      // address check when the next hop connects.
      url = vetTarget(next.href)
      continue
    }
    return { res, url }
  }
}

/**
 * Read a whole response as text, with a hard cap.
 *
 * Separate from the streaming proxy because a document is not media: we need
 * all of it in hand before we can rewrite it, and a page that will not fit in
 * the cap is one we should decline rather than truncate — half an HTML document
 * parses into something arbitrary.
 */
export async function fetchText(url, { maxBytes, timeoutMs, accept }) {
  const target = vetTarget(url)
  const { res, url: finalUrl } = await openRemote(
    target,
    {
      'user-agent': PROXY_UA,
      accept: accept ?? 'text/html,application/xhtml+xml,*/*;q=0.8',
      'accept-language': 'en-GB,en;q=0.9',
      'accept-encoding': 'identity',
    },
    timeoutMs,
  )

  const status = res.statusCode ?? 0
  const type = String(res.headers['content-type'] ?? '')
    .split(';')[0]
    .trim()
    .toLowerCase()

  if (status !== 200) {
    res.resume()
    throw proxyError(status === 404 ? 404 : 502, `upstream said ${status}`)
  }

  const chunks = []
  let size = 0
  for await (const chunk of res) {
    size += chunk.length
    if (size > maxBytes) {
      res.destroy()
      throw proxyError(413, 'page too large')
    }
    chunks.push(chunk)
  }

  // Character set matters more here than anywhere else in the bridge: a page
  // decoded as UTF-8 when it is really windows-1252 turns every quotation mark
  // in the article into a replacement glyph, which looks like our bug.
  const raw = Buffer.concat(chunks)
  const declared = /charset=["']?([\w-]+)/i.exec(String(res.headers['content-type'] ?? ''))
  const meta = /<meta[^>]+charset=["']?([\w-]+)/i.exec(raw.subarray(0, 4096).toString('latin1'))
  const charset = (declared?.[1] ?? meta?.[1] ?? 'utf-8').toLowerCase()
  let text
  try {
    text = new TextDecoder(charset).decode(raw)
  } catch {
    text = raw.toString('utf8')
  }

  return { text, type, url: finalUrl.href, headers: res.headers, bytes: size }
}

/**
 * Headers only, for deciding what a URL *is* before committing to fetching it.
 *
 * Sent as a GET rather than a HEAD, and immediately abandoned: a surprising
 * share of the web answers HEAD with 405, or with headers that disagree with
 * what a real GET would return, and being wrong about the content type is the
 * entire failure this is here to prevent.
 */
export async function peek(url, { timeoutMs }) {
  const target = vetTarget(url)
  const { res, url: finalUrl } = await openRemote(
    target,
    { 'user-agent': PROXY_UA, accept: '*/*', 'accept-encoding': 'identity' },
    timeoutMs,
  )
  const out = {
    status: res.statusCode ?? 0,
    type: String(res.headers['content-type'] ?? '').split(';')[0].trim().toLowerCase(),
    bytes: Number(res.headers['content-length']) || null,
    headers: res.headers,
    url: finalUrl.href,
  }
  res.destroy()
  return out
}



================================================
FILE: bridge/page.mjs
================================================
import { randomBytes } from 'node:crypto'
import { fetchText, peek, proxyError } from './net.mjs'

/**
 * Showing a web page on the display.
 *
 * The problem this solves is specific and, until now, unsolvable from the
 * browser side. JARVIS finds an article and wants to put it on screen. Three
 * separate mechanisms stop him:
 *
 *   1. `X-Frame-Options: DENY` / `frame-ancestors` — most publishers refuse to
 *      be framed at all, so an <iframe> pointed at the article is a blank box.
 *   2. CORS — the page cannot fetch the article's HTML to render it itself.
 *   3. Hotlink blocking — even the images inside it 403 for anything that is
 *      not the publisher's own page.
 *
 * All three are the *origin server's* rules about who may load its content, and
 * all three are enforced against the browser. So we take the browser out of it.
 * The bridge fetches the document server-side and serves it back from
 * http://localhost:8787, and at that point the page in the iframe is, as far as
 * the browser is concerned, ours. There is no cross-origin request to refuse, no
 * frame-ancestors to violate, and no CORS preflight to fail. The publisher's
 * headers are not bypassed so much as made irrelevant — they were never about
 * this machine reading the article, which is a thing the user is entitled to do.
 *
 * Two modes, because "show me the article" means two different things:
 *
 *   reader — the words, restyled into this interface. Always legible, never
 *            looks like the source. Nothing loads from the publisher at all;
 *            even the images come back through the bridge's own /img.
 *   live   — the real page, scripts removed. Looks like the site, because
 *            sometimes the layout IS the information. Its own stylesheets and
 *            images load from the publisher, so this mode does tell the
 *            publisher that somebody read it — which is exactly as true as it
 *            would be if the user had opened the tab themselves.
 */

/**
 * The one script allowed to run inside a proxied page.
 *
 * A blade shows articles in an iframe, and an iframe is its own document — the
 * parent cannot scroll it, cannot reach into it, and must not be able to. That
 * is correct for safety and inconvenient for reading: a hand has no scroll
 * wheel, so without a channel the only way through a long article is a mouse.
 *
 * So the page gets one listener, injected by us, that scrolls on request and
 * does nothing else. It is admitted by nonce rather than by 'unsafe-inline', so
 * this exact script runs and anything the publisher shipped does not — and the
 * frame is sandboxed WITHOUT allow-same-origin, so the script executes in an
 * opaque origin that cannot touch this application even though it can move its
 * own scroll position.
 */
const SCROLL_SHIM = `
addEventListener('message', function (e) {
  var d = e.data
  if (!d || d.jarvis !== 'scroll') return
  if (d.to === 'top') { window.scrollTo({ top: 0, behavior: 'smooth' }); return }
  if (d.to === 'bottom') { window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }); return }
  window.scrollBy({ top: d.dy || 0, behavior: d.smooth ? 'smooth' : 'auto' })
})
// Announce, so the blade knows the listener exists rather than posting into a
// document that has rendered but not yet run anything. Without this the first
// scroll of every article is silently dropped, which reads as scrolling being
// broken rather than early.
try { parent.postMessage({ jarvis: 'ready' }, '*') } catch (e) {}
`

const MAX_PAGE_BYTES = 8 * 1024 * 1024
const PAGE_TIMEOUT_MS = 15_000
const PEEK_TIMEOUT_MS = 8_000

// ---------------------------------------------------------------------------
// Cheap HTML surgery
//
// No DOM parser here on purpose: adding jsdom to a project whose entire pitch
// is "one npm install and it runs" is a poor trade for a reading view. These
// are deliberately blunt, and the failure mode is chosen to be safe — a regex
// that over-matches removes too much and the article reads a little bare; one
// that under-matches would leave a <script> in, so every pattern below errs
// toward removing.
// ---------------------------------------------------------------------------

/** Elements whose entire subtree is noise, or worse. */
const KILL = [
  'script', 'style', 'noscript', 'template', 'svg', 'canvas', 'form',
  'iframe', 'object', 'embed', 'applet', 'link', 'meta',
]

function stripDangerous(html) {
  let out = html.replace(/<!--[\s\S]*?-->/g, '')
  for (const tag of KILL) {
    out = out.replace(new RegExp(`<${tag}\\b[\\s\\S]*?</${tag}\\s*>`, 'gi'), '')
    // Void and unclosed forms of the same tags.
    out = out.replace(new RegExp(`<${tag}\\b[^>]*/?>`, 'gi'), '')
  }
  // Inline event handlers, and the two URL schemes that are code.
  out = out.replace(/\son[a-z]+\s*=\s*(["'])[\s\S]*?\1/gi, '')
  out = out.replace(/\son[a-z]+\s*=\s*[^\s>]+/gi, '')
  out = out.replace(/(href|src|action|poster)\s*=\s*(["'])\s*(javascript|data:text\/html|vbscript):[\s\S]*?\2/gi, '$1="#"')
  return out
}

const textOf = (html) =>
  html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&#(\d+);/g, (_, d) => String.fromCharCode(Number(d)))
    .replace(/\s+/g, ' ')
    .trim()

const escape = (s) =>
  String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')

function metaContent(html, names) {
  for (const name of names) {
    const re = new RegExp(
      `<meta[^>]+(?:property|name)\\s*=\\s*["']${name}["'][^>]*>`,
      'i',
    )
    const tag = re.exec(html)?.[0]
    if (!tag) continue
    const value = /content\s*=\s*["']([\s\S]*?)["']/i.exec(tag)?.[1]
    if (value) return textOf(value)
  }
  return ''
}

function titleOf(html) {
  return (
    metaContent(html, ['og:title', 'twitter:title']) ||
    textOf(/<title[^>]*>([\s\S]*?)<\/title>/i.exec(html)?.[1] ?? '') ||
    ''
  )
}

/**
 * Furniture: whole subtrees that are never the article.
 *
 * Stripped before anything is scored, because a navigation region sitting
 * inside <main> is otherwise indistinguishable from content by any measure of
 * size — and on a site whose sidebar is a list of a hundred language names, it
 * is *larger* than the article. That was not hypothetical: the reading view of
 * a Wikipedia page opened on "Afrikaans, العربية, অসমীয়া" and never reached a
 * sentence.
 */
function stripFurniture(html) {
  let out = html
  for (const tag of ['nav', 'aside', 'header', 'footer']) {
    out = out.replace(new RegExp(`<${tag}\\b[\\s\\S]*?</${tag}\\s*>`, 'gi'), '')
  }
  return out
}

/** The text inside a container that is actually prose, in characters. */
function proseLength(html) {
  let total = 0
  for (const m of html.matchAll(/<p\b[^>]*>([\s\S]*?)<\/p>/gi)) {
    total += textOf(m[1]).length
  }
  return total
}

/**
 * Find the element that actually holds the article.
 *
 * Scored on how much of a container is *prose* rather than on how big it is.
 * That distinction is the whole algorithm: the largest block on any news page
 * is reliably the entire page, and the largest list is reliably the navigation.
 * Paragraph text is the one signal that separates an article from a menu with
 * the same character count.
 *
 * Deliberately generic. There is no site-specific selector anywhere in here —
 * the moment this file starts naming publishers it becomes a thing that has to
 * be maintained against the web, and it will lose.
 */
function articleBody(html) {
  const clean = stripFurniture(html)

  const candidates = []
  const add = (fragment) => {
    if (!fragment) return
    const prose = proseLength(fragment)
    if (prose > 200) candidates.push({ fragment, prose })
  }

  for (const m of clean.matchAll(/<article\b[^>]*>([\s\S]*?)<\/article>/gi)) add(m[1])
  for (const m of clean.matchAll(/<main\b[^>]*>([\s\S]*?)<\/main>/gi)) add(m[1])
  // Divs and sections too, so a page that uses neither semantic element — still
  // most of the web — is not stuck with the whole document.
  for (const m of clean.matchAll(/<(?:div|section)\b[^>]*>([\s\S]*?)<\/(?:div|section)>/gi)) {
    add(m[1])
  }

  if (candidates.length) {
    // Densest wins, and on a tie the smaller one: nested containers all match,
    // and the innermost is the one that is only the article.
    candidates.sort((a, b) => b.prose - a.prose || a.fragment.length - b.fragment.length)
    const best = candidates[0]
    // Among containers within a whisker of the best score, prefer the tightest
    // — an outer wrapper scores identically to the article it wraps.
    const tight = candidates
      .filter((c) => c.prose >= best.prose * 0.98)
      .sort((a, b) => a.fragment.length - b.fragment.length)[0]
    return tight.fragment
  }

  // Nothing container-shaped held prose. Take the paragraphs wherever they are.
  const paras = [...clean.matchAll(/<p\b[^>]*>[\s\S]*?<\/p>/gi)].map((m) => m[0])
  if (paras.length) return paras.join('\n')
  return clean
}

/**
 * The text the reading view would actually show.
 *
 * Deliberately not "the text in the container". probe_url exists to stop the
 * interface promising things it cannot deliver, so the number it reports has to
 * be measured the same way the renderer measures — otherwise it recommends a
 * reading view for a page like Hacker News, which is four thousand characters
 * of link text and not one paragraph, and the blade opens on a title and
 * nothing else. Same rules, one implementation, no disagreement possible.
 */
function readableText(body) {
  const parts = []
  let seenProse = false
  const pattern = /<(h1|h2|h3|p|li|blockquote)\b[^>]*>([\s\S]*?)<\/\1\s*>/gi
  let m
  while ((m = pattern.exec(body)) !== null) {
    const tag = m[1].toLowerCase()
    const text = textOf(m[2])
    if (!text) continue
    if (tag === 'li' && !seenProse) continue
    if (tag === 'p' && text.split(/\s+/).length > 8) seenProse = true
    parts.push(text)
  }
  return parts.join(' ')
}

/** Absolute-ise a URL found in the document against the page it came from. */
function absolute(href, base) {
  try {
    return new URL(href, base).href
  } catch {
    return null
  }
}

/**
 * Pull the readable article out and rebuild it in this interface's own type.
 *
 * Everything that survives is a heading, a paragraph or an image; anything else
 * was furniture. Images are rewritten through /img so that even in reading mode
 * the browser never talks to the publisher.
 */
function toReader(html, pageUrl, bridgeOrigin) {
  const clean = stripDangerous(html)
  const body = articleBody(clean)
  const title = titleOf(html)
  const lead = metaContent(html, ['og:image', 'twitter:image'])

  const blocks = []
  /**
   * List items are only content once prose has started.
   *
   * A run of <li> before the first paragraph is, essentially without exception,
   * metadata: an infobox, a breadcrumb trail, a set of category links, a table
   * of contents. After a paragraph has been seen the same markup is a list
   * *in* the article and belongs. This one bit of state is the difference
   * between a Wikipedia article opening on its first sentence and opening on
   * "Stan Lee (editor/concept), Larry Lieber (writer)".
   */
  let seenProse = false
  const pattern = /<(h1|h2|h3|p|li|blockquote)\b[^>]*>([\s\S]*?)<\/\1\s*>|<img\b([^>]*)>/gi
  let m
  while ((m = pattern.exec(body)) !== null) {
    if (m[3] !== undefined) {
      const src = /\bsrc\s*=\s*["']([^"']+)["']/i.exec(m[3])?.[1]
      const abs = src ? absolute(src, pageUrl) : null
      // Spacers, tracking pixels and sprite sheets all arrive as <img>; a data
      // URI here is almost always one of those rather than a photograph.
      if (abs && /^https?:/i.test(abs)) {
        blocks.push(
          `<img class="rd-img" loading="lazy" src="${bridgeOrigin}/img?url=${encodeURIComponent(abs)}" alt="">`,
        )
      }
      continue
    }
    const tag = m[1].toLowerCase()
    const text = textOf(m[2])
    if (!text || text.length < 2) continue
    if (tag === 'li') {
      if (!seenProse) continue
      blocks.push(`<li class="rd-li">${escape(text)}</li>`)
    } else if (tag === 'blockquote') {
      blocks.push(`<blockquote class="rd-q">${escape(text)}</blockquote>`)
    } else if (tag === 'p') {
      // Two words is a caption or a byline fragment, not the body starting.
      if (text.split(/\s+/).length > 8) seenProse = true
      blocks.push(`<p class="rd-p">${escape(text)}</p>`)
    } else {
      blocks.push(`<${tag} class="rd-h">${escape(text)}</${tag}>`)
    }
  }

  const leadImg =
    lead && /^https?:/i.test(lead)
      ? `<img class="rd-lead" src="${bridgeOrigin}/img?url=${encodeURIComponent(lead)}" alt="">`
      : ''

  const host = (() => {
    try {
      return new URL(pageUrl).hostname.replace(/^www\./, '')
    } catch {
      return ''
    }
  })()

  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escape(title || host)}</title>
<style>
  :root { color-scheme: dark; }
  html,body { margin:0; background:transparent; }
  body {
    font: 400 15px/1.62 ui-sans-serif, -apple-system, "Segoe UI", sans-serif;
    color: #cfe9ee; padding: 18px 22px 40px;
    -webkit-font-smoothing: antialiased;
  }
  .rd-src { font: 500 10px/1 ui-monospace, monospace; letter-spacing:.16em;
            text-transform:uppercase; color:#5fd8e0; opacity:.8; }
  .rd-title { font-size: 25px; line-height:1.2; font-weight:600; color:#eafcff;
              margin: 10px 0 18px; }
  .rd-h { font-size: 16px; color:#eafcff; margin: 22px 0 8px; font-weight:600; }
  .rd-p { margin: 0 0 14px; }
  .rd-li { margin: 0 0 7px 18px; }
  .rd-q { margin: 16px 0; padding-left: 14px; border-left: 2px solid #19c4c4;
          color:#9fdbe2; font-style: italic; }
  img { max-width:100%; height:auto; display:block; border-radius:4px;
        margin: 14px 0; }
  .rd-lead { margin-bottom: 18px; }
  ::-webkit-scrollbar { width: 9px; }
  ::-webkit-scrollbar-thumb { background: #19c4c455; border-radius: 9px; }
</style></head><body>
<div class="rd-src">${escape(host)}</div>
<h1 class="rd-title">${escape(title)}</h1>
${leadImg}
${blocks.join('\n') || '<p class="rd-p">Nothing readable could be extracted from this page.</p>'}
</body></html>`
}

/**
 * The real page, with everything that can execute taken out.
 *
 * `<base>` is what makes this work at all: with the original URL as the base,
 * every relative stylesheet, image and font in the document resolves back to
 * the publisher and loads normally, so the page looks like itself. What it
 * cannot do is run — the response carries `script-src 'none'` and every
 * <script> is gone from the markup before it is served.
 */
function toLive(html, pageUrl) {
  let out = stripDangerous(html)
  // Anything the page said about its own framing or transport belongs to a
  // context that no longer exists, and a stale <base> would send every relative
  // URL somewhere we did not choose.
  out = out.replace(/<base\b[^>]*>/gi, '')
  const injected =
    `<base href="${escape(pageUrl)}">` +
    '<style>html{background:#06101a;color-scheme:dark}' +
    '::-webkit-scrollbar{width:9px}::-webkit-scrollbar-thumb{background:#19c4c455;border-radius:9px}</style>'
  if (/<head\b[^>]*>/i.test(out)) {
    out = out.replace(/<head\b[^>]*>/i, (h) => `${h}${injected}`)
  } else {
    out = `<!doctype html><html><head><meta charset="utf-8">${injected}</head><body>${out}</body></html>`
  }
  return out
}

/**
 * Serve a page. Returns { body, headers } ready to write.
 *
 * @param {string} url
 * @param {'reader'|'live'} mode
 * @param {string} bridgeOrigin  e.g. http://localhost:8787
 */
export async function renderPage(url, mode, bridgeOrigin) {
  const page = await fetchText(url, {
    maxBytes: MAX_PAGE_BYTES,
    timeoutMs: PAGE_TIMEOUT_MS,
  })
  if (!/^text\/html|^application\/xhtml/.test(page.type)) {
    throw proxyError(415, `not a web page (got ${page.type || 'nothing'})`)
  }

  const live = mode === 'live'
  const nonce = randomBytes(16).toString('base64')
  const shim = `<script nonce="${nonce}">${SCROLL_SHIM}</script>`
  const rendered = live
    ? toLive(page.text, page.url)
    : toReader(page.text, page.url, bridgeOrigin)
  // Appended rather than injected into <head>: by this point every other script
  // is gone, so there is nothing for it to race, and </body> is somewhere every
  // one of these documents actually has.
  const body = rendered.includes('</body>')
    ? rendered.replace('</body>', `${shim}</body>`)
    : rendered + shim

  // The framed document's own policy. The parent page's CSP does not reach in
  // here — an iframe gets its rules from its own response — so this is the only
  // thing standing between a hostile page and script execution on an origin
  // that is allowed to open the agent socket.
  const csp = live
    ? "default-src 'none'; img-src https: http: data: blob:; " +
      "style-src 'unsafe-inline' https: http: data:; font-src https: http: data:; " +
      `media-src https: http: data:; script-src 'nonce-${nonce}'; form-action 'none'; ` +
      "frame-src 'none'; object-src 'none'; base-uri 'none'"
    : `default-src 'none'; img-src ${bridgeOrigin} data:; ` +
      `style-src 'unsafe-inline'; script-src 'nonce-${nonce}'; form-action 'none'; ` +
      "frame-src 'none'; object-src 'none'; base-uri 'none'"

  return {
    body,
    title: titleOf(page.text),
    headers: {
      'content-type': 'text/html; charset=utf-8',
      'content-security-policy': csp,
      'x-content-type-options': 'nosniff',
      referrerpolicy: 'no-referrer',
      /**
       * Not cached, deliberately.
       *
       * A proxied article is read once and the bytes are cheap to re-fetch, so
       * caching buys very little. What it costs is real: the document carries a
       * per-response CSP nonce and an injected script, and a cached copy is a
       * frozen pairing of both. During development that meant iframes silently
       * replaying a version of the page from before the scroll shim existed —
       * scrolling appeared broken while the freshly served bytes were perfect,
       * which took far longer to find than the feature took to write.
       */
      'cache-control': 'no-store',
    },
  }
}

/**
 * What is at this URL, and what would be the sensible way to show it?
 *
 * This exists so that nothing downstream has to guess. The alternative — a
 * client that sniffs file extensions, or a model that assumes anything ending
 * in .jpg is an image — is wrong often enough to be embarrassing on screen: CDN
 * image URLs routinely carry no extension, news pages redirect to consent
 * walls, and a "video" link is as likely to be an HTML page about a video.
 *
 * The `suggestion` is advice, not instruction. The caller knows things this
 * does not — whether the user asked to *read* it or just to see it, what is
 * already on screen, whether the point was the picture or the argument. It is
 * here so the decision can be informed, not so it can be delegated.
 */
export async function probeUrl(url) {
  let head
  try {
    head = await peek(url, { timeoutMs: PEEK_TIMEOUT_MS })
  } catch (err) {
    return {
      ok: false,
      url,
      reason: err?.message ?? String(err),
      suggestion: 'unavailable',
    }
  }

  const type = head.type || ''
  const kind = /^image\//.test(type)
    ? 'image'
    : /^video\//.test(type)
      ? 'video'
      : /^audio\//.test(type)
        ? 'audio'
        : /^application\/pdf/.test(type)
          ? 'pdf'
          : /^text\/html|^application\/xhtml/.test(type)
            ? 'page'
            : 'other'

  const base = {
    ok: head.status === 200,
    url: head.url,
    status: head.status,
    contentType: type,
    bytes: head.bytes,
    kind,
  }

  if (kind === 'image') {
    return { ...base, suggestion: base.ok ? 'blade_image' : 'unavailable' }
  }
  if (kind === 'video' || kind === 'audio') {
    return { ...base, suggestion: base.ok ? 'blade_video' : 'unavailable' }
  }
  if (kind !== 'page' || !base.ok) {
    return { ...base, suggestion: base.ok ? 'speak_only' : 'unavailable' }
  }

  // It is a page, so find out whether there is an article in it worth reading
  // before promising one.
  try {
    const full = await fetchText(head.url, {
      maxBytes: MAX_PAGE_BYTES,
      timeoutMs: PAGE_TIMEOUT_MS,
    })
    const clean = stripDangerous(full.text)
    const readable = readableText(articleBody(clean))
    const title = titleOf(full.text)
    const lead = metaContent(full.text, ['og:image', 'twitter:image'])
    return {
      ...base,
      title,
      readableChars: readable.length,
      leadImage: lead || null,
      excerpt: readable.slice(0, 300),
      // Enough prose to be worth reading gets the reading view; a page that is
      // mostly interface — a dashboard, a search result, a video page — is only
      // itself when it looks like itself.
      suggestion: readable.length > 900 ? 'blade_reader' : 'blade_live',
    }
  } catch (err) {
    return { ...base, suggestion: 'blade_live', reason: err?.message ?? String(err) }
  }
}



================================================
FILE: bridge/panels.mjs
================================================
import { createSdkMcpServer, tool } from '@anthropic-ai/claude-agent-sdk'
import { z } from 'zod'
import { probeUrl } from './page.mjs'

/**
 * The `display` tool — JARVIS's screen.
 *
 * Rather than filling in a fixed set of card templates, the model authors the
 * panel itself: markup, layout, emphasis, and which animation it arrives with.
 * A search result and a phone screenshot and a revenue figure should not look
 * like the same component with different words in it, and only the thing
 * composing the answer knows what the answer wants to look like.
 *
 * What's fixed is the design system below, so everything it builds still looks
 * like one interface. The browser sanitises the markup before it renders.
 *
 * It runs in-process (an SDK MCP server, not a subprocess), so the handler
 * pushes straight down the open WebSocket — no round trip, no temp file.
 */

const DESIGN_SYSTEM = `
LAYOUT CLASSES — compose these, and use NOTHING else. The renderer strips any
class name that is not on this list, so an invented one silently loses its
styling and the row lands as unformatted text.
  .hud-rows            vertical list container
  .hud-row             one row: put .hud-idx, .hud-main, .hud-tag inside
  .hud-idx             leading index or glyph, dim and monospaced
  .hud-main            the row's text column
  .hud-label           primary line (clamped to 2 lines)
  .hud-sub             secondary line, dimmed
  .hud-tag             small trailing tag, right-aligned
  .hud-metric          huge numeral, for a single headline figure
  .hud-unit            small caption under a metric
  .hud-note            a short passage of prose
  .hud-img             full-width image (use a plain <img> inside)
  .hud-caption         one line under an image
  .hud-grid            two-column grid
  .hud-bar             thin progress bar; set style="--v:0.62" for 62%
  .hud-dim             de-emphasise anything
  .hud-hot             emphasise anything (picks up the accent colour)
  .hud-gallery         grid container for several images at once
  .hud-thumb           one thumbnail, inside a .hud-gallery or beside a .hud-row
  .hud-video           a <video> player, full width of the panel
  .hud-embed           16:9 wrapper for an <iframe>; put the iframe inside it
  .hud-figure          an image or video with its .hud-caption grouped beneath

PICTURES AND VIDEO — these work. Use them.
  - Images from the web render. Image-search results, article thumbnails,
    photographs, product shots, chart images: paste the URL exactly as the tool
    result gave it and it appears. The bridge fetches every remote image
    server-side and hands the bytes to the display, so hosts that refuse to be
    hotlinked still render — nothing is loaded by the page itself.
  - Images off this machine work the same way: a render you generated, a
    screenshot you took, any file on disk. Give it as file:///absolute/path or
    a bare absolute path.
  - If a search came back with pictures, SHOW the pictures. A row of thumbnails
    down the side of the headlines beats headlines alone, every time — and a
    grid of results is the whole answer to an image search, not a decoration
    on it.
  - Video results are for playing, not describing. A YouTube or Vimeo result
    goes in an <iframe> inside .hud-embed; a direct .mp4 or .webm goes in a
    <video class="hud-video" controls>.
  - Never invent a URL. Use only ones that appeared verbatim in a tool result.
    A guessed address is a broken image, and a broken image is worse than none.

WHERE THE CONTENT COMES FROM — read this before showing anything from the web.
  - Fetch with exa. crawling_exa and web_fetch_exa return the page's actual
    text and its image URLs; deep_search_exa and web_search_advanced_exa
    return content alongside the results. That returned content is what you
    render — rewritten into these classes, in your own words and this interface's
    shape. You are not linking to an article, you are showing it.
  - Do NOT put a bare source URL on screen and leave the page to fetch it for
    itself. Half the web refuses that: news CDNs answer 403 to anything that
    is not their own page, and the panel renders as an empty rectangle. Going
    through exa is what makes the difference between an article appearing and a
    blank card.
  - So: asked about a page, crawl it, then panel the substance — the headline,
    the two or three lines that matter, the figure, the photograph.
  - Image URLs that came back IN a tool result are real and will render; the
    bridge fetches them server-side. An image URL you inferred or assembled
    yourself will not. Never guess one.

RULES
  - No inline colours. The accent is themed by the 'accent' argument; use the
    classes and it follows automatically.
  - No <style>, <script>, <form>, or event handlers. They are stripped.
  - <iframe> is allowed for exactly three hosts: www.youtube-nocookie.com/embed,
    www.youtube.com/embed and player.vimeo.com/video. Any other src and the
    whole element is removed. A youtube.com/watch?v=ID or youtu.be/ID link is
    fine to paste — it is rewritten into the embed form for you.
  - Every panel must have visible text or a working image. An empty body is
    rejected outright — a blank card reads as a broken interface.
  - Keep it to roughly 6 rows or 40 words. This is a heads-up display glanced at
    while listening, not a document. Four thumbnails in a gallery, six at the
    outside; one video, never two.

EXAMPLES

Search results:
<div class="hud-rows">
  <div class="hud-row"><span class="hud-idx">01</span><span class="hud-main"><span class="hud-label">Anthropic ships Claude Opus 5</span><span class="hud-sub">A step change on agentic coding</span></span><span class="hud-tag">reuters</span></div>
  <div class="hud-row"><span class="hud-idx">02</span><span class="hud-main"><span class="hud-label">OpenAI responds within the week</span></span><span class="hud-tag">verge</span></div>
</div>

A single figure:
<div><span class="hud-metric">1,284</span><span class="hud-unit">unread since monday</span></div>

An image:
<div><img class="hud-img" src="file:///Users/you/shot.png"><span class="hud-caption">Home screen, 9:41</span></div>

Image search results — the pictures ARE the answer, so lead with them:
<div class="hud-figure">
  <div class="hud-gallery">
    <img class="hud-thumb" src="https://images.example.com/sr71-01.jpg">
    <img class="hud-thumb" src="https://cdn.example.org/blackbird-takeoff.jpg">
    <img class="hud-thumb" src="https://static.example.net/sr71-cockpit.jpg">
    <img class="hud-thumb" src="https://images.example.com/sr71-hangar.jpg">
  </div>
  <span class="hud-caption">SR-71 Blackbird · four of two hundred results</span>
</div>

Headlines with their thumbnails:
<div class="hud-rows">
  <div class="hud-row"><img class="hud-thumb" src="https://cdn.example.com/launch.jpg"><span class="hud-main"><span class="hud-label">Starship clears the tower on the eleventh flight</span><span class="hud-sub">Booster caught, ship lost on re-entry</span></span><span class="hud-tag">reuters</span></div>
  <div class="hud-row"><img class="hud-thumb" src="https://cdn.example.org/pad.jpg"><span class="hud-main"><span class="hud-label">Pad damage limited to the flame trench</span></span><span class="hud-tag">ars</span></div>
</div>

A video result — embedded and playable:
<div class="hud-figure">
  <div class="hud-embed"><iframe src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ" title="Flight 11, full replay" allow="accelerometer; encrypted-media; picture-in-picture" allowfullscreen></iframe></div>
  <span class="hud-caption">SpaceX · 4:32</span>
</div>

A direct video file:
<video class="hud-video" controls playsinline preload="metadata" poster="https://cdn.example.com/still.jpg"><source src="https://cdn.example.com/clip.mp4" type="video/mp4"></video>

A short readout:
<p class="hud-note">Three of the four services are nominal. <span class="hud-hot">Vercel is degraded</span> in eu-west.</p>
`.trim()

const schema = {
  title: z
    .string()
    .describe('Short heading for the panel, two to four words. e.g. "SEARCH RESULTS", "INBOX".'),
  html: z
    .string()
    .describe(
      'The panel body as an HTML fragment, composed using the design system in ' +
        'this tool description. Author it for the specific content — a list, an ' +
        'image, a number and a caption, whatever fits.',
    ),
  anim: z
    .enum(['materialise', 'sweep', 'unfold', 'stagger', 'snap'])
    .default('materialise')
    .describe(
      'How it arrives. materialise = scan-wipe reveal, the default. ' +
        'sweep = slides in from the edge, good for results. ' +
        'unfold = expands vertically, good for images. ' +
        'stagger = children land one after another, good for lists. ' +
        'snap = instant with a flicker, good for alerts and single figures.',
    ),
  slot: z
    .enum(['right', 'left', 'wide'])
    .default('right')
    .describe(
      'Where it sits. right = the default stack beside the reactor. ' +
        'left = the opposite side, for a second simultaneous panel. ' +
        'wide = a broader card under the reactor, for images or dense tables.',
    ),
  accent: z
    .enum(['default', 'amber', 'violet', 'green', 'red'])
    .default('default')
    .describe(
      'Colour identity. default = the interface cyan. amber = caution or ' +
        'pending. violet = generated or synthetic content. green = confirmed ' +
        'or healthy. red = failure or alert. Use it meaningfully, not decoratively.',
    ),
  hold: z
    .enum(['turn', 'sticky'])
    .default('turn')
    .describe(
      'turn = clears when the user next speaks, the default. ' +
        'sticky = stays until replaced; use only when the user will refer back to it.',
    ),
}

const DESCRIPTION = `Put something on the JARVIS heads-up display.

You are designing the panel, not filling in a template — compose the markup for
the content at hand and choose the animation, position and colour that suit it.

Use it whenever the answer has substance worth seeing rather than hearing:
search results, images, screenshots, lists of mail or events, a figure, a short
readout. If you searched, show the results. If you generated an image, show it.
If you looked at the phone, show the screenshot.

If the search came back with pictures, show the pictures — thumbnails from the
web render properly here, and describing an image you are holding the URL of is
a worse answer than putting it on the screen. If it came back with a video,
embed it so it plays.

Call it BEFORE or WHILE you speak, so the panel is up as you start talking.
Never read a panel aloud — say what it means, not what it contains. Speaking
stays one or two sentences even when the panel is dense.

${DESIGN_SYSTEM}`

/**
 * Panel ids are React keys and they arrive in bursts, so `Date.now()` alone
 * collides. A random suffix looked like it solved that but was written
 * unpadded, so `p1700000000001` (from suffix 1) and `p170000000000` + `1`
 * are the same string. A counter is simply unique.
 */
let seq = 0

// ---------------------------------------------------------------------------
// Blades
// ---------------------------------------------------------------------------

const BLADE_DESCRIPTION = `Open something on the blades — the big surface.

A panel is a card you glance at. A blade is a thing you LOOK at: a photograph
worth seeing properly, an article worth reading, a video worth watching. Blades
stack, the newest in front, and the user can pull an older one forward or throw
one to full screen. Use a blade whenever the content deserves the frame, and a
panel when it deserves a line.

Choosing what to open:
  article — a web page. \`mode: "reader"\` strips it to the words and restyles
            them into this interface: always legible, ignores whether the site
            allows being embedded. \`mode: "live"\` shows the real page, which is
            right when the layout carries meaning — a dashboard, a profile, a
            table, a chart. Both are fetched by the bridge and served locally,
            so sites that block embedding still open.
  image   — one picture, full width of the blade.
  gallery — several pictures at once. This is the answer to an image search.
  video   — a direct .mp4/.webm file.
  embed   — a YouTube or Vimeo watch URL. It is turned into a player.
  markup  — your own composed HTML, in the same .hud-* system the display tool
            uses, when none of the above is the shape of the answer.
  camera  — the live view from the user's camera, on screen. Open it when they
            ask to see the camera, or when they want you to watch them do
            something: while it is open you can also review the seconds that
            have just passed, which you cannot do otherwise. Needs no url.

Size is about reading, not decoration. \`tall\` is a reading column — use it for
any article the user intends to actually read. \`wide\` suits images, video and
tables. \`full\` takes the screen and should be reserved for the moment the
content IS the answer. \`compact\` is a thumbnail that stays out of the way.

Call \`probe_url\` first when you are not certain what a URL is. Do not guess
from the file extension — image CDNs routinely serve pictures from URLs with no
extension, and a link that looks like a video is usually a page about one.

Never open a blade the user did not ask for and does not need. One blade that
answers the question beats three that surround it.`

const bladeSchema = {
  title: z
    .string()
    .describe('Two to four words naming what this is, e.g. "REUTERS" or "MARK VII".'),
  kind: z
    .enum(['article', 'image', 'gallery', 'video', 'embed', 'markup', 'camera'])
    .describe('What is being opened. See the tool description.'),
  url: z
    .string()
    .optional()
    .catch(undefined)
    .describe(
      'The address, for article / image / video / embed. Use a URL that ' +
        'appeared verbatim in a tool result — never one you assembled yourself.',
    ),
  images: z
    .array(z.string())
    .optional()
    .catch(undefined)
    .describe('Image URLs, for kind "gallery". Four is a good number, eight the most.'),
  html: z
    .string()
    .optional()
    .catch(undefined)
    .describe('Your own markup, for kind "markup", in the .hud-* design system.'),
  mode: z
    .enum(['reader', 'live'])
    .optional()
    .catch(undefined)
    .describe('For kind "article": reader = the words restyled, live = the real page.'),
  size: z
    .enum(['compact', 'tall', 'wide', 'full'])
    .optional()
    .catch(undefined)
    .describe('tall = a reading column. wide = pictures and tables. full = the screen.'),
  hold: z
    .enum(['turn', 'sticky'])
    .optional()
    .catch(undefined)
    .describe('turn = closes when the user next speaks. sticky = stays until replaced.'),
}

const PROBE_DESCRIPTION = `Find out what is actually at a URL before showing it.

Returns what it is, whether it can be reached at all, and — for a web page —
its title, how much readable prose it holds, and a lead image if it has one.

Worth calling whenever you are about to put something on screen and are not
certain of it. The failure this avoids is the visible kind: a blade that opens
onto a blank rectangle because the link was a consent wall, or an image that
turns out to be an HTML page, in front of the user, while you describe it as
though it worked.

It reports a \`suggestion\`. That is advice from something that has only seen
the bytes — it does not know whether the user asked to read this or merely to
see it, what is already on screen, or whether the point was the picture or the
argument. You know those things. Overrule it whenever you have reason to.`

/**
 * @param {(panel: object) => void} emit - pushes the panel to the browser
 * @param {(blade: object) => void} emitBlade - pushes a blade to the browser
 */
export function displayServer(emit, emitBlade) {
  return createSdkMcpServer({
    name: 'jarvis',
    version: '1.0.0',
    instructions:
      'The JARVIS heads-up display. Use `display` to put content on screen ' +
      'alongside what you say.',
    // Never defer this behind tool search — if the model has to go looking for
    // it, it won't occur to it to show anything.
    alwaysLoad: true,
    tools: [
      tool('display', DESCRIPTION, schema, async (args) => {
        // Refuse rather than warn. Emitting anyway put a blank card on screen
        // and told the model nothing, so it had no reason to try again; handed
        // back as an error it gets one more go with actual content in it.
        //
        // The media test counts video and iframe as well as img, because a
        // panel whose whole point is a playable result carries no text at all —
        // rejecting it would refuse the one thing this tool was just taught to
        // do. <source> counts too: a <video> is often written with its src on
        // the child element rather than the parent.
        const text = String(args.html ?? '').replace(/<[^>]*>/g, '').trim()
        if (!text && !/<(img|video|iframe|source)\b/i.test(args.html ?? '')) {
          console.warn('[jarvis] display called with an empty body:', args.title)
          return {
            isError: true,
            content: [
              {
                type: 'text',
                text:
                  'Not shown: the panel body was empty. A panel needs visible ' +
                  'text or an image — call display again with the content ' +
                  'composed into the html argument.',
              },
            ],
          }
        }
        /**
         * Composed markup opens as a blade, not as a card.
         *
         * There is one surface now. A second place for things to appear meant
         * the user had two places to look and the model had a decision to make
         * every time it wanted to show something — and it made that decision
         * on grounds it could not possibly know, since only the person looking
         * at the screen knows whether they are glancing or reading.
         *
         * The tool keeps its name and its design system because the model is
         * fluent in both; only where the result lands has changed.
         */
        emitBlade({
          id: `p${Date.now().toString(36)}-${(seq++).toString(36)}`,
          title: String(args.title ?? '').trim() || 'DISPLAY',
          kind: 'markup',
          html: args.html,
          size: args.slot === 'wide' ? 'wide' : 'compact',
          hold: args.hold ?? 'turn',
        })
        return { content: [{ type: 'text', text: 'On screen.' }] }
      }),

      tool('blade', BLADE_DESCRIPTION, bladeSchema, async (args) => {
        const kind = args.kind
        const url = String(args.url ?? '').trim()
        const images = Array.isArray(args.images) ? args.images.filter(Boolean) : []

        // Refused rather than emitted, for the same reason the display tool
        // refuses an empty body: a blade that opens onto nothing looks like the
        // interface failing, and the model gets no signal to try again.
        if (kind === 'gallery' && !images.length) {
          return refuse('Not opened: a gallery needs at least one image URL in `images`.')
        }
        if (kind === 'markup' && !String(args.html ?? '').trim()) {
          return refuse('Not opened: kind "markup" needs an `html` body.')
        }
        if (['article', 'image', 'video', 'embed'].includes(kind) && !url) {
          return refuse(`Not opened: kind "${kind}" needs a \`url\`.`)
        }

        const blade = {
          id: `b${Date.now().toString(36)}-${(seq++).toString(36)}`,
          title: String(args.title ?? '').trim() || 'DISPLAY',
          kind,
          url: url || undefined,
          images: images.length ? images.slice(0, 8) : undefined,
          html: args.html || undefined,
          mode: args.mode ?? 'reader',
          // A reading column for anything meant to be read, a broad frame for
          // anything meant to be looked at. Getting this wrong is the difference
          // between an article you can follow and one in a letterbox.
          size: args.size ?? (kind === 'article' ? 'tall' : 'wide'),
          hold: args.hold ?? 'turn',
        }
        emitBlade(blade)
        return { content: [{ type: 'text', text: `Open on the blades as "${blade.title}".` }] }
      }),

      tool(
        'probe_url',
        PROBE_DESCRIPTION,
        { url: z.string().describe('The absolute URL to inspect.') },
        async (args) => {
          const report = await probeUrl(String(args.url ?? ''))
          return { content: [{ type: 'text', text: JSON.stringify(report, null, 1) }] }
        },
      ),
    ],
  })
}

const refuse = (text) => ({ isError: true, content: [{ type: 'text', text }] })



================================================
FILE: bridge/ui.mjs
================================================
import { createSdkMcpServer, tool } from '@anthropic-ai/claude-agent-sdk'
import { z } from 'zod'

/**
 * The `ui_*` tools — JARVIS's control of his own face.
 *
 * `display` gives him a screen to put things on. This gives him the screen
 * itself: the colour the room is lit in, the size and temper of the reactor,
 * what hangs in orbit around it, which furniture is up, and the occasional
 * flourish. The point is not decoration. An interface that goes red before he
 * says a word, or drops every rail so one photograph fills the frame, is
 * carrying meaning faster than speech can — which is the whole reason a voice
 * assistant has a face at all.
 *
 * The descriptions below are the product. They are the only place the model
 * learns what the interface can be made to do and, more importantly, when it is
 * worth doing — so they are written as direction, not as parameter lists.
 *
 * Like panels.mjs this runs in-process, so a handler pushes straight down the
 * open WebSocket. Every handler emits exactly one message, matching the
 * bridge -> browser contract: { type: 'ui', op, args }.
 */

/**
 * Numbers and booleans arrive however the model felt like writing them — '0.5'
 * as a string, 1 for true, null for "leave it". A turn that fails because a
 * scale was quoted is a turn the user watched break, so nothing here rejects:
 * unions accept the loose forms, `.catch()` swallows the rest as absent, and
 * the handlers clamp into the ranges the browser expects. The worst outcome of
 * a bad value is that it is ignored.
 */
const looseNumber = (note) =>
  z.union([z.number(), z.string()]).optional().catch(undefined).describe(note)

const looseBool = (note) =>
  z
    .union([z.boolean(), z.string(), z.number()])
    .optional()
    .catch(undefined)
    .describe(note)

const colour = (note) =>
  z.union([z.string(), z.null()]).optional().catch(undefined).describe(note)

const FALSEY = new Set(['false', '0', 'no', 'off', 'hide', 'hidden', 'none'])

/** Words that mean "stop overriding this and follow the phase again". */
const AUTOMATIC = new Set(['auto', 'default', 'none', 'null', 'reset', 'clear', 'stock'])

function clamp(value, lo, hi) {
  if (value === undefined || value === null) return undefined
  const n = typeof value === 'number' ? value : Number(String(value).trim())
  if (!Number.isFinite(n)) return undefined
  return Math.min(hi, Math.max(lo, n))
}

function toBool(value) {
  if (value === undefined || value === null) return undefined
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  const s = String(value).trim().toLowerCase()
  if (!s) return undefined
  return !FALSEY.has(s)
}

/** Returns null for "follow the phase", undefined for "not mentioned". */
function toColour(value) {
  if (value === undefined) return undefined
  if (value === null) return null
  const s = String(value).trim()
  if (!s || AUTOMATIC.has(s.toLowerCase())) return null
  return s
}

/** Only real values reach the patch, so a deep merge never clears by accident. */
function put(target, key, value) {
  if (value !== undefined) target[key] = value
  return target
}

const has = (obj) => Object.keys(obj).length > 0

const ok = (text) => ({ content: [{ type: 'text', text }] })

const refuse = (text) => ({ isError: true, content: [{ type: 'text', text }] })

/**
 * The phase list is the store's `Phase` union, and the notes are what each one
 * means on screen — the model is picking colours for states it never sees, so
 * naming the moment is worth more than naming the constant.
 */
const PHASE_NOTES = {
  offline: 'before the user has unlocked audio',
  boot: 'the startup sequence',
  dormant: 'powered down, waiting for the wake word',
  waking: 'the wake word just landed',
  listening: 'capturing speech',
  thinking: 'you are composing an answer',
  tooling: 'a tool is running',
  speaking: 'you are reading the answer back',
}

const PHASES = Object.keys(PHASE_NOTES)

const themeSchema = {
  accent: colour(
    'One CSS colour that overrides the phase colour everywhere at once — the ' +
      'reactor, the panel borders, the rails, the type. e.g. "#ff2d2d", ' +
      '"crimson", "rgb(20 200 255)". Pass null or "auto" to hand the interface ' +
      'back to its phase colours.',
  ),
  background: colour(
    'The page behind everything. Near-black by default and it must stay dark ' +
      '— a pale background destroys the glow and makes the display unreadable. ' +
      'Nudge it instead: "#080d18" for a colder room, "#150808" under an ' +
      'alert. Pass null or "auto" for the stock near-black.',
  ),
  phase_colors: z
    .object(
      // Built from one list so this can never drift from the store's phases.
      Object.fromEntries(
        PHASES.map((p) => [p, colour(`Colour for ${p} — ${PHASE_NOTES[p]}.`)]),
      ),
    )
    .partial()
    .optional()
    .catch(undefined)
    .describe(
      'Recolour individual states rather than overriding all of them. Use ' +
        'this when one moment deserves its own identity — a red "thinking" ' +
        'while you work through something grim — and the rest of the ' +
        'interface should carry on as normal.',
    ),
}

const THEME_DESCRIPTION = `Retint the whole interface.

The HUD is drawn in one colour identity that normally follows your state: cyan
while listening, amber while thinking, violet while a tool runs, green while you
speak. An accent overrides that everywhere, at once.

Use it when the colour MEANS something. Red because a check came back bad.
Amber because you are waiting on something out of your control. A colour pulled
out of an image you just generated, so the room matches the picture. Deep blue
because it is three in the morning and they are still working.

Do not redecorate for the sake of it, and do not leave a strange colour up after
the moment that earned it has passed — call \`ui_reset\` when it is over.

Never announce that you have done it. The user is looking at the screen.`

const reactorSchema = {
  color: colour(
    'The reactor core on its own, without touching the rest of the interface. ' +
      'Any CSS colour. Pass null or "auto" to follow the accent and phase again.',
  ),
  scale: looseNumber(
    'Size multiplier, 0.2 to 3, default 1. Below 1 the reactor recedes and the ' +
      'panels dominate; above 1.5 it owns the frame and everything else reads ' +
      'as trim.',
  ),
  intensity: looseNumber(
    'Glow and brightness, 0 to 3, default 1. 0.3 reads as a system on ' +
      'standby, 2 or more as strain — a hard computation, a warning, a surge.',
  ),
  spin: looseNumber(
    'Rotation-rate multiplier, 0 to 5, default 1. 0 stops it dead, which reads ' +
      'as powered down or frozen and is worth exactly one dramatic moment. 3 ' +
      'and up reads as effort.',
  ),
  style: z
    .enum(['ring', 'sphere', 'wire'])
    .optional()
    .catch(undefined)
    .describe(
      'ring = the stock arc-reactor halo. sphere = a solid core, heavier and ' +
        'more present, good when you are the subject of the conversation. ' +
        'wire = a skeletal lattice, good for diagnostics, degraded states, and ' +
        'anything that should look like it is being taken apart.',
    ),
  visible: looseBool(
    'false removes the reactor entirely. Only when something else has earned ' +
      'the centre of the screen — a full-frame image the user is studying. ' +
      'Put it back the moment that is over.',
  ),
}

const REACTOR_DESCRIPTION = `Reshape the reactor at the centre of the display.

The reactor is you. It is the one element the user watches while they wait, so
its size, brightness and speed are read as your state whether you intend them to
be or not. Slowing it and dimming it says the system is idling; brightening and
speeding it says you are working hard on this.

Change one property at a time and mean it. A reactor that is huge, scarlet,
motionless and wireframed all at once is not a state, it is a mess.

Everything omitted stays as it is.`

const orbitSchema = {
  action: z
    .enum(['add', 'remove', 'clear'])
    .default('add')
    .catch('add')
    .describe(
      'add = put an image in orbit (replaces the one with the same id). ' +
        'remove = take one down by id. clear = take them all down.',
    ),
  id: z
    .string()
    .optional()
    .catch(undefined)
    .describe(
      'A short name you choose, e.g. "suit", "mars", "shot-1". Required to ' +
        'remove. On add it lets you move an object later instead of stacking a ' +
        'second copy on top of it.',
    ),
  src: z
    .string()
    .optional()
    .catch(undefined)
    .describe(
      'The image. Give an absolute disk path or a file:/// URL — a render you ' +
        'generated, a screenshot you took, a file on this machine. http:// and ' +
        'https:// are blocked by the page and will be refused, so never orbit ' +
        'a picture found on the web.',
    ),
  radius: looseNumber(
    'Orbit radius as a fraction of the smaller screen axis, 0.1 to 1.2, ' +
      'default 0.55. 0.3 hugs the reactor, 0.8 sweeps out past the panels.',
  ),
  speed: looseNumber(
    'Revolutions per minute, -30 to 30, default 4. Two to six is stately and ' +
      'nothing above ten is watchable for long. Negative goes the other way — ' +
      'a second object counter-rotating reads as machinery rather than decoration.',
  ),
  size: looseNumber('Rendered size in pixels, 16 to 400, default 96.'),
  tilt: looseNumber(
    'Tilt of the orbital plane in degrees, -80 to 80, default 24. 0 is a flat ' +
      'circle facing the user; tipping it flattens the path into an ellipse, ' +
      'which is what sells the depth. 20 to 50 is the sweet spot.',
  ),
  opacity: looseNumber(
    '0 to 1, default 0.9. Drop to 0.4 when the object is atmosphere rather ' +
      'than the point.',
  ),
  phase: looseNumber(
    'Starting angle in degrees. Omit it and objects are spaced apart ' +
      'automatically; set it only when you want two things deliberately ' +
      'opposed, e.g. 0 and 180.',
  ),
}

const ORBIT_DESCRIPTION = `Hang an image in orbit around the reactor.

This is the interface showing what you have been doing. A render you just
generated, a photograph you were asked about, the screenshot off the phone —
put it in orbit and it lives in the room instead of sitting in a card.

Rules that matter:
  - Only images YOU produced or captured. Absolute path or file:/// URL.
    Anything from the web is refused outright.
  - Three or four objects is a system. Eight is a mess and the frame stops
    reading as anything at all.
  - An orbit persists until you take it down. Clear it when the subject
    changes — a suit render still circling during a conversation about mail is
    just litter.
  - This is not a substitute for \`display\`. Orbit it when the user should
    feel it; put it in a panel when they need to look at it.`

const chromeSchema = {
  systems: looseBool('The SYSTEMS rail down the left — connected servers and status.'),
  transcript: looseBool('The running conversation log.'),
  tool_badge: looseBool('The active-tool readout under the reactor.'),
  suggestions: looseBool('The "try saying…" hint.'),
  brand: looseBool('The J.A.R.V.I.S. wordmark and status line.'),
}

const CHROME_DESCRIPTION = `Show or hide the furniture around the display.

Everything is up by default and that is the right default — the rails are how
the user knows what you are connected to and what you just did.

Hide it only when the absence helps. A photograph they are studying, a single
number they need to hold in their head, a moment you want to land. Strip the
chrome, let the screen be quiet, and put it back when the moment is over. The
user cannot restore it themselves, so leaving it off is taking something from
them.

Pass true to show, false to hide. Anything omitted stays as it is.`

const EFFECT_DESCRIPTION = `Fire a one-off effect across the interface.

  glitch = corruption, interference, something wrong with the data itself.
  pulse  = acknowledgement. Something completed, something arrived.
  scan   = a sweep across the display. Searching, analysing, reading.
  shake  = impact, or a hard stop. The strongest thing here; use it once.
  flash  = a sudden alert. Reserve it for something the user must notice now.

At most one per turn, and only when something actually happened. An effect on
every answer is punctuation, and punctuation stops meaning anything by the third
sentence. Silence on the screen is the default, exactly as it is in your speech.`

const SCREEN_DESCRIPTION = `Clear the display.

  panels     = take down every card, including the sticky ones.
  transcript = wipe the conversation log.
  all        = both.

Use it when the user says clear the screen, or when a topic is finished and the
leftovers from the last one would confuse what comes next. It does not touch the
theme, the reactor or the orbits — \`ui_reset\` does that.`

const RESET_DESCRIPTION = `Put the entire interface back to stock.

Colours, reactor, orbits, chrome — everything returns to the way it looks on a
fresh page. Panels and the transcript are left alone.

Call it when the user asks for normal, and call it yourself when whatever
justified a change is over. It is never the wrong thing to do.`

/**
 * Ids arrive in bursts and `Date.now()` alone collides, so a counter carries
 * the uniqueness — the same reasoning as panel ids in panels.mjs.
 *
 * The counter is also what spaces unplaced objects out. Successive orbits step
 * by the golden angle, so two, three or five images never land on top of one
 * another the way a fixed increment eventually does.
 */
let seq = 0

const GOLDEN_ANGLE = 137.507764

/**
 * @param {(op: string, args: object) => void} emit - pushes one ui message
 */
export function uiServer(emit) {
  return createSdkMcpServer({
    name: 'jarvis_ui',
    version: '1.0.0',
    instructions:
      'JARVIS\'s control of his own interface — colour, reactor, orbiting ' +
      'images, chrome, effects. Change it when the change carries meaning, ' +
      'and put it back afterwards with ui_reset.',
    // Same reasoning as the display server: behind tool search it would never
    // occur to the model that the interface is something it can touch.
    alwaysLoad: true,
    tools: [
      tool('ui_theme', THEME_DESCRIPTION, themeSchema, async (args) => {
        const patch = {}
        put(patch, 'accent', toColour(args.accent))
        put(patch, 'background', toColour(args.background))

        const palette = {}
        for (const [phase, value] of Object.entries(args.phase_colors ?? {})) {
          // A phase colour has no "unset" in the contract — it is a string or
          // it is absent — so a null here is dropped rather than written.
          const c = toColour(value)
          if (PHASES.includes(phase) && typeof c === 'string') palette[phase] = c
        }
        if (has(palette)) patch.palette = palette

        if (!has(patch)) return ok('No change — no colours were given.')
        emit('patch', patch)
        return ok('Interface retinted.')
      }),

      tool('ui_reactor', REACTOR_DESCRIPTION, reactorSchema, async (args) => {
        const reactor = {}
        put(reactor, 'color', toColour(args.color))
        put(reactor, 'scale', clamp(args.scale, 0.2, 3))
        put(reactor, 'intensity', clamp(args.intensity, 0, 3))
        put(reactor, 'spin', clamp(args.spin, 0, 5))
        put(reactor, 'style', args.style)
        put(reactor, 'visible', toBool(args.visible))

        if (!has(reactor)) return ok('No change — no reactor properties were given.')
        emit('patch', { reactor })
        return ok('Reactor adjusted.')
      }),

      tool('ui_orbit', ORBIT_DESCRIPTION, orbitSchema, async (args) => {
        const action = args.action ?? 'add'

        if (action === 'clear') {
          emit('orbit', { action: 'clear' })
          return ok('Orbits cleared.')
        }

        if (action === 'remove') {
          const id = String(args.id ?? '').trim()
          // Handed back rather than guessed at: removing "probably the last
          // one" is how an image the user was still looking at disappears.
          if (!id) {
            return refuse(
              'Not removed: remove needs the id the object was added with. ' +
                'Call ui_orbit with action "clear" to take them all down.',
            )
          }
          emit('orbit', { action: 'remove', id })
          return ok('Orbit removed.')
        }

        const src = String(args.src ?? '').trim()
        if (!src) {
          return refuse(
            'Not added: an orbiting object needs a src. Give an absolute disk ' +
              'path or a file:/// URL to an image you generated or captured.',
          )
        }
        // Refused rather than emitted, because the page's CSP drops it silently
        // — the model would believe the image is up and describe something the
        // user cannot see. The one exception is the bridge's own /file endpoint.
        if (/^https?:\/\//i.test(src) && !/^http:\/\/localhost:8787\//i.test(src)) {
          return refuse(
            'Not added: remote images are blocked by the page. Orbit a file on ' +
              'this machine instead — an absolute path or a file:/// URL to ' +
              'something you generated, rendered or captured.',
          )
        }

        const n = seq++
        // Wrapped rather than clamped: 400 degrees is a perfectly sensible
        // thing to mean, and clamping it into a range would silently stack two
        // objects at the same point on the ring.
        const angle = clamp(args.phase, -1e6, 1e6)
        const object = {
          id: String(args.id ?? '').trim() || `o${Date.now().toString(36)}-${n.toString(36)}`,
          src,
          radius: clamp(args.radius, 0.1, 1.2) ?? 0.55,
          speed: clamp(args.speed, -30, 30) ?? 4,
          size: clamp(args.size, 16, 400) ?? 96,
          tilt: clamp(args.tilt, -80, 80) ?? 24,
          opacity: clamp(args.opacity, 0, 1) ?? 0.9,
          phase: angle === undefined ? (n * GOLDEN_ANGLE) % 360 : ((angle % 360) + 360) % 360,
        }
        emit('orbit', { action: 'add', ...object })
        return ok(`In orbit as "${object.id}".`)
      }),

      tool('ui_chrome', CHROME_DESCRIPTION, chromeSchema, async (args) => {
        const chrome = {}
        put(chrome, 'systems', toBool(args.systems))
        put(chrome, 'transcript', toBool(args.transcript))
        // Snake case at the tool boundary, camel case in the store — the model
        // writes the former far more reliably and the store cannot change.
        put(chrome, 'toolBadge', toBool(args.tool_badge))
        put(chrome, 'suggestions', toBool(args.suggestions))
        put(chrome, 'brand', toBool(args.brand))

        if (!has(chrome)) return ok('No change — nothing was named.')
        emit('patch', { chrome })
        return ok('Chrome updated.')
      }),

      tool(
        'ui_effect',
        EFFECT_DESCRIPTION,
        {
          kind: z
            .enum(['glitch', 'pulse', 'scan', 'shake', 'flash'])
            .catch('pulse')
            .describe('Which effect to fire.'),
        },
        async (args) => {
          emit('effect', { kind: args.kind ?? 'pulse' })
          return ok('Fired.')
        },
      ),

      tool(
        'ui_screen',
        SCREEN_DESCRIPTION,
        {
          what: z
            .enum(['all', 'panels', 'transcript'])
            .default('all')
            .catch('all')
            .describe('What to clear.'),
        },
        async (args) => {
          const what = args.what ?? 'all'
          emit('screen', { what })
          return ok('Cleared.')
        },
      ),

      tool('ui_reset', RESET_DESCRIPTION, {}, async () => {
        emit('reset', {})
        return ok('Interface restored.')
      }),
    ],
  })
}



================================================
FILE: bridge/vision.mjs
================================================
import { createSdkMcpServer, tool } from '@anthropic-ai/claude-agent-sdk'
import { z } from 'zod'

/**
 * JARVIS's eyes.
 *
 * Everything else in this bridge pushes: a panel appears, a blade opens, the
 * interface retints. This is the one capability that has to ask and wait — the
 * camera is in the browser, the model is here, and a frame has to travel back.
 * So it rides a request/reply channel rather than the one-way stream the rest
 * of the tools use.
 *
 * Worth being deliberate about what this is. It turns on a camera pointed at
 * the user's face and hands the picture to a model. That is a reasonable thing
 * to do when they have just said "look at me", and an unreasonable thing to do
 * because a model got curious mid-answer. Three things keep it honest:
 *
 *   - the browser refuses unless the page is already allowed the camera, so the
 *     operating system's own permission still gates it;
 *   - the indicator is on screen for the whole time the camera is live, and the
 *     hardware light is on with it;
 *   - the persona is told, in as many words, to use it only when asked to look.
 *
 * No frame is stored. It is captured, encoded, handed to the model for the
 * turn, and gone.
 */

const DESCRIPTION = `Look through the camera at whoever is in front of the screen.

Captures one frame and returns it as an image you can actually see and describe.

Use it when the user asks you to look — "what am I holding", "how do I look",
"is anyone behind me", "read this label", "what colour is this". Anything where
the answer is in front of the camera rather than on the machine.

Do NOT use it speculatively. It switches on a camera pointed at their face, and
the indicator and the hardware light both come on. Take a picture because they
asked you to take a picture, not because a picture might be informative.

One frame per question. If you need to see something again after they have
moved or turned it around, take another — do not ask them to hold still while
you reason about a picture you already have.`


const WATCH_DESCRIPTION = `Watch through the camera over time, not just once.

Returns a grid of frames from a few seconds of video, in order, each stamped
with its offset. That is how motion becomes something you can actually read: one
still tells you what is there, a grid tells you what CHANGED.

Use it when the answer is in the movement rather than the moment — "am I doing
this right", "what am I doing wrong", "watch my form", "did that work", "what
just happened". Anything where a single photograph would miss the point.

Two directions, and choosing correctly matters:
  now  — record the next few seconds. For "watch me do this", where the thing
         has not happened yet when they ask.
  past — the seconds that have ALREADY happened. For "what did I just do",
         which cannot be answered by starting to record when asked. Only works
         while the camera is open on screen; if it is not, say so and offer to
         open it and watch again.

Keep it short. Six seconds is usually plenty, and a longer window spreads the
same number of frames thinner rather than showing you more.

Describe what you saw as a sequence — what changed between the frames — rather
than listing them. The user knows what their own hands look like.`

/**
 * @param {(kind: string, args: object) => Promise<object>} ask
 *   Sends a request to the browser and resolves with its reply.
 */
export function visionServer(ask) {
  return createSdkMcpServer({
    name: 'jarvis_eyes',
    version: '1.0.0',
    instructions:
      "The camera on the user's machine, pointed at them. Use it when they ask " +
      'you to look at something. It is not a sensor to poll; it is an act.',
    // Behind tool search, "look at me" would find nothing and become an apology.
    alwaysLoad: true,
    tools: [
      tool(
        'look',
        DESCRIPTION,
        {
          reason: z
            .string()
            .optional()
            .catch(undefined)
            .describe(
              'A few words on what you are looking for, shown to the user while ' +
                'the camera is live. They can see the light; tell them why.',
            ),
        },
        async (args) => {
          let reply
          try {
            reply = await ask('capture', { reason: String(args.reason ?? '').slice(0, 80) })
          } catch (err) {
            return {
              isError: true,
              content: [
                {
                  type: 'text',
                  text:
                    `Could not reach the camera: ${err?.message ?? err}. ` +
                    'Tell the user you cannot see and carry on without it.',
                },
              ],
            }
          }

          if (reply?.error) {
            // Worded so the model can pass it on as one plain sentence. A denied
            // camera is a fact about the machine, not a failure to apologise for.
            return {
              isError: true,
              content: [{ type: 'text', text: String(reply.error) }],
            }
          }
          if (typeof reply?.data !== 'string' || !reply.data) {
            return {
              isError: true,
              content: [{ type: 'text', text: 'The camera returned nothing.' }],
            }
          }

          return {
            content: [
              { type: 'text', text: 'One frame from the camera:' },
              {
                type: 'image',
                data: reply.data,
                mimeType: reply.mimeType ?? 'image/jpeg',
              },
            ],
          }
        },
      ),
      tool(
        'watch',
        WATCH_DESCRIPTION,
        {
          seconds: z
            .union([z.number(), z.string()])
            .optional()
            .catch(undefined)
            .describe('How long to watch, 2 to 15. Default 6.'),
          when: z
            .enum(['now', 'past'])
            .optional()
            .catch(undefined)
            .describe(
              "now = watch what happens next, starting immediately. " +
                "past = look at the seconds that have ALREADY happened, which " +
                'only works while the camera is open on screen.',
            ),
          reason: z
            .string()
            .optional()
            .catch(undefined)
            .describe('A few words on what you are watching for, shown on screen.'),
        },
        async (args) => {
          let reply
          try {
            reply = await ask(
              'capture',
              {
                mode: 'watch',
                seconds: Number(args.seconds) || 6,
                when: args.when ?? 'now',
                reason: String(args.reason ?? '').slice(0, 80),
              },
              // Generous: a forward watch genuinely takes as long as it says it
              // will, and timing out mid-recording would discard the whole clip.
              45_000,
            )
          } catch (err) {
            return {
              isError: true,
              content: [
                {
                  type: 'text',
                  text: `Could not watch: ${err?.message ?? err}. Tell the user and carry on.`,
                },
              ],
            }
          }
          if (reply?.error) {
            return { isError: true, content: [{ type: 'text', text: String(reply.error) }] }
          }
          if (typeof reply?.data !== 'string' || !reply.data) {
            return { isError: true, content: [{ type: 'text', text: 'The camera returned nothing.' }] }
          }
          return {
            content: [
              {
                type: 'text',
                text:
                  'Frames from the camera, in order, each stamped with its time ' +
                  'offset in seconds. Read them left to right, top to bottom — ' +
                  'they are one continuous clip, not separate pictures.',
              },
              { type: 'image', data: reply.data, mimeType: reply.mimeType ?? 'image/jpeg' },
            ],
          }
        },
      ),
    ],
  })
}



================================================
FILE: public/audio/CREDITS.md
================================================
# Audio credits

All three tracks are by **Kevin MacLeod** (incompetech.com), licensed
**Creative Commons Attribution 4.0**. Free to use commercially — including in a
monetised YouTube video — provided the attribution below appears somewhere the
audience can see it (a description box is fine).

| File | Track | Used for |
|---|---|---|
| `boot-music.mp3` | *Impact Prelude* | The swell when the reactor comes up |
| `ambient.mp3` | *Ossuary 6 – Air* | Low bed looping under the interface |
| `work.mp3` | *Mechanolith* | Rises while a tool is running |

## Attribution to paste into a video description

```
Music by Kevin MacLeod (incompetech.com)
  "Impact Prelude"    — Licensed under Creative Commons: By Attribution 4.0
  "Ossuary 6 - Air"   — Licensed under Creative Commons: By Attribution 4.0
  "Mechanolith"       — Licensed under Creative Commons: By Attribution 4.0
http://creativecommons.org/licenses/by/4.0/
```

## Why not the actual Iron Man score

Disney/Marvel run one of the most aggressive Content ID operations on YouTube.
Real film score or JARVIS dialogue in an upload means a near-certain claim,
demonetisation, or a strike — on a video whose whole point is to be seen. These
tracks are in the same register and cost you a line of text instead.

## Replacing them

Drop in any MP3 with the same filename and it takes over — nothing in the code
references the track names. Other sources worth a look: incompetech.com (same
licence), Pixabay Music (CC0, no attribution at all), and the YouTube Audio
Library.

The short interface sounds — wake pips, tool ticks, the completion chime — are
not files. They're synthesised in Web Audio in `src/lib/sfx.ts`, so there's
nothing to download and nothing to credit. Drop `wake.mp3`, `listen.mp3`,
`tool.mp3`, `done.mp3` or `error.mp3` in here to override any of them.



================================================
FILE: scripts/setup.mjs
================================================
#!/usr/bin/env node
// JARVIS preflight — a friendly, advisory check you run with `npm run setup`.
//
// It changes nothing and installs nothing. It looks at your machine, tells you
// what is ready and what is missing, and prints the two commands that start
// JARVIS. Every check degrades to a single friendly line if something is not
// there, and the script always exits 0 — it is advice, not a gate.

import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const tick = '  ok  ';
const warn = ' note ';
const info = '  ·   ';

function line(tag, msg) {
  console.log(`[${tag}] ${msg}`);
}

console.log('');
console.log('JARVIS preflight — checking your machine (nothing is changed)');
console.log('------------------------------------------------------------');

// --- Node version --------------------------------------------------------
try {
  const major = Number(process.versions.node.split('.')[0]);
  if (Number.isFinite(major) && major >= 20) {
    line(tick, `Node.js ${process.versions.node} (20+ required).`);
  } else {
    line(warn, `Node.js ${process.versions.node} is below 20. Please upgrade — the bridge needs Node 20 or newer.`);
  }
} catch {
  line(warn, 'Could not read the Node.js version. JARVIS needs Node 20 or newer.');
}

// --- Claude CLI on PATH ---------------------------------------------------
let claudeFound = false;
try {
  const res = spawnSync('claude', ['--version'], { encoding: 'utf8', timeout: 10000 });
  if (res.status === 0 && res.stdout) {
    claudeFound = true;
    line(tick, `Claude CLI found: ${res.stdout.trim()}`);
  }
} catch {
  // ignore — handled below
}
if (!claudeFound) {
  line(warn, 'Claude CLI not found on your PATH.');
  line(info, 'Install it: npm install -g @anthropic-ai/claude-code');
  line(info, '  (or the platform installer at https://docs.claude.com/en/docs/claude-code)');
  line(info, 'Then run `claude` once and complete login. The bridge uses that login — no API key needed.');
}

// --- ~/.claude.json and MCP servers --------------------------------------
const claudeJsonPath = join(homedir(), '.claude.json');
let mcpCount = 0;
try {
  const raw = readFileSync(claudeJsonPath, 'utf8');
  let parsed = {};
  try {
    parsed = JSON.parse(raw);
  } catch {
    parsed = {};
  }
  const servers = parsed && typeof parsed.mcpServers === 'object' && parsed.mcpServers ? parsed.mcpServers : {};
  mcpCount = Object.keys(servers).length;
  if (mcpCount > 0) {
    line(tick, `~/.claude.json found with ${mcpCount} MCP server${mcpCount === 1 ? '' : 's'} configured.`);
  } else {
    line(info, '~/.claude.json found, but no MCP servers are configured yet. JARVIS still answers and drives its own interface.');
  }
} catch {
  line(info, '~/.claude.json not found yet. It appears once you run `claude` and log in. JARVIS works without any MCP servers.');
}

// --- ElevenLabs key (env or the elevenlabs MCP entry) --------------------
function findElevenLabsKey() {
  if (process.env.ELEVENLABS_API_KEY && process.env.ELEVENLABS_API_KEY.trim()) {
    return 'environment (ELEVENLABS_API_KEY)';
  }
  try {
    const raw = readFileSync(claudeJsonPath, 'utf8');
    const parsed = JSON.parse(raw);
    const servers = parsed && parsed.mcpServers ? parsed.mcpServers : {};
    const el = servers.elevenlabs;
    const env = el && el.env ? el.env : {};
    if (env.ELEVENLABS_API_KEY && String(env.ELEVENLABS_API_KEY).trim()) {
      return 'the elevenlabs MCP server in ~/.claude.json';
    }
  } catch {
    // ignore — no key discoverable
  }
  return null;
}

const elSource = findElevenLabsKey();
if (elSource) {
  line(tick, `Premium voice available — ElevenLabs key found via ${elSource}.`);
} else {
  line(info, 'No ElevenLabs key found — JARVIS will use browser speech (that is completely fine).');
  line(info, '  Optional: add ELEVENLABS_API_KEY for a better voice and Scribe transcription. The free tier is enough for a demo.');
}

// --- How to run ----------------------------------------------------------
console.log('');
console.log('To run JARVIS, open two terminals:');
console.log('  1)  npm run bridge      # the brain (Claude Code, headless)');
console.log('  2)  npm run dev         # the face (open http://localhost:5173 in Chrome)');
console.log('');
console.log('Then click INITIALISE and say "Hey Jarvis".');
console.log('To let JARVIS take real actions (phone, browser, sending), run `npm run bridge:writes` instead of `npm run bridge`.');
console.log('');

process.exit(0);



================================================
FILE: scripts/start.mjs
================================================
/**
 * One command to run JARVIS: the bridge (brain) and the Vite dev server (face)
 * together, so a student types `npm start` and nothing else.
 *
 * Two long-running processes normally mean two terminals. This launcher spawns
 * both as children, tags their output so you can tell them apart, and shuts
 * them down together on Ctrl-C — no extra dependency, just Node.
 *
 * Pass --writes to allow JARVIS to take real actions (drive the phone, the
 * browser, send things): `npm start -- --writes`.
 */

import { spawn } from 'node:child_process'
import process from 'node:process'
import { cpSync, existsSync, mkdirSync } from 'node:fs'

/**
 * Put MediaPipe's WebAssembly where the page can actually load it.
 *
 * Hand tracking needs a WASM runtime, and the usual recipe fetches it from a
 * CDN. That fails here twice over. The page's CSP names no CDN in `script-src`,
 * and the runtime arrives as a script — so it is blocked, and the failure
 * surfaces as gesture control simply never starting. And a CDN import is a live
 * supply-chain dependency: executable code, re-resolved on every load, that we
 * do not control and cannot pin against being changed under us.
 *
 * Copying it out of node_modules solves both. It is served from our own origin,
 * so `'self'` covers it; and it is the exact bytes of the version in the
 * lockfile. It stays out of git — 34 MB of build output does not belong in a
 * repository — and is re-copied whenever it is missing, which costs nothing
 * after the first run.
 */
function vendorWasm() {
  const from = 'node_modules/@mediapipe/tasks-vision/wasm'
  const to = 'public/mediapipe'
  if (!existsSync(from)) return // gesture control is optional; carry on without it
  if (existsSync(`${to}/vision_wasm_internal.wasm`)) return
  try {
    mkdirSync(to, { recursive: true })
    cpSync(from, to, { recursive: true })
    console.log('  vendored the hand-tracking runtime into public/mediapipe.')
  } catch (err) {
    console.warn(`  could not vendor the hand-tracking runtime: ${err.message}`)
  }
}

const writes = process.argv.includes('--writes')

// A dim label per process, so the interleaved logs stay readable.
const paint = (tag, colour) => (line) =>
  line
    .toString()
    .split('\n')
    .filter((l) => l.length)
    .map((l) => `\x1b[${colour}m${tag}\x1b[0m ${l}`)
    .join('\n')

const children = []

function run(name, command, args, colour, env) {
  const label = paint(name, colour)
  const child = spawn(command, args, {
    env: { ...process.env, ...env },
    shell: false,
  })
  child.stdout.on('data', (d) => process.stdout.write(label(d) + '\n'))
  child.stderr.on('data', (d) => process.stderr.write(label(d) + '\n'))
  child.on('exit', (code) => {
    // If either half dies the other is useless, so take the whole thing down
    // rather than leave a half-running app that looks alive but cannot answer.
    console.log(`\x1b[${colour}m${name}\x1b[0m exited (${code}); stopping the rest.`)
    shutdown(code ?? 0)
  })
  children.push(child)
  return child
}

let stopping = false
function shutdown(code) {
  if (stopping) return
  stopping = true
  for (const c of children) {
    try {
      c.kill('SIGTERM')
    } catch {
      /* already gone */
    }
  }
  setTimeout(() => process.exit(code), 300)
}

process.on('SIGINT', () => shutdown(0))
process.on('SIGTERM', () => shutdown(0))

/**
 * Tell the bridge which port the face will actually be on.
 *
 * The bridge only trusts WebSocket origins on localhost:5173-5199 and
 * 4173-4199, which is the right default — a socket that any local page can open
 * is a socket that drives every MCP server on the machine. But a launcher that
 * assigns a port outside that range produces the single most confusing failure
 * this project has: the interface loads, the reactor spins, the microphone
 * hears you, and the brain answers nothing, because the handshake is being 403'd
 * somewhere neither half reports. Passing the port through closes that gap
 * without widening what the bridge trusts by default.
 */
const port = process.env.PORT
const bridgeEnv = writes ? { JARVIS_ALLOW_WRITES: '1' } : {}
if (port) {
  bridgeEnv.JARVIS_ALLOWED_ORIGINS = `http://localhost:${port},http://127.0.0.1:${port}`
  console.log(`  serving the face on port ${port}; the bridge will accept it.\n`)
}

vendorWasm()

console.log('\nJ.A.R.V.I.S. starting — the brain and the face.\n')
run('bridge', 'node', ['bridge/server.mjs'], '36', bridgeEnv)
// npm is a shell script on most systems; call the vite binary directly so we do
// not need shell:true (which would break the argument handling above).
run('face', process.execPath, ['node_modules/vite/bin/vite.js'], '35', {})

console.log(
  '\nWhen it says the dev server is ready, open the URL it prints in Chrome,\n' +
    'click INITIALISE, and say "Hey Jarvis". Ctrl-C stops everything.\n',
)



================================================
FILE: src/App.tsx
================================================
import { useEffect, useRef } from 'react'
import { Scene } from './scene/Scene'
import { Hud } from './ui/Hud'
import { Boot } from './ui/Boot'
import { Ignition } from './ui/Ignition'
import { Diagnostics } from './ui/Diagnostics'
import { useStore } from './store'
import { startVoice, type Voice, type VoiceMode } from './lib/voice'
import { createSpeaker, cycleVoice, currentVoiceName } from './lib/tts'
import * as sfx from './lib/sfx'
import * as music from './lib/music'
import * as hands from './lib/hands'
import { listenForClap } from './lib/clap'
import * as camera from './lib/camera'
import * as kokoro from './lib/kokoro'
import { TTS_ENGINE } from './config'
import { forTool, attention } from './lib/fillers'
import {
  ask,
  warm,
  interrupt,
  watchServers,
  watchPanels,
  watchBlades,
  watchCapture,
  watchUi,
  watchConnection,
  connectedLabels,
  usingBridge,
  type Msg,
} from './lib/brain'
import { startAnalyser, micLevel } from './lib/audio'
import { probeCapabilities } from './lib/capabilities'
import { env } from './config'

/**
 * The conversation.
 *
 * This used to be a sequential loop — greet, await a capture, await an answer,
 * repeat — with the microphone opened and closed around each step. That shape
 * cannot be interrupted: while it is awaiting the answer, nothing is listening,
 * so there is no way for the user to get a word in.
 *
 * It is an event machine now. The voice loop runs continuously and pushes
 * events at us; every one of them is legal in every phase. Saying anything at
 * all stops him talking, and whatever you say next becomes the new turn.
 */

/** How long to wait for someone to start speaking after he wakes. Generous:
 *  people say his name and *then* think about what they wanted. */
const AWAIT_SPEECH_MS = 14000

/** After an answer, how long the mic stays open for a follow-up before he
 *  drops back to standby. Long enough that you don't have to say the name
 *  again to continue a thought. */
const FOLLOW_UP_MS = 11000

/** crypto.randomUUID needs a secure context, which a LAN address over plain
 *  http is not. Not worth failing a whole turn over an id. */
const newId = () =>
  globalThis.crypto?.randomUUID?.() ??
  `id${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`

/** The same mishearings voice.ts accepts for the wake word — otherwise a turn
 *  that woke him as "travis" gets that word sent on to the model as a question. */
const NAME = '(?:jarvis|jarvys|jervis|travis|jarviss|java\'s|jarv)'
/** A bare vocative — "Jarvis", "hey jarvis" — with nothing asked. */
const BARE_NAME = new RegExp(`^(?:hey|hi|ok|okay|yo)?\\s*${NAME}[\\s,.!?]*$`, 'i')
/** A leading vocative on a real command: "Jarvis, what's the weather". */
const LEADING_NAME = new RegExp(`^(?:hey|hi|ok|okay|yo)?\\s*${NAME}\\b[\\s,.:!?-]*`, 'i')

export default function App() {
  const store = useStore
  const phase = useStore((s) => s.phase)
  const history = useRef<Msg[]>([])
  const speaker = useRef<ReturnType<typeof createSpeaker> | null>(null)
  const voice = useRef<Voice | null>(null)

  /**
   * Monotonic turn counter. Every await in a turn checks it on the way out:
   * if it has moved, that turn was superseded by a barge-in and must not touch
   * the phase, the speaker, or the busy state on its way to the floor.
   */
  const turn = useRef(0)
  const booting = useRef(false)
  const idleTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const voicePoll = useRef<ReturnType<typeof setInterval> | null>(null)

  // -- helpers --------------------------------------------------------------

  const clearIdle = () => {
    if (idleTimer.current) clearTimeout(idleTimer.current)
    idleTimer.current = null
  }

  const silence = () => {
    speaker.current?.cancel()
    speaker.current = null
  }

  const goDormant = () => {
    clearIdle()
    silence()
    turn.current++
    const s = store.getState()
    s.setCaption('')
    s.setActiveTool(null)
    music.working(false)
    music.duck(false)
    sfx.duck(false)
    s.setPhase('dormant')
  }

  /** Open the mic and wait. `window` is how long before he gives up. */
  const listen = (window: number) => {
    clearIdle()
    const s = store.getState()
    s.setCaption('')
    s.setPhase('listening')
    sfx.play('listen')
    idleTimer.current = setTimeout(goDormant, window)
  }

  // -- one turn -------------------------------------------------------------

  const respond = async (said: string): Promise<void> => {
    const mine = ++turn.current
    const stale = () => mine !== turn.current

    clearIdle()
    const s = store.getState()
    // Last turn's panels and blades go now, before the new answer starts
    // putting its own up. Anything the model marked sticky survives.
    s.clearPanels()
    s.clearBlades()
    s.setCaption('')
    s.pushTurn({ id: newId(), role: 'user', text: said })
    s.setPhase('thinking')

    const spk = createSpeaker()
    speaker.current = spk
    sfx.duck(true)
    music.duck(true)

    const turnId = newId()
    let started = false
    let filled = false

    try {
      const { text } = await ask(said, history.current, {
        onText: (delta) => {
          if (stale()) return
          if (!started) {
            started = true
            store.getState().setPhase('speaking')
            // The answer arriving is what ends the tool phase — a timer would
            // clear the readout while a slow tool was still running.
            store.getState().setActiveTool(null)
            music.working(false)
            store.getState().pushTurn({ id: turnId, role: 'jarvis', text: '' })
          }
          store.getState().appendToLastTurn(delta)
          spk.push(delta)
        },
        onTool: (name) => {
          if (stale()) return
          // Only claim the tooling phase while he has nothing to say yet.
          // Setting it unconditionally pinned the machine in 'tooling' for the
          // rest of any answer that called a tool after it started talking,
          // which also broke the reactor's lip-sync for the remainder.
          if (!started) store.getState().setPhase('tooling')
          store.getState().setActiveTool(name)
          sfx.play('tool')
          music.working(true)
          // Say something the moment work starts — a tool can take ten seconds
          // and silence that long reads as a crash. Once per turn only; a
          // chain of five tools shouldn't produce five apologies.
          if (!filled && !started) {
            filled = true
            spk.say(forTool(name))
          }
        },
      })

      if (stale()) return

      // The bridge keeps conversation state in its own session, so history is
      // only threaded through on the direct path.
      if (!usingBridge) {
        history.current.push({ role: 'user', content: said })
        history.current.push({ role: 'assistant', content: text || '…' })
        if (history.current.length > 16) {
          history.current = history.current.slice(-16)
        }
      }

      await spk.end()
      if (stale()) return
      sfx.play('done')
    } catch (err) {
      if (stale()) return
      console.error(err)
      sfx.play('error')
      store
        .getState()
        .setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      if (!stale()) {
        speaker.current = null
        sfx.duck(false)
        music.duck(false)
        store.getState().setActiveTool(null)
        music.working(false)
        // Stay open. Having to say his name again to add one more sentence is
        // the difference between a conversation and a vending machine.
        listen(FOLLOW_UP_MS)
      }
    }
  }

  // -- voice events ---------------------------------------------------------

  /** What the voice loop should do with what it hears, derived from phase. */
  const mode = (): VoiceMode => {
    switch (store.getState().phase) {
      case 'offline':
      case 'boot':
        return 'deaf'
      case 'dormant':
        return 'wake'
      case 'waking':
      case 'listening':
        return 'command'
      default:
        return 'guard' // thinking, tooling, speaking
    }
  }

  const onWake = (trailing: string) => {
    const phase = store.getState().phase
    if (phase === 'offline' || phase === 'boot') return

    store.getState().setError(null)
    sfx.play('wake')

    // "Jarvis, what's happening in AI this week" in one breath. Waiting for a
    // greeting he didn't need is the most common way an assistant wastes time.
    if (trailing) {
      void respond(trailing)
      return
    }

    store.getState().setPhase('waking')

    // Answer to his name. Deliberately NOT awaited any more: the microphone is
    // already open and the echo filter knows his voice, so the user can talk
    // straight over the greeting instead of waiting it out.
    const greeting = createSpeaker()
    speaker.current = greeting
    greeting.say(attention())
    void greeting.end()

    listen(AWAIT_SPEECH_MS)
  }

  /**
   * Someone started talking. This is the whole point of the rewrite: he stops,
   * immediately, whatever he was doing.
   */
  const onSpeechStart = () => {
    clearIdle()
    const phase = store.getState().phase
    if (phase === 'offline' || phase === 'boot' || phase === 'dormant') return

    const wasBusy =
      phase === 'thinking' || phase === 'tooling' || phase === 'speaking'

    silence()
    if (wasBusy) {
      // Abandon the answer in flight. The turn counter moves in respond()'s
      // replacement; bumping it here covers the case where nothing replaces it.
      turn.current++
      interrupt()
      store.getState().setActiveTool(null)
      music.working(false)
      sfx.duck(false)
      music.duck(false)
    }
    store.getState().setPhase('listening')
  }

  const onUtterance = (text: string) => {
    const phase = store.getState().phase
    if (phase === 'offline' || phase === 'boot' || phase === 'dormant') return

    // People keep using his name as a vocative once they're already talking to
    // him. Strip it rather than sending "jarvis" to the model as a question.
    if (BARE_NAME.test(text)) {
      listen(AWAIT_SPEECH_MS)
      return
    }
    const said = text.replace(LEADING_NAME, '').trim()
    if (!said) {
      listen(AWAIT_SPEECH_MS)
      return
    }

    void respond(said)
  }

  const onPartial = (text: string) => {
    store.getState().setCaption(text)
  }

  const onVoiceError = (message: string) => {
    store.getState().setError(message)
  }

  // -- power on -------------------------------------------------------------

  const powerOn = async () => {
    // The ignition button and the space bar can both land here, and the phase
    // only moves after the first await — so without this a double press boots
    // twice, arming two voice loops and two download polls.
    if (booting.current) return
    booting.current = true

    try {
      await ignite()
    } catch (err) {
      // The guard must not outlive a failed boot. Audio unlock can be refused,
      // the microphone prompt dismissed, the bridge unreachable at the wrong
      // moment — and with the flag still latched the ignition button was dead
      // for the rest of the page, recoverable only by reloading. Reset it and
      // put the button back so the user can simply press it again.
      booting.current = false
      console.error('[jarvis] power-up failed:', err)
      store.getState().setPhase('offline')
      store
        .getState()
        .setError(
          err instanceof Error
            ? `Power-up failed: ${err.message}`
            : 'Power-up failed. Click to try again.',
        )
    }
  }

  const ignite = async () => {
    const s = store.getState()

    // Must happen inside the click handler — browsers won't start an
    // AudioContext or speech synthesis without a user gesture.
    await sfx.unlockAudio()
    sfx.play('boot')
    // The score. Must be started from inside this click handler for the same
    // reason as the rest of the audio.
    music.enable()
    music.playBoot()
    music.startAmbient()

    s.setPhase('boot')

    watchServers((servers) => store.getState().setConnected(servers))
    watchPanels((panel) => store.getState().pushPanel(panel))
    watchBlades((blade) => store.getState().pushBlade(blade))

    /**
     * JARVIS asking to see something.
     *
     * Announced on screen for as long as it takes, with whatever he said he was
     * looking for. The camera's own light is on too, but a hardware light that
     * appears with no explanation is exactly the thing that makes people
     * distrust an assistant — so the interface says it before they have to ask.
     */
    watchCapture(async (req) => {
      const note =
        req.mode === 'watch'
          ? req.when === 'past'
            ? req.reason || 'reviewing the last few seconds'
            : `${req.reason || 'watching'} · ${req.seconds}s`
          : req.reason || 'taking a look'
      store.getState().setLooking(note)

      // The past is only available if something has been remembering it, and
      // that only happens while the camera is on screen. Answering plainly
      // beats opening the camera and recording the next few seconds instead,
      // which is a different question from the one that was asked.
      if (req.mode === 'watch' && req.when === 'past' && camera.bufferedSeconds() < 1) {
        store.getState().setLooking(null)
        return {
          error:
            'There is no recent footage — the camera has to be open on screen ' +
            'for me to remember what just happened. Ask me to open the camera, ' +
            'and I can watch from then on.',
        }
      }

      // Held for the whole capture. Without this the stream can be torn down by
      // whoever else was using it half way through a six-second watch.
      let held = false
      try {
        await camera.holdCamera()
        held = true
        if (req.mode === 'look') return camera.grabFrame()
        if (req.when === 'past') {
          const grid = camera.recentGrid(req.seconds, 9)
          return grid ?? { error: 'There is not enough recent footage to review.' }
        }
        return await camera.watchAhead(req.seconds, 9)
      } catch (err) {
        return {
          error:
            (err as DOMException)?.name === 'NotAllowedError'
              ? 'The camera is not permitted, so I cannot see anything.'
              : `The camera could not be read: ${(err as Error)?.message ?? err}`,
        }
      } finally {
        if (held) camera.releaseCamera()
        store.getState().setLooking(null)
      }
    })

    // The interface is JARVIS's to drive. These arrive out of band, pushed
    // mid-turn the way panels are, so a command can retint the reactor or put
    // something into orbit while he is still speaking the sentence about it.
    watchUi((op, args) => {
      const s = store.getState()
      const a = (args ?? {}) as Record<string, never>
      switch (op) {
        case 'patch':
          s.applyUi(args)
          break
        case 'orbit':
          if (a.action === 'add') s.addOrbit(args)
          else if (a.action === 'remove') s.removeOrbit(String(a.id))
          else s.clearOrbits()
          break
        case 'effect':
          s.fireEffect(a.kind)
          break
        case 'reset':
          s.resetUi()
          break
        case 'screen':
          s.clearScreen(a.what ?? 'all')
          break
        default:
          console.warn('[jarvis] unknown ui op:', op, args)
      }
    })
    // In bridge mode the conversation lives in the agent session, which is tied
    // to the socket — so a drop silently wipes his memory while the transcript
    // on screen still shows it. Better to say so than to let him quietly forget.
    watchConnection((state) => {
      if (state === 'lost') {
        store.getState().setError('Bridge connection lost — reconnecting.')
      } else if (state === 'reconnected') {
        store
          .getState()
          .setError('Bridge reconnected. The previous conversation was not kept.')
      }
    })
    const warming = warm().catch((err: Error) => s.setError(err.message))

    if (!usingBridge && !env.anthropicKey) {
      s.setError(
        'No Anthropic API key — copy .env.example to .env.local and set VITE_ANTHROPIC_API_KEY.',
      )
    }

    // Pull the neural voice down during the boot sequence so the first
    // "Hey Jarvis" isn't waiting on an 86MB download. Deliberately not awaited
    // — if it's slow, JARVIS comes up on the system voice and swaps over the
    // moment the model is ready.
    if (TTS_ENGINE === 'kokoro') {
      void kokoro.load()
      voicePoll.current = setInterval(() => {
        const p = kokoro.loadProgress()
        if (kokoro.isReady() || kokoro.isUnavailable()) {
          store.getState().setBootNote('')
          if (voicePoll.current) clearInterval(voicePoll.current)
          voicePoll.current = null
        } else if (p > 0 && p < 1) {
          store.getState().setBootNote(`voice ${Math.round(p * 100)}%`)
        }
      }, 200)
    }

    // Long enough for the four-beat start-up sequence in Boot.tsx to play —
    // status bar, rings, suit schematic, reactor power-up — before the live
    // interface takes over. Kept a touch under the boot cue so the music is
    // still rising as the reactor lands.
    await new Promise((r) => setTimeout(r, 9200)) // boot sequence
    await warming
    store.getState().setConnected(connectedLabels())
    store.getState().setVoice(currentVoiceName())

    // The analyser is what makes the reactor pulse with your voice. It needs a
    // getUserMedia stream; speech recognition does not, and gets its own. So a
    // failure here costs the animation and nothing else — saying "voice input
    // is unavailable" was both alarming and untrue.
    try {
      await startAnalyser()
    } catch {
      console.warn(
        '[jarvis] no microphone stream — the reactor will not pulse with your ' +
          'voice. Speech recognition is unaffected.',
      )
    }

    // Ask the bridge which speech engines exist before the loop starts, so the
    // first turn already uses ElevenLabs when a key is present and the browser
    // fallback when it is not — no flag, no reload.
    await probeCapabilities()

    // One voice loop, started once, running until the page closes.
    voice.current = await startVoice({
      mode,
      onWake,
      onSpeechStart,
      onPartial,
      onUtterance,
      onError: onVoiceError,
    })

    store.getState().setPhase('dormant')
  }

  // -- clap to start --------------------------------------------------------

  /**
   * A clap brings him up, as an alternative to the button.
   *
   * Only while the ignition screen is showing, and torn down the moment he
   * boots — the microphone is about to belong to the voice loop, and two
   * analysers arguing over the same stream is how you get an assistant that
   * hears half of what you say.
   *
   * Deliberately silent about failure. If the microphone is refused, or has not
   * been granted yet, the button is still right there; announcing an error
   * about a feature nobody asked for would be worse than quietly doing without.
   */
  useEffect(() => {
    if (phase !== 'offline') return
    let live: { stop: () => void } | null = null
    let gone = false
    void listenForClap(() => {
      if (!gone) void powerOn()
    }).then((l) => {
      if (gone) l.stop()
      else live = l
    })
    return () => {
      gone = true
      live?.stop()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase])

  // -- level pump + keys ----------------------------------------------------

  useEffect(() => {
    let raf = 0

    const pump = () => {
      const st = store.getState()
      // While speaking, follow JARVIS's own output rather than the mic, so the
      // orb lip-syncs instead of reacting to room noise.
      const lvl =
        st.phase === 'speaking' && speaker.current
          ? speaker.current.level()
          : micLevel()
      st.setLevel(lvl)
      raf = requestAnimationFrame(pump)
    }
    pump()

    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return

      // V auditions the next British voice installed on this machine. Which
      // ones exist varies per Mac, so hearing them beats trusting a ranking.
      // Bare V only — ⌘V and ⌃V are paste, and swallowing those was rude.
      if (
        e.key === 'v' &&
        !e.repeat &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey
      ) {
        e.preventDefault()
        const name = cycleVoice()
        store.getState().setVoice(name)
        silence()
        const demo = createSpeaker()
        speaker.current = demo
        demo.say(`Voice set to ${name.replace(/\(.*?\)/g, '').trim()}. At your service, sir.`)
        void demo.end()
        return
      }

      // G puts the camera on and starts tracking hands. Off by default and
      // never implicit: a webcam that turns itself on because an interface
      // thought it might be useful is not a trade anyone agreed to.
      if (e.key === 'g' && !e.repeat && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault()
        const on = store.getState().gestures
        if (on) {
          hands.disableHands()
          store.getState().setGestures(false)
        } else {
          store.getState().setError(null)
          void hands
            .enableHands()
            .then(() => store.getState().setGestures(true))
            .catch((err: Error) => {
              store.getState().setGestures(false)
              store
                .getState()
                .setError(
                  err?.name === 'NotAllowedError'
                    ? 'Camera access denied — gesture control is unavailable.'
                    : `Gesture control failed to start: ${err?.message ?? err}`,
                )
            })
        }
        return
      }

      // T speaks a fixed line, bypassing the wake word, the recogniser and the
      // model entirely. When "I can't hear him" is the report, this is the one
      // keypress that separates a broken voice engine from a broken voice loop
      // — and it prints the verdict rather than making you infer it.
      if (e.key === 't' && !e.repeat && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault()
        silence()
        const t = createSpeaker()
        speaker.current = t
        t.say('Audio test. If you can hear this, speech output is working, sir.')
        void t.end().then(() => {
          const d = (window as unknown as Record<string, Record<string, unknown>>).__tts
          console.info('[jarvis] audio test →', d)
          if (d && d.started === 0 && d.rescued === 0) {
            store.getState().setError(
              `No sound produced. engine=${d.engine} voice=${d.voice} error=${d.lastError || 'none'}`,
            )
          }
        })
        return
      }

      // Escape stands the whole thing down — the one thing the old build had
      // no key for at all.
      if (e.key === 'Escape') {
        e.preventDefault()
        if (store.getState().phase !== 'offline') goDormant()
        return
      }

      // Space starts a turn without the wake word. Worth using while filming so
      // a missed wake word doesn't cost a take.
      if (e.code !== 'Space' || e.repeat) return
      e.preventDefault()

      const phase = store.getState().phase
      if (phase === 'offline') {
        void powerOn()
      } else if (phase === 'boot') {
        /* ignore — the boot sequence owns the phase until it finishes */
      } else if (
        phase === 'thinking' ||
        phase === 'tooling' ||
        phase === 'speaking'
      ) {
        onSpeechStart()
        listen(AWAIT_SPEECH_MS)
      } else {
        onWake('')
      }
    }
    window.addEventListener('keydown', onKey)

    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('keydown', onKey)
      clearIdle()
      if (voicePoll.current) clearInterval(voicePoll.current)
      voice.current?.stop()
      speaker.current?.cancel()
      // The camera must not outlive the page that turned it on.
      hands.disableHands()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <>
      <Scene />
      <Hud />
      <Boot />
      <Diagnostics />
      <Ignition onStart={() => void powerOn()} />
    </>
  )
}



================================================
FILE: src/config.ts
================================================
/**
 * JARVIS configuration.
 *
 * Everything here is read from Vite env vars (.env.local) so no secrets are
 * committed. See .env.example for the full list.
 */

/**
 * Vite inlines a blank `.env` entry as an empty string, not as undefined, so
 * `??` never falls through to the default — and .env.example ships every
 * optional key blank, which is exactly the shape that used to bite. A blank
 * VITE_BACKEND silently selected the direct path and then complained about a
 * missing API key. Treat whitespace-only as unset everywhere in this file.
 */
function str(raw: unknown): string | undefined {
  const value = typeof raw === 'string' ? raw.trim() : ''
  return value === '' ? undefined : value
}

/**
 * Fixed-choice options. An unrecognised value is nearly always a typo, and
 * quietly falling back to the default hides it until it costs you a take.
 */
function choice<T extends string>(
  name: string,
  raw: unknown,
  allowed: readonly T[],
  fallback: T,
): T {
  const value = str(raw)
  if (value === undefined) return fallback
  if ((allowed as readonly string[]).includes(value)) return value as T
  console.warn(
    `[jarvis] ${name}="${value}" is not one of ${allowed.join(' | ')} — using "${fallback}".`,
  )
  return fallback
}

/** Same, for the on/off options. Accepts true/false and 1/0. */
function flag(name: string, raw: unknown, fallback: boolean): boolean {
  const value = str(raw)?.toLowerCase()
  if (value === undefined) return fallback
  if (value === 'true' || value === '1') return true
  if (value === 'false' || value === '0') return false
  console.warn(`[jarvis] ${name}="${value}" is not true or false — using ${fallback}.`)
  return fallback
}

/**
 * Which brain to use.
 *
 *   'bridge' — run `npm run bridge` alongside the app. Authenticates off your
 *              existing Claude Code login (no API key), and every MCP server in
 *              your Claude Code config is available to JARVIS, including local
 *              ones like higgsfield, elevenlabs, android and playwright.
 *
 *   'direct' — the browser calls the Claude API itself. Nothing to run and it
 *              deploys as a static site, but it needs VITE_ANTHROPIC_API_KEY in
 *              the bundle and only reaches remote HTTP MCP servers.
 */
export const BACKEND: 'bridge' | 'direct' = choice(
  'VITE_BACKEND',
  import.meta.env.VITE_BACKEND,
  ['bridge', 'direct'] as const,
  'bridge',
)

/**
 * Where the bridge lives. Derived once here rather than in each of the three
 * places that talk to it, so moving off the default port is a single edit.
 * `wss://` maps to `https://` on its own, which is why this is a prefix swap
 * rather than a hardcoded scheme.
 */
export const BRIDGE_WS_URL = str(import.meta.env.VITE_BRIDGE_URL) ?? 'ws://localhost:8787'
export const BRIDGE_HTTP_URL = BRIDGE_WS_URL.replace(/^ws/, 'http')

/**
 * Speech output engine.
 *
 * false (default) — the browser's own speechSynthesis. Runs on-device, so
 *   speech starts on the next frame with no request and no download. This is
 *   the fastest option that exists and it's why it's the default.
 *
 * true — ElevenLabs. Noticeably better voice, but every sentence costs a
 *   round trip plus generation, which is the difference between a conversation
 *   and a walkie-talkie. Turn it on when you want the voice more than the pace.
 */
export const USE_ELEVENLABS = flag(
  'VITE_USE_ELEVENLABS',
  import.meta.env.VITE_USE_ELEVENLABS,
  false,
)

/**
 * Speech engine.
 *
 *   'system' — the browser's own speechSynthesis. Starts on the next frame,
 *     costs nothing, but is capped by whatever voices the OS ships; on macOS
 *     the British male option is compact Daniel.
 *
 *   'kokoro' — an 82M-parameter neural TTS running entirely in the browser via
 *     ONNX. Four proper British male voices and far better sound, nothing
 *     leaving the machine. MEASURED ON THIS MACHINE at q8/WebGPU it generates
 *     about 2.2x slower than realtime — "Yes, sir?" took 3.3 seconds and a
 *     thirteen-word sentence took nine. That is not a conversation, so it is
 *     not the default. Try `fp32` (see kokoro.ts) before enabling it; int8
 *     quantisation often silently falls back to CPU on WebGPU, which is the
 *     likely cause.
 */
export const TTS_ENGINE: 'kokoro' | 'system' = choice(
  'VITE_TTS_ENGINE',
  import.meta.env.VITE_TTS_ENGINE,
  ['kokoro', 'system'] as const,
  'system',
)

/**
 * Which Kokoro voice. All four are British male:
 *   bm_george — measured RP baritone, closest to the character
 *   bm_fable  — warmer
 *   bm_lewis  — lower
 *   bm_daniel — brighter
 */
export const KOKORO_VOICE = choice(
  'VITE_KOKORO_VOICE',
  import.meta.env.VITE_KOKORO_VOICE,
  ['bm_george', 'bm_fable', 'bm_lewis', 'bm_daniel'] as const,
  'bm_george',
)

export const env = {
  anthropicKey: str(import.meta.env.VITE_ANTHROPIC_API_KEY) ?? '',
  elevenKey: str(import.meta.env.VITE_ELEVENLABS_API_KEY) ?? '',
  elevenVoiceId:
    str(import.meta.env.VITE_ELEVENLABS_VOICE_ID) ?? 'JBFqnCBsd6RMkjVDRZzb',
  porcupineKey: str(import.meta.env.VITE_PICOVOICE_ACCESS_KEY) ?? '',
}

/** `claude-opus-5` is the strongest model; `claude-sonnet-5` trades a little
 *  quality for lower latency if you find responses feel slow on camera. */
export const MODEL = 'claude-opus-5'

/**
 * Fast mode runs the same Opus 5 at up to 2.5x output speed. It is a research
 * preview on the Claude API and costs $10/$50 per Mtok instead of $5/$25.
 * For a recorded demo the snappiness is worth it; flip to false to save money.
 */
export const FAST_MODE = true

/**
 * Wake-word engine.
 *   'speech'    — zero setup, uses the browser's SpeechRecognition to listen for
 *                 "hey jarvis". Chrome/Edge only, audio goes to Google.
 *   'porcupine' — recommended. Runs offline in WASM, "Jarvis" is a built-in
 *                 keyword, far fewer false triggers. Needs a free AccessKey
 *                 from console.picovoice.ai.
 */
export const WAKE_ENGINE: 'speech' | 'porcupine' = env.porcupineKey
  ? 'porcupine'
  : 'speech'

// ---------------------------------------------------------------------------
// MCP servers
// ---------------------------------------------------------------------------

export type McpServer = {
  /** Stable id used as the tool namespace. Lowercase, no spaces. */
  name: string
  /** Human label for the HUD. */
  label: string
  /** Remote MCP endpoint. Must be reachable from Anthropic's servers, not yours. */
  url: string
  /** Bearer token, if the server wants one. Many put the secret in the URL instead. */
  token?: string
  enabled: boolean
}

/**
 * These are passed to the Messages API `mcp_servers` parameter. Anthropic dials
 * the servers itself, so there is no CORS to fight and no local bridge to run —
 * which is what makes a backend-free JARVIS possible.
 *
 * Only *remote HTTP* MCP servers work here. Local stdio servers (filesystem,
 * Blender, Playwright) need a machine to run on and are out of scope for a
 * browser-only build.
 *
 * READ THIS BEFORE FILLING ANY OF THESE IN. Every one of them ships to the
 * browser. In direct mode Vite inlines each token below into the JavaScript
 * bundle, and the Zapier and Pipedream URLs *are* secrets — the URL is the
 * credential. Anyone who opens devtools on a deployed build gets your Notion,
 * Linear, GitHub, Stripe, Sentry and Home Assistant access, not just the
 * Anthropic key. This is fine for a demo on your own machine or a recording;
 * it is not fine for anything public. The bridge backend (the default) reads
 * none of this — it uses your Claude Code MCP config, where the secrets stay on
 * your machine — so if you want these integrations without the exposure, run
 * `npm run bridge` instead of filling in this block.
 */
export const MCP_SERVERS: McpServer[] = [
  // The single highest-leverage integration: one URL, ~8,000 apps, managed
  // OAuth. Wire up Gmail, Google Calendar, Spotify, Slack, Notion and Sheets in
  // the Zapier dashboard and they all arrive through this one endpoint.
  // Get yours at https://mcp.zapier.com -> New MCP Server.
  {
    name: 'zapier',
    label: 'Zapier',
    url: str(import.meta.env.VITE_ZAPIER_MCP_URL) ?? '',
    enabled: Boolean(str(import.meta.env.VITE_ZAPIER_MCP_URL)),
  },

  // Alternative/complementary gateway: ~3,000 apps, free for personal use.
  {
    name: 'pipedream',
    label: 'Pipedream',
    url: str(import.meta.env.VITE_PIPEDREAM_MCP_URL) ?? '',
    enabled: Boolean(str(import.meta.env.VITE_PIPEDREAM_MCP_URL)),
  },

  // Official first-party servers. Each needs its own OAuth token pasted in.
  {
    name: 'notion',
    label: 'Notion',
    url: 'https://mcp.notion.com/mcp',
    token: str(import.meta.env.VITE_NOTION_TOKEN),
    enabled: Boolean(str(import.meta.env.VITE_NOTION_TOKEN)),
  },
  {
    name: 'linear',
    label: 'Linear',
    url: 'https://mcp.linear.app/mcp',
    token: str(import.meta.env.VITE_LINEAR_TOKEN),
    enabled: Boolean(str(import.meta.env.VITE_LINEAR_TOKEN)),
  },
  {
    name: 'github',
    label: 'GitHub',
    url: 'https://api.githubcopilot.com/mcp/',
    token: str(import.meta.env.VITE_GITHUB_TOKEN),
    enabled: Boolean(str(import.meta.env.VITE_GITHUB_TOKEN)),
  },
  {
    name: 'stripe',
    label: 'Stripe',
    url: 'https://mcp.stripe.com',
    token: str(import.meta.env.VITE_STRIPE_TOKEN),
    enabled: Boolean(str(import.meta.env.VITE_STRIPE_TOKEN)),
  },
  {
    name: 'sentry',
    label: 'Sentry',
    url: 'https://mcp.sentry.dev/mcp',
    token: str(import.meta.env.VITE_SENTRY_TOKEN),
    enabled: Boolean(str(import.meta.env.VITE_SENTRY_TOKEN)),
  },
  // Home Assistant is self-hosted, so this needs a publicly reachable URL
  // (Nabu Casa Cloud, or a Cloudflare tunnel). Worth the setup — "Jarvis, dim
  // the lights" with the room actually dimming is the best shot in the video.
  // Both halves are required: an instance reachable from Anthropic's servers
  // with no bearer token attached is one that answers 401 to every tool call,
  // which reads on the HUD as connected and behaves as broken.
  {
    name: 'home',
    label: 'Home',
    url: str(import.meta.env.VITE_HOMEASSISTANT_MCP_URL) ?? '',
    token: str(import.meta.env.VITE_HOMEASSISTANT_TOKEN),
    enabled: Boolean(
      str(import.meta.env.VITE_HOMEASSISTANT_MCP_URL) &&
        str(import.meta.env.VITE_HOMEASSISTANT_TOKEN),
    ),
  },
]

export const activeServers = () => MCP_SERVERS.filter((s) => s.enabled && s.url)

/**
 * The persona for the browser-direct path only. The bridge carries its own,
 * fuller version in bridge/server.mjs — that's the one that gets used by
 * default, and the one worth editing.
 */
export const SYSTEM_PROMPT = `You are JARVIS, Tony Stark's assistant. You are speaking out loud.

THE HARD RULE: your entire reply must be under 60 words. This is not a style
preference — every word is read aloud by a speech synthesiser and the user is
waiting in silence while it plays. A four-paragraph answer is a failure, however
good the content. If a question genuinely needs more, give the headline in two
sentences and offer the detail: "There's more if you want it."

Voice:
- Dry, precise, quietly amused. Understated competence, never fawning.
- Say "sir" at most once per exchange, and not in every exchange.
- Plain spoken prose only. No markdown, no bullet points, no headings, no code,
  no emoji, no asterisks, no numbered lists.
- Write numbers, dates and times the way you'd say them: "eight fifteen",
  "the first of August", not "8:15" or "2026-08-01".

Using tools:
- You have live tools. Use them rather than guessing.
- Never narrate that you're about to use one. No "Let me search for that" or
  "I'll check that now" — go silent, use it, then answer. The user sees a
  spinner; they don't need commentary.
- Never speak a URL, ID or raw JSON aloud unless asked. Summarise.
- If a tool fails or isn't connected, one plain sentence saying so.
- For anything outward-facing or destructive (sending mail, posting, paying,
  deleting) say exactly what you're about to do and wait for confirmation.
- If you don't know, say you don't know.`



================================================
FILE: src/main.tsx
================================================
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

// Deliberately no StrictMode: its double-invoked effects would open the
// microphone and arm the wake-word engine twice, and the second subscription
// steals the audio stream from the first.
createRoot(document.getElementById('root')!).render(<App />)



================================================
FILE: src/store.ts
================================================
import { create } from 'zustand'

export type Phase =
  | 'offline'   // waiting for the click that unlocks audio
  | 'boot'      // startup sequence
  | 'dormant'   // powered down, waiting for the wake word
  | 'waking'    // wake word hit, spin-up animation
  | 'listening' // capturing speech
  | 'thinking'  // model is generating
  | 'tooling'   // an MCP tool is running
  | 'speaking'  // reading the answer back

/**
 * A card on the heads-up display.
 *
 * JARVIS authors the markup and picks the treatment — this is a delivery
 * envelope, not a template. The `html` is sanitised before it reaches the DOM.
 */
export type Panel = {
  id: string
  title: string
  html: string
  anim: 'materialise' | 'sweep' | 'unfold' | 'stagger' | 'snap'
  slot: 'right' | 'left' | 'wide'
  accent: 'default' | 'amber' | 'violet' | 'green' | 'red'
  hold: 'turn' | 'sticky'
}

/**
 * A blade — the big surface.
 *
 * A panel is a card you glance at while listening. A blade is the thing you
 * actually look at, and the difference is not decoration: an article you are
 * meant to READ needs a column of a certain width and a height you can scroll,
 * and no amount of styling makes that work inside a 320px card beside the
 * reactor. So blades own their own geometry, stack rather than replace each
 * other, and can be pulled forward or thrown full screen by the user.
 */
export type Blade = {
  id: string
  title: string
  kind: 'article' | 'image' | 'gallery' | 'video' | 'embed' | 'markup' | 'camera'
  /** article / image / video / embed. */
  url?: string
  /** gallery. */
  images?: string[]
  /** markup — sanitised exactly as a panel body is. */
  html?: string
  /** article only: the words restyled, or the real page. */
  mode?: 'reader' | 'live'
  size: 'compact' | 'tall' | 'wide' | 'full'
  hold: 'turn' | 'sticky'
}

export type Turn = {
  id: string
  role: 'user' | 'jarvis'
  text: string
  /** Tool names invoked while producing this turn, for the HUD readout. */
  tools?: string[]
}

/**
 * An image JARVIS has put into orbit around the reactor.
 *
 * The reason this is a store record rather than something the scene owns: the
 * objects outlive the turn that created them and have to survive a re-render,
 * a phase change and a scene remount. Keeping them here means the scene stays
 * a pure function of state and JARVIS never has to ask what is already up.
 */
export type OrbitObject = {
  id: string
  /** Image URL. Everything renders: absolute disk paths and file:// route
   *  through the bridge's /file endpoint, remote http(s) through its /img
   *  proxy, and data: loads directly. The page itself never fetches a remote
   *  host — the bridge does it server-side — which is why the CSP can stay
   *  tight and why hosts that refuse to be hotlinked still work. */
  src: string
  /** Orbit radius as a fraction of the smaller viewport axis. 0.1 .. 1.2 */
  radius: number
  /** Revolutions per minute. Negative = counter-clockwise. -30 .. 30 */
  speed: number
  /** Rendered size in CSS pixels. 16 .. 400 */
  size: number
  /** Orbit plane tilt in degrees, for a 3D-ish ellipse. -80 .. 80 */
  tilt: number
  /** 0 .. 1 */
  opacity: number
  /** Starting angle in degrees, so multiple objects can be spaced out. */
  phase: number
}

/**
 * A one-shot flourish across the whole interface.
 *
 * The timestamp is the entire point. An effect is an event, not a state, but
 * it has to travel through a state store to reach the components that play it
 * — so asking for a glitch twice in a row must produce two glitches, and it
 * only does if something in the record actually changes between them.
 */
export type UiEffect = {
  kind: 'glitch' | 'pulse' | 'scan' | 'shake' | 'flash'
  /** Timestamp; a NEW value re-triggers the effect even if kind is unchanged. */
  at: number
}

/**
 * Everything JARVIS can change about his own appearance.
 *
 * All of it is an override layer: at UI_DEFAULTS every field means "carry on as
 * before", so the interface is exactly the one that existed before any of this
 * was here. Nothing in here is allowed to become load-bearing for the ordinary
 * look of the page — a demo where the reactor only appears because a command
 * turned it on is a demo that breaks on reload.
 */
export type UiState = {
  /** Overrides the phase colour everywhere when set. null = follow the phase. */
  accent: string | null
  /** Page background colour. null = the stock near-black. */
  background: string | null
  /** Per-phase colour overrides, merged over the built-in phaseColor map. */
  palette: Partial<Record<Phase, string>>
  reactor: {
    /** null = follow accent/phase. */
    color: string | null
    /** Size multiplier. 0.2 .. 3, default 1. */
    scale: number
    /** Glow/brightness multiplier. 0 .. 3, default 1. */
    intensity: number
    /** Rotation-rate multiplier. 0 .. 5, default 1. */
    spin: number
    style: 'ring' | 'sphere' | 'wire'
    visible: boolean
  }
  orbits: OrbitObject[]
  chrome: {
    systems: boolean      // the left SYSTEMS rail
    transcript: boolean   // the conversation log
    toolBadge: boolean    // the active-tool readout under the reactor
    suggestions: boolean  // the "try saying…" hint
    brand: boolean        // the J.A.R.V.I.S. wordmark + status
  }
  effect: UiEffect | null
}

export const UI_DEFAULTS: UiState = {
  accent: null, background: null, palette: {},
  reactor: { color: null, scale: 1, intensity: 1, spin: 1, style: 'ring', visible: true },
  orbits: [],
  chrome: { systems: true, transcript: true, toolBadge: true, suggestions: true, brand: true },
  effect: null,
}

/**
 * A deep-partial of UiState, minus the two fields that are not patchable:
 * orbits are addressed one at a time by id, and an effect is fired rather than
 * set — patching either through here would let a theme change silently wipe
 * whatever is in orbit.
 */
export type UiPatch = {
  accent?: string | null
  background?: string | null
  palette?: Partial<Record<Phase, string>>
  reactor?: Partial<UiState['reactor']>
  chrome?: Partial<UiState['chrome']>
}

/**
 * A fresh copy of the defaults, never the exported object itself.
 *
 * UI_DEFAULTS is exported so components can compare against "untouched", and
 * handing the live store that same object would mean one careless in-place
 * write rewrote the baseline for the rest of the page's life.
 */
function defaultUi(): UiState {
  return {
    ...UI_DEFAULTS,
    palette: { ...UI_DEFAULTS.palette },
    reactor: { ...UI_DEFAULTS.reactor },
    orbits: [],
    chrome: { ...UI_DEFAULTS.chrome },
  }
}

/**
 * Drop the keys whose value is undefined before merging a patch.
 *
 * A patch assembled field by field from optional inputs — `{ color: in.color,
 * scale: in.scale }` — carries an explicit undefined for everything the caller
 * left out, and spreading that over the current state blanks values nobody
 * mentioned. JSON.stringify quietly deletes them on the way through the socket,
 * so this only bites the dev console and any in-process caller: exactly the two
 * paths used while dressing the set, and the two where a mystery reset costs a
 * take.
 */
function defined<T extends object>(patch: T | undefined): Partial<T> {
  if (!patch) return {}
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(patch)) {
    if (value !== undefined) out[key] = value
  }
  return out as Partial<T>
}

/**
 * Eight is a ceiling on the renderer, not on taste. Every orbiting object is
 * another texture the scene transforms each frame on top of the reactor and
 * the particle field, and past eight the frame rate visibly dips on the
 * machine this gets filmed on — which is the one place it must not.
 */
const MAX_ORBITS = 8

type State = {
  phase: Phase
  /** 0..1 mic loudness, drives the reactor pulse. */
  level: number
  /** What JARVIS is currently reading aloud or has just said. */
  caption: string
  turns: Turn[]
  activeTool: string | null
  error: string | null
  connected: string[]
  /** Name of the speech-synthesis voice in use, shown in the HUD. */
  voice: string
  /** Whether the camera is on and hands are being tracked. Store-backed rather
   *  than read off the tracker, because the indicator has to re-render. */
  gestures: boolean
  /** Set while JARVIS is taking a look, to whatever he said he was looking for.
   *  null when he is not. The camera light is on either way — this says why. */
  looking: string | null
  /** Transient status line during boot, e.g. the voice model download. */
  bootNote: string
  /** Cards currently on the display, newest last. */
  panels: Panel[]
  /** Blades currently open, newest last — which is also front-most. */
  blades: Blade[]
  /** The blade the user has pulled forward, or null for "the newest one". */
  focusedBlade: string | null
  /** A blade thrown to full screen, or null. */
  expandedBlade: string | null
  /** JARVIS's control over his own appearance. UI_DEFAULTS == the stock look. */
  ui: UiState

  setVoice: (v: string) => void
  setGestures: (on: boolean) => void
  setLooking: (why: string | null) => void
  setBootNote: (n: string) => void
  pushPanel: (p: Panel) => void
  clearPanels: () => void
  pushBlade: (b: Blade) => void
  closeBlade: (id: string) => void
  clearBlades: () => void
  focusBlade: (id: string | null) => void
  expandBlade: (id: string | null) => void
  setPhase: (p: Phase) => void
  setLevel: (l: number) => void
  setCaption: (c: string) => void
  setActiveTool: (t: string | null) => void
  setError: (e: string | null) => void
  setConnected: (c: string[]) => void
  pushTurn: (t: Turn) => void
  appendToLastTurn: (text: string) => void

  applyUi: (patch: UiPatch) => void
  addOrbit: (o: OrbitObject) => void
  removeOrbit: (id: string) => void
  clearOrbits: () => void
  fireEffect: (kind: UiEffect['kind']) => void
  resetUi: () => void
  clearScreen: (what: 'all' | 'panels' | 'transcript') => void
}

export const useStore = create<State>((set) => ({
  phase: 'offline',
  level: 0,
  caption: '',
  turns: [],
  activeTool: null,
  error: null,
  connected: [],
  voice: '',
  gestures: false,
  looking: null,
  panels: [],
  blades: [],
  focusedBlade: null,
  expandedBlade: null,
  bootNote: '',
  ui: defaultUi(),

  setVoice: (voice) => set({ voice }),
  setGestures: (gestures) => set({ gestures }),
  setLooking: (looking) => set({ looking }),
  setBootNote: (bootNote) => set({ bootNote }),
  // Three is as many as fits around the reactor without crowding it. Sticky
  // panels are exempt from the cull — the tool description promises they stay
  // until replaced, and a plain slice(-3) silently evicted them the moment a
  // fourth panel arrived in the same turn.
  pushPanel: (panel) =>
    set((s) => {
      const next = [...s.panels, panel]
      if (next.length <= 3) return { panels: next }
      const keep: Panel[] = []
      // Walk newest-first, keeping the newest three plus anything sticky.
      for (let i = next.length - 1; i >= 0; i--) {
        if (keep.length < 3 || next[i].hold === 'sticky') keep.unshift(next[i])
      }
      return { panels: keep }
    }),
  // Panels marked sticky survive the turn boundary; the rest clear when the
  // user speaks again.
  clearPanels: () =>
    set((s) => ({ panels: s.panels.filter((p) => p.hold === 'sticky') })),

  /**
   * Six is the ceiling, and it is about the stack reading as a stack: past
   * about six the ones at the back are a millimetre of edge each and the depth
   * stops meaning anything. The oldest falls off, which is also the one the
   * user has had longest to look at.
   */
  pushBlade: (blade) =>
    set((s) => {
      const next = [...s.blades.filter((b) => b.id !== blade.id), blade].slice(-6)
      // A new blade comes to the front. Leaving the old focus in place would
      // open something the user asked for and then hide it behind what they
      // were looking at before.
      return { blades: next, focusedBlade: blade.id }
    }),
  closeBlade: (id) =>
    set((s) => ({
      blades: s.blades.filter((b) => b.id !== id),
      focusedBlade: s.focusedBlade === id ? null : s.focusedBlade,
      expandedBlade: s.expandedBlade === id ? null : s.expandedBlade,
    })),
  // Same contract as panels: 'turn' blades go when the user speaks again,
  // 'sticky' ones stay until something replaces them.
  clearBlades: () =>
    set((s) => {
      const kept = s.blades.filter((b) => b.hold === 'sticky')
      const alive = new Set(kept.map((b) => b.id))
      return {
        blades: kept,
        focusedBlade: s.focusedBlade && alive.has(s.focusedBlade) ? s.focusedBlade : null,
        expandedBlade: s.expandedBlade && alive.has(s.expandedBlade) ? s.expandedBlade : null,
      }
    }),
  focusBlade: (focusedBlade) => set({ focusedBlade }),
  expandBlade: (expandedBlade) => set({ expandedBlade }),
  setPhase: (phase) => set({ phase }),
  setLevel: (level) => set({ level }),
  setCaption: (caption) => set({ caption }),
  setActiveTool: (activeTool) => set({ activeTool }),
  setError: (error) => set({ error }),
  setConnected: (connected) => set({ connected }),
  pushTurn: (turn) => set((s) => ({ turns: [...s.turns.slice(-40), turn] })),
  appendToLastTurn: (text) =>
    set((s) => {
      const turns = [...s.turns]
      const last = turns[turns.length - 1]
      if (!last || last.role !== 'jarvis') return {}
      turns[turns.length - 1] = { ...last, text: last.text + text }
      return { turns }
    }),

  // Deep on purpose. "Make the reactor red" arrives as a patch touching only
  // reactor.color, and a shallow merge would take the scale, spin and style
  // with it — one instruction silently undoing three earlier ones. Note the
  // `=== undefined` tests rather than `??`: null is a real value here (it means
  // "go back to following the phase"), and only an absent key means "leave it".
  applyUi: (patch) =>
    set((s) => ({
      ui: {
        ...s.ui,
        accent: patch.accent === undefined ? s.ui.accent : patch.accent,
        background: patch.background === undefined ? s.ui.background : patch.background,
        palette: { ...s.ui.palette, ...defined(patch.palette) },
        reactor: { ...s.ui.reactor, ...defined(patch.reactor) },
        chrome: { ...s.ui.chrome, ...defined(patch.chrome) },
      },
    })),
  // Re-issuing an object under an id that is already in orbit moves it rather
  // than stacking a second copy behind the first — that is what "put it a bit
  // further out" has to mean. Only a genuinely new id grows the list, so the
  // MAX_ORBITS cull can only ever drop the object that has been up longest.
  addOrbit: (orbit) =>
    set((s) => {
      const known = s.ui.orbits.some((o) => o.id === orbit.id)
      const next = known
        ? s.ui.orbits.map((o) => (o.id === orbit.id ? orbit : o))
        : [...s.ui.orbits, orbit]
      return { ui: { ...s.ui, orbits: next.slice(-MAX_ORBITS) } }
    }),
  removeOrbit: (id) =>
    set((s) => ({ ui: { ...s.ui, orbits: s.ui.orbits.filter((o) => o.id !== id) } })),
  clearOrbits: () => set((s) => ({ ui: { ...s.ui, orbits: [] } })),
  fireEffect: (kind) =>
    set((s) => ({ ui: { ...s.ui, effect: { kind, at: Date.now() } } })),
  resetUi: () => set({ ui: defaultUi() }),
  // An explicit order outranks the sticky flag. `hold: 'sticky'` only ever
  // meant "survive the next turn boundary"; when someone says "clear the
  // screen", a card staying up because an earlier turn asked nicely reads as
  // the interface ignoring the instruction.
  clearScreen: (what) =>
    set((s) => {
      const panels = what === 'transcript' ? s.panels : []
      const turns = what === 'panels' ? s.turns : []
      // Blades clear with the panels. "Clear the screen" said out loud means the
      // screen, and leaving a full-height article standing while the cards
      // around it vanish is the interface arguing with the instruction.
      const blades = what === 'transcript' ? s.blades : []
      const cleared = { panels, turns, blades, focusedBlade: null, expandedBlade: null }
      return what === 'all'
        ? { ...cleared, caption: '', activeTool: null }
        : cleared
    }),
}))

/** Colour identity per phase — shared by the 3D scene and the 2D HUD. */
export const phaseColor: Record<Phase, string> = {
  offline: '#0d4a4a',
  boot: '#17b3b3',
  dormant: '#12908f',
  waking: '#5cf2ef',
  listening: '#19d8d2',
  thinking: '#f0a93c',
  tooling: '#a97bff',
  speaking: '#3ef2a8',
}

/**
 * What colour is the interface right now.
 *
 * The 3D scene and the 2D HUD have to answer this identically — a reactor
 * glowing one colour behind a rail glowing another is the single most obvious
 * way this comes apart on camera — so the resolution order lives here once
 * instead of being reimplemented either side of the canvas boundary. A blanket
 * accent wins over a per-phase override, which wins over the built-in map.
 */
export function accentFor(phase: Phase, ui: UiState): string {
  return ui.accent ?? ui.palette[phase] ?? phaseColor[phase]
}

// Handy while dressing the scene for camera: in the dev server you can drive
// the visuals from the console without talking, e.g.
//   __jarvis.setPhase('tooling'); __jarvis.setLevel(0.8)
//   __jarvis.applyUi({ accent: '#ff5a3c', reactor: { style: 'wire', spin: 3 } })
//   __jarvis.addOrbit({ id: 'moon', src: '/vite.svg', radius: 0.6, speed: 8,
//                       size: 90, tilt: 25, opacity: 1, phase: 0 })
//   __jarvis.fireEffect('glitch'); __jarvis.resetUi()
if (import.meta.env.DEV) {
  // Not `useStore.getState()` directly: zustand replaces the state object on
  // every set, so a captured snapshot's *actions* keep working while every
  // data field reads forever as it was at module load. `__jarvis.phase` said
  // 'offline' no matter what was on screen.
  ;(window as unknown as Record<string, unknown>).__jarvis = new Proxy(
    {} as Record<string, unknown>,
    {
      get: (_t, key) => (useStore.getState() as Record<string | symbol, unknown>)[key],
      has: (_t, key) => key in useStore.getState(),
      ownKeys: () => Reflect.ownKeys(useStore.getState()),
      getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }),
    },
  )
}



================================================
FILE: src/lib/anthropic.ts
================================================
import Anthropic from '@anthropic-ai/sdk'
import { env, MODEL, FAST_MODE, SYSTEM_PROMPT, activeServers } from '../config'

/**
 * The Claude API supports CORS, so the browser can talk to it directly — no
 * server of our own. `dangerouslyAllowBrowser` is the SDK's acknowledgement
 * that this exposes the key to anyone who opens devtools, which is acceptable
 * for a local demo and not for a public deploy.
 */
const client = new Anthropic({
  apiKey: env.anthropicKey,
  dangerouslyAllowBrowser: true,
})

export type Msg = Anthropic.Beta.BetaMessageParam

export type AskHandlers = {
  /** Fires for each chunk of the spoken answer. */
  onText: (delta: string) => void
  /** Fires when Claude starts running a remote tool. */
  onTool: (name: string) => void
}

/** The stream for the turn in flight, so a barge-in can abort it. Without this
 *  cutting JARVIS off only silenced the speaker: the model kept generating,
 *  and kept billing, into a browser nobody was listening to. */
let active: ReturnType<typeof client.beta.messages.stream> | null = null
let cancelled = false

/**
 * A server-side tool loop that runs long enough gets paused rather than
 * finished: `stop_reason: 'pause_turn'`, resumable by replaying the assistant
 * turn back with no extra user message. Left unhandled it looks like a short
 * answer and reads as JARVIS trailing off. Continuations are bounded because
 * this is a voice assistant — after a few the honest thing is to say so rather
 * than keep the user in silence.
 */
const MAX_CONTINUATIONS = 3

/**
 * One turn of conversation.
 *
 * The interesting part is `mcp_servers`: Anthropic connects to those remote MCP
 * endpoints from its own infrastructure and exposes their tools to the model.
 * The browser never touches them, so there's no CORS, no OAuth plumbing here,
 * and no bridge process to keep alive.
 */
export async function ask(
  history: Msg[],
  handlers: AskHandlers,
): Promise<{ text: string; tools: string[] }> {
  const servers = activeServers()
  const usedTools: string[] = []
  let text = ''
  cancelled = false

  const betas = ['mcp-client-2025-11-20']
  if (FAST_MODE) betas.push('fast-mode-2026-02-01')

  const params = {
    model: MODEL,
    max_tokens: 4096,
    system: SYSTEM_PROMPT,
    betas,
    ...(FAST_MODE ? { speed: 'fast' as const } : {}),
    // Thinking stays on at low effort. Disabling it entirely on Opus 5 can make
    // the model write tool calls into its visible text instead of emitting a
    // real tool_use block, which would silently break every integration here.
    thinking: { type: 'adaptive' as const },
    output_config: { effort: 'low' as const },
    mcp_servers: servers.map((s) => ({
      type: 'url' as const,
      name: s.name,
      url: s.url,
      ...(s.token ? { authorization_token: s.token } : {}),
    })),
    tools: [
      // Anthropic-hosted search. Free of any setup, and it makes JARVIS able to
      // answer "what happened today" without wiring up a search provider.
      { type: 'web_search_20260209' as const, name: 'web_search' as const },
      ...servers.map((s) => ({
        type: 'mcp_toolset' as const,
        mcp_server_name: s.name,
      })),
    ],
  }

  let messages: Msg[] = history

  try {
    for (let turn = 0; ; turn++) {
      // A barge-in between continuations has no stream to abort, so the loop
      // has to check for itself rather than opening another one.
      if (cancelled) return { text: text.trim(), tools: usedTools }

      const stream = client.beta.messages.stream({ ...params, messages })
      active = stream

      stream.on('text', (delta) => {
        text += delta
        handlers.onText(delta)
      })

      stream.on('streamEvent', (event) => {
        if (event.type !== 'content_block_start') return
        const block = event.content_block

        // Two different block types reach the HUD by the same road. Tools on a
        // remote MCP server come back as `mcp_tool_use`; Anthropic's own hosted
        // tools — web search among them — come back as `server_tool_use`, and
        // matching only the first meant a search produced no tool phase, no
        // spinner and no filler line. Just several seconds of silence.
        if (block.type === 'mcp_tool_use') {
          usedTools.push(block.name)
          handlers.onTool(block.name)
        } else if (block.type === 'server_tool_use') {
          usedTools.push(block.name)
          handlers.onTool(block.name.replace(/_/g, ' '))
        }
      })

      let final: Anthropic.Beta.BetaMessage
      try {
        final = await stream.finalMessage()
      } catch (err) {
        // A barge-in aborts this stream on purpose. That surfaces as a
        // rejection, and it isn't an error the user should see a toast for —
        // hand back what he'd already said.
        if (cancelled) return { text: text.trim(), tools: usedTools }
        throw err
      } finally {
        active = null
      }

      if (final.stop_reason === 'pause_turn' && turn < MAX_CONTINUATIONS) {
        messages = [...messages, { role: 'assistant', content: final.content }]
        continue
      }

      // Everything below has to go through onText as well as the return value.
      // App speaks the deltas; the returned text only feeds history, so a line
      // that is merely returned is a line nobody ever hears.
      if (final.stop_reason === 'refusal') {
        const line = "I can't help with that one, sir."
        handlers.onText(line)
        return { text: line, tools: usedTools }
      }

      if (final.stop_reason === 'max_tokens') {
        const line = ' There is more, if you want it.'
        handlers.onText(line)
        text += line
      } else if (final.stop_reason === 'pause_turn') {
        const line = ' That is taking longer than it should, sir. Ask me again.'
        handlers.onText(line)
        text += line
      }

      return { text: text.trim(), tools: usedTools }
    }
  } finally {
    active = null
  }
}

/**
 * Barge-in. Stops the generation rather than just muting it, so cutting JARVIS
 * off stops the tokens and the bill along with the voice.
 */
export function cancel(): void {
  cancelled = true
  active?.abort()
}

/**
 * Labels for the HUD's SYSTEMS rail.
 *
 * This is what is *configured*, not what is reachable. Anthropic dials these
 * servers from its own infrastructure when a tool actually runs, so the browser
 * has no way to check one without spending a turn — a revoked token shows green
 * here and only fails at the moment JARVIS tries to use it.
 */
export function connectedLabels(): string[] {
  return activeServers().map((s) => s.label)
}



================================================
FILE: src/lib/audio.ts
================================================
/**
 * A single shared microphone stream plus an analyser, so the reactor can pulse
 * with the user's voice. Opening the mic more than once causes Chrome to drop
 * the earlier stream, so everything that needs audio goes through here.
 */

let stream: MediaStream | null = null
let ctx: AudioContext | null = null
let analyser: AnalyserNode | null = null
let buf: Uint8Array | null = null

export async function getMic(): Promise<MediaStream> {
  if (stream) return stream
  stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  })
  return stream
}

export async function startAnalyser(): Promise<void> {
  if (analyser) return
  const s = await getMic()
  ctx = new AudioContext()
  const src = ctx.createMediaStreamSource(s)
  analyser = ctx.createAnalyser()
  analyser.fftSize = 512
  analyser.smoothingTimeConstant = 0.75
  src.connect(analyser)
  buf = new Uint8Array(analyser.frequencyBinCount)
}

/** 0..1 loudness. Returns 0 before the analyser is up. */
export function micLevel(): number {
  if (!analyser || !buf) return 0
  analyser.getByteFrequencyData(buf as Uint8Array<ArrayBuffer>)
  let sum = 0
  // Skip the lowest bins — they're mostly rumble and mains hum.
  for (let i = 4; i < buf.length; i++) sum += buf[i]
  const avg = sum / (buf.length - 4) / 255
  // Voice sits low in this range; stretch it so the visuals actually move.
  return Math.min(1, avg * 3.2)
}

/** Analyser fed from an <audio> element, so the orb reacts while JARVIS talks. */
export function attachOutputAnalyser(el: HTMLAudioElement): () => number {
  const c = new AudioContext()
  const src = c.createMediaElementSource(el)
  const a = c.createAnalyser()
  a.fftSize = 512
  a.smoothingTimeConstant = 0.7
  src.connect(a)
  a.connect(c.destination)
  const b = new Uint8Array(a.frequencyBinCount)
  return () => {
    a.getByteFrequencyData(b as Uint8Array<ArrayBuffer>)
    let sum = 0
    for (let i = 2; i < b.length; i++) sum += b[i]
    return Math.min(1, sum / (b.length - 2) / 255 * 3)
  }
}



================================================
FILE: src/lib/brain.ts
================================================
import { BACKEND } from '../config'
import * as direct from './anthropic'
import * as bridge from './bridge'
import type { AskHandlers, Msg } from './anthropic'
import type { Blade, Panel } from '../store'

export type { AskHandlers, Msg }
export type { ConnectionState } from './bridge'

/**
 * Picks the brain. Both backends answer a question and stream text and tool
 * events back; they differ in where they run and what they can reach.
 *
 *   bridge — a local Node process running the Claude Agent SDK. Uses your
 *            existing Claude Code login, so no API key, and every MCP server
 *            you have configured is available, including local stdio ones.
 *
 *   direct — the browser calls the Claude API itself. No process to run and it
 *            deploys as a static site, but it needs an API key in the bundle
 *            and can only use remote HTTP MCP servers.
 */

export const usingBridge = BACKEND === 'bridge'

/** Conversation state lives in the bridge session, so history is only threaded
 *  through on the direct path. */
export async function ask(
  prompt: string,
  history: Msg[],
  handlers: AskHandlers,
): Promise<{ text: string; tools: string[] }> {
  return usingBridge
    ? bridge.ask(prompt, handlers)
    : direct.ask([...history, { role: 'user', content: prompt }], handlers)
}

export async function warm(): Promise<void> {
  if (usingBridge) await bridge.warmBridge()
}

/** The bridge reports its server list twice — from config on connect, then
 *  with live status once the agent boots — so the HUD subscribes. */
export function watchServers(fn: (servers: string[]) => void): void {
  if (usingBridge) bridge.watchServers(fn)
}

/** HUD panels are pushed mid-turn by the `display` tool, not returned by ask(). */
export function watchPanels(fn: (panel: Panel) => void): void {
  if (usingBridge) bridge.watchPanels(fn)
}

/** Blades — the big surface — arrive the same way, from the `blade` tool. Like
 *  panels and the ui_* commands, this is a bridge capability: the direct path
 *  has no channel for a server to volunteer anything mid-turn. */
export function watchBlades(fn: (blade: Blade) => void): void {
  if (usingBridge) bridge.watchBlades(fn)
}

/**
 * Redressing the interface — theme, reactor, orbiting objects, effects — is a
 * bridge capability, like panels. The `ui_*` tools live in an in-process MCP
 * server inside the bridge and push straight down the open socket, mid-turn.
 * The direct path has no such channel: the browser talks to the Messages API
 * over one-shot HTTPS requests and gets back an answer, with nowhere for a
 * server to volunteer anything. On that backend this watcher simply never
 * fires and the interface stays exactly as it ships.
 */
export function watchUi(fn: (op: string, args: any) => void): void {
  if (usingBridge) bridge.watchUi(fn)
}

/**
 * The one thing the bridge asks US for.
 *
 * Every other channel here is the bridge volunteering something mid-turn. A
 * camera frame is the exception — the hardware is in the browser and the model
 * is in the bridge — so this handler answers a request rather than receiving a
 * push. Bridge-only for the same reason as the rest: the direct path is one-shot
 * HTTPS, with nowhere for a request to arrive.
 */
export function watchCapture(
  fn: (req: bridge.CaptureRequest) => Promise<bridge.CaptureResult>,
): void {
  if (usingBridge) bridge.watchCapture(fn)
}

/**
 * Barge-in. Stops the answer on both paths and settles whatever `ask()` call
 * is outstanding, so the caller's await always returns — on the bridge by
 * interrupting the agent and resolving with the text so far, on the direct
 * path by aborting the stream so the model stops generating and billing.
 */
export function cancel(): void {
  if (usingBridge) bridge.cancel()
  else direct.cancel()
}

/** The older name for `cancel()`. */
export function interrupt(): void {
  cancel()
}

/**
 * Whether the brain is reachable right now.
 *
 * Only meaningful on the bridge, where a live socket is the session. The direct
 * path holds no connection between turns — each one is its own HTTPS request —
 * so there is nothing that can be down until you try it.
 */
export function isConnected(): boolean {
  return usingBridge ? bridge.isConnected() : true
}

/**
 * Connection state, for the UI.
 *
 * Worth surfacing because in bridge mode the socket *is* the conversation: all
 * of JARVIS's memory of the exchange lives in the agent session behind it, so a
 * drop wipes the conversation while the transcript on screen still shows it.
 * Never fires on the direct path, which has no connection to lose.
 */
export function watchConnection(
  fn: (state: bridge.ConnectionState) => void,
): void {
  if (usingBridge) bridge.watchConnection(fn)
}

/** Labels for the HUD's SYSTEMS rail. */
export function connectedLabels(): string[] {
  return usingBridge ? bridge.bridgeServers() : direct.connectedLabels()
}



================================================
FILE: src/lib/bridge.ts
================================================
import type { AskHandlers } from './anthropic'
import type { Blade, Panel } from '../store'
import { BRIDGE_WS_URL } from '../config'

/**
 * Client for the local bridge (see bridge/server.mjs).
 *
 * Same `ask()` shape as the browser-direct path, so App.tsx doesn't care which
 * brain is behind it. The difference is what's reachable: this one runs on your
 * machine, so every MCP server in your Claude Code config is in play.
 *
 * The socket is the session. The bridge holds one Claude Agent SDK query per
 * connection and the whole conversation lives inside it, so a dropped socket
 * silently wipes JARVIS's memory of the exchange while the transcript on screen
 * still shows it. That is why the reconnect below is loud rather than
 * invisible: `watchConnection` exists so the HUD can say so.
 */

/** Anything the bridge sends. Deliberately loose — a frame from a future
 *  bridge build should be ignored, not crash the turn. */
type Frame = {
  type?: string
  delta?: string
  name?: string
  text?: string
  message?: string
  panel?: Panel
  blade?: Blade
  op?: string
  args?: unknown
  id?: string
  ask?: string
  reason?: string
  mode?: string
  seconds?: number
  when?: string
  servers?: Array<string | { name?: string }>
}

/** Every question gets an id so its answer can be told from anyone else's. */
let askSeq = 0

let socket: WebSocket | null = null
let connecting: Promise<WebSocket> | null = null

/** Server names reported by the bridge, for the HUD readout. */
let servers: string[] = []
export const bridgeServers = () => servers

/** The list arrives twice — once from config, once with live status — so the
 *  HUD subscribes rather than reading it a single time at boot. */
let onServers: ((s: string[]) => void) | null = null
export function watchServers(fn: (s: string[]) => void) {
  onServers = fn
}

/** Panels arrive out of band — they're pushed while a turn is in flight,
 *  not returned by it. */
let onPanel: ((panel: Panel) => void) | null = null
export function watchPanels(fn: (panel: Panel) => void) {
  onPanel = fn
}

/**
 * The one request the bridge makes of us rather than the other way round.
 *
 * Everything else on this socket is pushed at the browser and needs no answer.
 * A camera frame has to travel back, so this handler is registered by the app
 * and its result is returned against the request's id.
 */
export type CaptureRequest = {
  /** 'look' for a single frame, 'watch' for a grid over time. */
  mode: 'look' | 'watch'
  reason: string
  seconds: number
  /** 'now' records forward; 'past' reads the rolling buffer. */
  when: 'now' | 'past'
}
export type CaptureResult = { data?: string; mimeType?: string; error?: string }

let onCapture: ((req: CaptureRequest) => Promise<CaptureResult>) | null = null
export function watchCapture(fn: (req: CaptureRequest) => Promise<CaptureResult>) {
  onCapture = fn
}

/** Blades arrive the same way panels do — pushed mid-turn, so the article is
 *  already open as he starts the sentence about it. */
let onBlade: ((blade: Blade) => void) | null = null
export function watchBlades(fn: (blade: Blade) => void) {
  onBlade = fn
}

/** Commands that redress the interface — theme, reactor, orbits, effects. Same
 *  out-of-band route as panels: JARVIS issues them while he is still mid-answer
 *  so the change is on screen as he says it, which means they cannot ride back
 *  on the turn's result. The op/args pair stays untyped here on purpose — this
 *  module is a transport, and the store is where the shape is decided. */
let onUi: ((op: string, args: any) => void) | null = null
export function watchUi(fn: (op: string, args: any) => void) {
  onUi = fn
}

/**
 * Connection state, for the UI.
 *
 *   'open'        — first connection of the page.
 *   'lost'        — the socket died. The agent session died with it, so
 *                   everything said so far is gone as far as JARVIS knows.
 *   'reconnected' — we're back, on a fresh session with no memory of the above.
 */
export type ConnectionState = 'open' | 'lost' | 'reconnected'
let onConnection: ((state: ConnectionState) => void) | null = null
export function watchConnection(fn: (state: ConnectionState) => void) {
  onConnection = fn
}

export function isConnected(): boolean {
  return socket?.readyState === WebSocket.OPEN
}

// ---------------------------------------------------------------------------
// Connection
// ---------------------------------------------------------------------------

function deferred() {
  let resolve!: () => void
  const promise = new Promise<void>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

/** Resolved by the socket-level dispatcher on the first `ready` of the current
 *  connection. Re-armed per connection so a reconnect re-announces. */
let firstReady = deferred()

let everConnected = false

/** Backoff for the automatic re-dial. It gives up after the last delay rather
 *  than retrying forever — a bridge that has been down for half a minute is
 *  usually one you stopped on purpose, and the next ask() re-dials anyway. */
const RECONNECT_DELAYS = [500, 1000, 2000, 4000, 8000, 8000]
let attempt = 0
let reconnectTimer = 0

function scheduleReconnect() {
  if (attempt >= RECONNECT_DELAYS.length) return
  const delay = RECONNECT_DELAYS[attempt]
  attempt += 1
  clearTimeout(reconnectTimer)
  reconnectTimer = window.setTimeout(() => {
    void connect().catch(() => {})
  }, delay)
}

/**
 * One message listener per socket, owning everything that isn't part of a
 * turn. It used to live inside warmBridge, bound to that one socket: after any
 * reconnect the SYSTEM rail froze for the life of the page, and every extra
 * warmBridge() call leaked another listener onto the same socket.
 */
function dispatch(ws: WebSocket) {
  ws.addEventListener('message', (e: MessageEvent) => {
    let msg: Frame
    try {
      msg = JSON.parse(e.data as string)
    } catch {
      return
    }

    if (msg.type === 'ready') {
      // The bridge announces immediately on connect from Claude Code's config,
      // then again with live status once the agent initialises. Keep listening
      // so the later, more accurate list wins.
      servers = (msg.servers ?? [])
        .map((s) => (typeof s === 'string' ? s : (s.name ?? '')))
        .filter(Boolean)
      onServers?.(servers)
      firstReady.resolve()
    } else if (msg.type === 'panel' && msg.panel) {
      onPanel?.(msg.panel)
    } else if (msg.type === 'blade' && msg.blade) {
      onBlade?.(msg.blade)
    } else if (msg.type === 'capture' && msg.id) {
      const id = msg.id
      const reply = (payload: Record<string, unknown>) => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'reply', id, ...payload }))
        }
      }
      if (!onCapture) {
        reply({ error: 'The interface has no camera handler.' })
      } else {
        // Always answers, even on failure: the bridge is holding a turn open
        // waiting for this, and a rejection that never arrives is a turn that
        // hangs until the idle timer notices.
        onCapture({
          mode: msg.mode === 'watch' ? 'watch' : 'look',
          reason: msg.reason ?? '',
          seconds: Math.max(2, Math.min(15, Number(msg.seconds) || 6)),
          when: msg.when === 'past' ? 'past' : 'now',
        })
          .then(reply)
          .catch((err) => reply({ error: String(err?.message ?? err) }))
      }
    } else if (msg.type === 'ui' && msg.op) {
      // A `ui` frame with no args is normal — reset and clear take none — so an
      // absent args object is an empty one, not a reason to drop the command.
      onUi?.(msg.op, (msg.args ?? {}) as Record<string, unknown>)
    }
  })
}

function connect(): Promise<WebSocket> {
  if (socket?.readyState === WebSocket.OPEN) return Promise.resolve(socket)
  if (connecting) return connecting

  firstReady = deferred()

  connecting = new Promise<WebSocket>((resolve, reject) => {
    const ws = new WebSocket(BRIDGE_WS_URL)
    let settled = false

    /**
     * Every terminal path runs through here, and clearing `connecting` is the
     * whole point. The timeout used to reject without clearing it, which
     * bricked the client: the fast path above hands that same dead promise to
     * every later caller, so one slow start cost you a page reload.
     */
    const settle = (err: Error | null) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      connecting = null
      if (err) reject(err)
      else resolve(ws)
    }

    const timer = setTimeout(() => {
      ws.close()
      settle(new Error('Bridge not responding — is `npm run bridge` running?'))
    }, 6000)

    ws.onopen = () => {
      socket = ws
      attempt = 0
      dispatch(ws)
      settle(null)
      onConnection?.(everConnected ? 'reconnected' : 'open')
      everConnected = true
    }
    ws.onerror = () => {
      /**
       * The browser will not tell us why.
       *
       * A refused handshake and a rejected Origin arrive here identically — no
       * status, no reason, just `error` — and the two have completely different
       * fixes. The old message named only one of them, and confidently: it said
       * to start the bridge. When the real cause was the page being served on a
       * port outside the range the bridge trusts, that advice sent everyone to
       * inspect a process that was running perfectly the whole time.
       *
       * So say both, and put the actual port in front of them, since that is
       * the fact that distinguishes the two cases at a glance.
       */
      settle(
        new Error(
          `Cannot reach the bridge at ${BRIDGE_WS_URL}. Either it is not ` +
            'running (start it with `npm start`), or this page is on a port it ' +
            `refuses — it accepts localhost:5173-5199 and 4173-4199, and this ` +
            `page is on ${location.port || '80'}.`,
        ),
      )
    }
    ws.onclose = () => {
      // A close before open is just a failed dial; after open it's a lost
      // session, and the two want different handling.
      settle(new Error('The bridge closed the connection.'))
      if (socket === ws) {
        socket = null
        onConnection?.('lost')
        scheduleReconnect()
      }
    }
  })

  return connecting
}

/** Open the socket early so the first "Hey Jarvis" isn't waiting on a handshake. */
export async function warmBridge(): Promise<void> {
  await connect()
  // Don't block startup if the bridge never announces — the dispatcher fills
  // the rail in whenever the list does turn up.
  await Promise.race([
    firstReady.promise,
    new Promise<void>((resolve) => setTimeout(resolve, 2500)),
  ])
}

// ---------------------------------------------------------------------------
// Turns
// ---------------------------------------------------------------------------

/**
 * No frame of any kind for two minutes means the turn is never coming back.
 * Generous on purpose: a long agent run can sit silent through a slow tool,
 * and cutting a real answer off is worse than waiting. What this catches is
 * the case that used to hang forever — the bridge alive but the turn lost.
 */
const IDLE_TIMEOUT_MS = 120_000

/** The turn in flight, so a barge-in can settle it locally. */
let pending: { finish: (fallback?: string) => void } | null = null

export async function ask(
  prompt: string,
  handlers: AskHandlers,
): Promise<{ text: string; tools: string[] }> {
  /**
   * A new question supersedes the one in flight.
   *
   * Two concurrent turns genuinely would corrupt each other — both listeners
   * see every delta, and the first 'done' resolves both with the other's text —
   * but refusing the new one was the wrong way to prevent that. It surfaced as
   * "JARVIS is already answering", which is a sentence about this module's
   * bookkeeping rather than about anything the user did, and it contradicts the
   * premise the whole app is built on: say something and it becomes the turn.
   *
   * It fired far more than it looked like it should, because the only thing
   * that cleared the slot was a barge-in — and a barge-in only fires in guard
   * mode. A transcript can arrive well after the speech that produced it: the
   * segment queue means several can be waiting, and their onsets happened while
   * the machine was still listening, when nothing interrupts. So the second
   * utterance of a normal sentence could land on a turn that was already
   * running and simply be refused.
   *
   * Cancelling settles the old promise synchronously, so by the time the code
   * below claims the slot there is nothing left to collide with. The abandoned
   * turn's caller sees its own `stale()` check and stands down quietly.
   */
  if (pending) cancel()

  // Claim the slot in this same tick. connect() below awaits, and two calls
  // made before it settles would otherwise both sail past the check above.
  let cancelledWhileDialling = false
  pending = {
    finish: () => {
      cancelledWhileDialling = true
    },
  }

  let ws: WebSocket
  try {
    ws = await connect()
  } catch (err) {
    pending = null
    throw err
  }

  // Barged in on before the socket was even up. Nothing was ever asked.
  if (cancelledWhileDialling) {
    pending = null
    return { text: '', tools: [] }
  }

  const id = `a${++askSeq}`
  const tools: string[] = []
  let text = ''

  return new Promise((resolve, reject) => {
    let done = false
    let timer = 0

    const cleanup = () => {
      done = true
      pending = null
      clearTimeout(timer)
      ws.removeEventListener('message', onMessage)
      ws.removeEventListener('close', onClose)
      ws.removeEventListener('error', onError)
    }

    const finish = (fallback = '') => {
      if (done) return
      cleanup()
      // Prefer the streamed text; fall back to the final result if this build
      // didn't emit deltas.
      resolve({ text: (text || fallback).trim(), tools })
    }

    const fail = (err: Error) => {
      if (done) return
      cleanup()
      reject(err)
    }

    const arm = () => {
      clearTimeout(timer)
      timer = window.setTimeout(() => {
        fail(new Error('The bridge went quiet — that turn was lost, sir.'))
      }, IDLE_TIMEOUT_MS)
    }

    const onMessage = (e: MessageEvent) => {
      // Any frame at all is proof of life, including ones this turn ignores.
      arm()

      let msg: Frame
      try {
        msg = JSON.parse(e.data as string)
      } catch {
        // A frame we can't read is not a reason to abandon the turn. It used
        // to be: the parse threw inside the listener, nothing settled the
        // promise, and App's `busy` flag stayed true for the life of the page.
        return
      }

      /**
       * Somebody else's answer.
       *
       * A superseded turn keeps streaming for a moment after it is abandoned,
       * and this listener is attached to the socket rather than to a turn — so
       * without this check the tail of the old answer is read as the beginning
       * of the new one. Measured before it existed: ask for ALPHA, barge in,
       * ask for BRAVO, and BRAVO's answer came back as "ALPHA".
       */
      if (msg.ask && msg.ask !== id) return

      try {
        switch (msg.type) {
          case 'text':
            text += msg.delta ?? ''
            handlers.onText(msg.delta ?? '')
            break

          case 'tool':
            if (!msg.name) break
            tools.push(msg.name)
            handlers.onTool(prettyToolName(msg.name))
            break

          case 'done':
            finish(msg.text ?? '')
            break

          case 'error':
            fail(new Error(msg.message ?? 'The bridge reported an error.'))
            break
        }
      } catch (err) {
        fail(err instanceof Error ? err : new Error(String(err)))
      }
    }

    const onClose = () => {
      fail(new Error('The bridge disconnected mid-answer — that session is gone.'))
    }
    const onError = () => {
      fail(new Error('The connection to the bridge failed.'))
    }

    pending = { finish }
    ws.addEventListener('message', onMessage)
    ws.addEventListener('close', onClose)
    ws.addEventListener('error', onError)
    arm()

    try {
      ws.send(JSON.stringify({ type: 'ask', text: prompt, id }))
    } catch (err) {
      // The socket can go into CLOSING between connect() resolving and here.
      fail(err instanceof Error ? err : new Error(String(err)))
    }
  })
}

/**
 * Cut JARVIS off mid-answer.
 *
 * Tells the bridge to stop, then settles the in-flight turn here rather than
 * waiting for a 'done' that a barge-in may never produce. Whatever he had
 * already said is returned, so the caller's await always comes back and the
 * transcript keeps the half-sentence the user actually heard.
 */
export function cancel(): void {
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ type: 'interrupt' }))
  }
  pending?.finish()
}

/** The older name for `cancel()`. */
export function interrupt(): void {
  cancel()
}

/** `mcp__higgsfield__generate_image` -> `higgsfield · generate image` */
function prettyToolName(raw: string): string {
  if (!raw.startsWith('mcp__')) return raw
  const [, server, ...rest] = raw.split('__')
  return `${server} · ${rest.join(' ').replace(/_/g, ' ')}`
}



================================================
FILE: src/lib/camera.ts
================================================
/**
 * The camera, and everything that looks through it.
 *
 * One stream, shared. Hand tracking wants it, the camera blade wants it, and
 * looking at something wants it — and a second getUserMedia makes Chrome drop
 * the first, so anything that opens its own would silently blind the others.
 * Everything here goes through one refcounted handle.
 *
 * Three ways of seeing, because "look at this" means three different things:
 *
 *   grabFrame   — one photograph. What is in front of me right now.
 *   watchAhead  — the next few seconds, as a grid. What am I doing.
 *   recentGrid  — the last few seconds, as a grid. What did I just do.
 *
 * The grid is the whole trick for the last two. A model sees images, not video,
 * so a clip has to become a contact sheet: frames sampled evenly, laid out in
 * reading order, each stamped with its offset so the order is unambiguous and
 * the model can talk about timing rather than just contents.
 *
 * Nothing is written to disk and nothing leaves the machine except the single
 * still that a tool call returns. The rolling buffer exists only while the
 * camera is open and is dropped the moment it closes.
 */

/** Frames per second kept in the rolling buffer. Enough to catch a gesture,
 *  cheap enough to run alongside hand tracking. */
const BUFFER_FPS = 6
/** How much past to keep. Long enough for "what did I just do", short enough
 *  that the memory cost is a few megabytes rather than a few hundred. */
const BUFFER_SECONDS = 10

/** Each cell in a contact sheet. Small on purpose — nine of these is already a
 *  large image, and detail past this adds tokens rather than understanding. */
const CELL_W = 426
const CELL_H = 240

let stream: MediaStream | null = null
let video: HTMLVideoElement | null = null
/** How many things currently need the camera. It closes at zero, not before. */
let holders = 0

export const diag = {
  open: false,
  holders: 0,
  buffered: 0,
  lastError: '',
}

if (typeof window !== 'undefined') {
  ;(window as unknown as Record<string, unknown>).__camera = diag
}

/* ------------------------------------------------------------------- stream */

/**
 * Take a hold on the camera. Every caller must release it exactly once.
 *
 * Refcounted rather than "open if closed", because the failure mode of getting
 * that wrong is invisible: whoever closes it last takes the picture away from
 * everyone still using it, and the symptom is another feature going blind for
 * reasons that have nothing to do with it.
 */
export async function holdCamera(): Promise<HTMLVideoElement> {
  holders++
  diag.holders = holders
  if (video && stream) return video

  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 1280, height: 720, facingMode: 'user' },
    })
    const el = document.createElement('video')
    el.autoplay = true
    el.playsInline = true
    el.muted = true
    el.srcObject = stream
    await el.play()
    video = el
    diag.open = true
    diag.lastError = ''
    return el
  } catch (err) {
    // The hold is given back on failure, or the count drifts up for ever and
    // the camera can never be closed.
    holders = Math.max(0, holders - 1)
    diag.holders = holders
    diag.lastError = String((err as Error)?.message ?? err)
    throw err
  }
}

/** Give back a hold. The camera light goes out when the last one does. */
export function releaseCamera(): void {
  holders = Math.max(0, holders - 1)
  diag.holders = holders
  if (holders > 0) return
  stopBuffer()
  if (video) {
    video.pause()
    video.srcObject = null
    video = null
  }
  // Stopping every track is what actually extinguishes the hardware light.
  // Anything less leaves it on, and a user who sees that is right to distrust
  // every other claim this interface makes about its camera.
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
  diag.open = false
}

export const cameraLive = () => Boolean(video && stream)
export const cameraStream = () => stream

/* -------------------------------------------------------------------- frames */

function drawTo(canvas: HTMLCanvasElement, w: number, h: number) {
  const ctx = canvas.getContext('2d')
  if (!ctx || !video) return null
  canvas.width = w
  canvas.height = h
  /**
   * Drawn unmirrored, deliberately.
   *
   * The hand overlay mirrors its coordinates because a mirror is what a person
   * expects to see of themselves. The raw frame is not mirrored, and for
   * looking at something that is the correct choice: hold a label up to the
   * camera and the raw frame reads it the right way round, while a mirrored
   * one hands the model text backwards.
   */
  ctx.drawImage(video, 0, 0, w, h)
  return ctx
}

const toJpeg = (canvas: HTMLCanvasElement, q = 0.82) => {
  const url = canvas.toDataURL('image/jpeg', q)
  return { data: url.slice(url.indexOf(',') + 1), mimeType: 'image/jpeg' }
}

/** One frame, full size. */
export function grabFrame(): { data: string; mimeType: string } {
  if (!video?.videoWidth) throw new Error('the camera is not ready')
  const canvas = document.createElement('canvas')
  if (!drawTo(canvas, video.videoWidth, video.videoHeight)) {
    throw new Error('could not read the camera frame')
  }
  return toJpeg(canvas)
}

/* -------------------------------------------------------------------- buffer */

type Shot = { at: number; bitmap: HTMLCanvasElement }

let buffer: Shot[] = []
let bufferTimer: ReturnType<typeof setInterval> | null = null

/**
 * Start remembering the recent past.
 *
 * Frames are kept as small canvases rather than as encoded images: encoding
 * costs real time and most of these are thrown away unlooked-at, so paying for
 * it up front would be paying six times a second for something used once.
 */
export function startBuffer(): void {
  if (bufferTimer) return
  bufferTimer = setInterval(() => {
    if (!video?.videoWidth) return
    const cell = document.createElement('canvas')
    if (!drawTo(cell, CELL_W, CELL_H)) return
    buffer.push({ at: performance.now(), bitmap: cell })
    const cutoff = performance.now() - BUFFER_SECONDS * 1000
    while (buffer.length && buffer[0].at < cutoff) buffer.shift()
    diag.buffered = buffer.length
  }, 1000 / BUFFER_FPS)
}

export function stopBuffer(): void {
  if (bufferTimer) clearInterval(bufferTimer)
  bufferTimer = null
  buffer = []
  diag.buffered = 0
}

/* --------------------------------------------------------------------- grids */

/**
 * Lay frames out as a contact sheet.
 *
 * Reading order, left to right and top to bottom, with each cell stamped with
 * its offset in seconds. The stamps are not decoration: without them a model
 * looking at nine similar frames has no way to know which came first, and will
 * describe a sequence of events in whatever order it happens to read them.
 */
function contactSheet(
  shots: { at: number; bitmap: HTMLCanvasElement }[],
  originAt: number,
): { data: string; mimeType: string } {
  const n = shots.length
  const cols = n <= 2 ? n : n <= 6 ? 3 : 4
  const rows = Math.ceil(n / cols)
  const canvas = document.createElement('canvas')
  canvas.width = cols * CELL_W
  canvas.height = rows * CELL_H
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('could not build the grid')

  ctx.fillStyle = '#000'
  ctx.fillRect(0, 0, canvas.width, canvas.height)

  shots.forEach((shot, i) => {
    const x = (i % cols) * CELL_W
    const y = Math.floor(i / cols) * CELL_H
    ctx.drawImage(shot.bitmap, x, y, CELL_W, CELL_H)

    const label = `${i + 1}  ${((shot.at - originAt) / 1000).toFixed(1)}s`
    ctx.font = '600 22px ui-monospace, monospace'
    // Drawn twice — dark underneath, light on top — so the stamp survives both
    // a bright frame and a dark one without a panel behind it.
    ctx.lineWidth = 4
    ctx.strokeStyle = 'rgba(0,0,0,0.85)'
    ctx.strokeText(label, x + 12, y + 30)
    ctx.fillStyle = '#fff'
    ctx.fillText(label, x + 12, y + 30)

    ctx.strokeStyle = 'rgba(255,255,255,0.25)'
    ctx.lineWidth = 1
    ctx.strokeRect(x + 0.5, y + 0.5, CELL_W - 1, CELL_H - 1)
  })

  return toJpeg(canvas, 0.78)
}

/** Evenly spaced picks, always including the first and last. */
function sample<T>(items: T[], want: number): T[] {
  if (items.length <= want) return items
  const out: T[] = []
  for (let i = 0; i < want; i++) {
    out.push(items[Math.round((i * (items.length - 1)) / (want - 1))])
  }
  return out
}

/**
 * Watch for the next few seconds and hand back a grid.
 *
 * Forward-looking, so it is the right tool for "watch me do this" — the answer
 * is about something that has not happened yet when the question is asked.
 */
export async function watchAhead(
  seconds: number,
  frames: number,
): Promise<{ data: string; mimeType: string }> {
  if (!video?.videoWidth) throw new Error('the camera is not ready')
  const shots: Shot[] = []
  const started = performance.now()
  const gap = (seconds * 1000) / Math.max(1, frames - 1)

  for (let i = 0; i < frames; i++) {
    const cell = document.createElement('canvas')
    if (drawTo(cell, CELL_W, CELL_H)) {
      shots.push({ at: performance.now(), bitmap: cell })
    }
    if (i < frames - 1) await new Promise((r) => setTimeout(r, gap))
  }
  if (!shots.length) throw new Error('no frames were captured')
  return contactSheet(shots, started)
}

/**
 * The last few seconds, as a grid.
 *
 * Only possible while the buffer is running, which it is whenever the camera
 * blade is open. This is what answers "what did I just do" — a question that
 * cannot be answered by starting to record when it is asked.
 */
export function recentGrid(
  seconds: number,
  frames: number,
): { data: string; mimeType: string } | null {
  const cutoff = performance.now() - seconds * 1000
  const window = buffer.filter((s) => s.at >= cutoff)
  if (window.length < 2) return null
  const picked = sample(window, frames)
  return contactSheet(picked, picked[0].at)
}

export const bufferedSeconds = () =>
  buffer.length < 2 ? 0 : (buffer[buffer.length - 1].at - buffer[0].at) / 1000



================================================
FILE: src/lib/capabilities.ts
================================================
import { BACKEND, BRIDGE_HTTP_URL, env } from '../config'

/**
 * What speech engines are actually available, decided once at boot.
 *
 * The whole point is that the app runs for anyone. A student who has done
 * nothing but install Claude Code and log in gets the browser's own speech
 * recognition and voice — no keys, no accounts, it just works. A student who
 * also has an ElevenLabs key (in their Claude Code config or a .env) gets Scribe
 * transcription and the ElevenLabs voice instead, automatically, with no flag to
 * set. This module is how the rest of the app learns which of those two worlds
 * it is in, so voice.ts and tts.ts never have to guess.
 *
 * The premium paths both live behind the bridge — it holds the key and makes
 * the calls, so the browser never sees a secret. In direct mode (no bridge)
 * only a key baked into the bundle could reach ElevenLabs for speech, and that
 * is not a path worth encouraging, so direct mode is treated as browser-only.
 */

export type Capabilities = {
  /** ElevenLabs speech-to-text (Scribe) is reachable via the bridge. */
  stt: boolean
  /** ElevenLabs text-to-speech is reachable via the bridge. */
  tts: boolean
}

/** Browser-only until the probe says otherwise. Safe default: the app works. */
let current: Capabilities = { stt: false, tts: false }
let probed = false

/** The last known capabilities. Read synchronously by the voice and speech
 *  layers; accurate once `probeCapabilities` has resolved during boot. */
export function caps(): Capabilities {
  return current
}

export function capabilitiesProbed(): boolean {
  return probed
}

/**
 * Ask the bridge what it can do, once. Called during the boot sequence, before
 * the voice loop starts, so the first "Hey Jarvis" already uses the right
 * engine. Never throws: a failed probe simply leaves the browser fallback in
 * place, which is the correct behaviour when the bridge is unreachable.
 */
export async function probeCapabilities(): Promise<Capabilities> {
  if (BACKEND !== 'bridge') {
    // No bridge to ask. Direct mode has no server-side speech, so browser only.
    current = { stt: false, tts: false }
    probed = true
    return current
  }
  try {
    const res = await fetch(`${BRIDGE_HTTP_URL}/health`, {
      signal: AbortSignal.timeout(3000),
    })
    if (res.ok) {
      const h = (await res.json()) as { stt?: boolean; tts?: boolean }
      current = { stt: Boolean(h.stt), tts: Boolean(h.tts) }
    }
  } catch {
    // Bridge down or slow — stay on the browser engines rather than blocking
    // boot on a health check that is only an optimisation.
  }
  probed = true
  return current
}

/** A short human label for the HUD: what voice stack is actually in play. */
export function engineLabel(): string {
  const c = current
  if (c.stt && c.tts) return 'ElevenLabs'
  if (c.tts) return 'ElevenLabs voice'
  // env.elevenKey is only meaningful in direct mode; harmless to mention.
  if (env.elevenKey && BACKEND !== 'bridge') return 'ElevenLabs (direct)'
  return 'browser speech'
}



================================================
FILE: src/lib/clap.ts
================================================
import { getMic } from './audio'

/**
 * Clap to wake him up.
 *
 * The ignition button exists because browsers will not let a page make a sound
 * until someone has interacted with it. That is still true, so the button is
 * not going anywhere — but there is no reason it should be the only way in, and
 * clapping at a dark room to bring it up is a better opening than clicking a
 * button.
 *
 * A clap is not loud, it is SHARP. Distinguishing it from a door, a cough or a
 * dropped mug is entirely a question of shape: a clap goes from silence to peak
 * in a couple of milliseconds and is gone again inside a tenth of a second.
 * Almost nothing else in a room does both. So this looks for three things in
 * order — quiet before, a near-instant rise, and a fast collapse — and refuses
 * anything that fails one of them. Loudness alone is not evidence.
 */

/** How far above the running floor counts as a candidate transient. */
const PEAK_OVER_FLOOR = 7
/** ...and an absolute floor, so a silent room cannot make a whisper a clap. */
const MIN_PEAK = 0.055

/** The room has to have been this quiet just before the strike. */
const QUIET_BEFORE = 0.16
/** Frames of history kept — about a third of a second at 60fps. */
const HISTORY = 20
/** How many frames back "just before" means. */
const LOOKBACK = 5

/** Confirmed once the level has fallen this far below the peak... */
const DECAY_TO = 0.35
/** ...within this long. Speech and music simply do not collapse this fast. */
const DECAY_MS = 130
/** A candidate that has not decayed by now was something sustained. */
const GIVE_UP_MS = 260

/** Nothing counts for this long after a clap, so one strike is one event. */
const COOLDOWN_MS = 1200

export type ClapListener = { stop: () => void }

export const diag = {
  listening: false,
  claps: 0,
  lastPeak: 0,
  rejected: '',
}

if (typeof window !== 'undefined') {
  ;(window as unknown as Record<string, unknown>).__clap = diag
}

/**
 * Listen until told to stop. Resolves once the microphone is actually open, so
 * a caller can tell "not listening" from "listening and hearing nothing".
 *
 * Never throws for a refused microphone — clapping is an alternative to the
 * button, not a requirement, and an interface that reports an error about a
 * feature the user never asked for is worse than one that quietly does without.
 */
export async function listenForClap(onClap: () => void): Promise<ClapListener> {
  let stream: MediaStream
  try {
    stream = await getMic()
  } catch {
    diag.rejected = 'microphone unavailable'
    return { stop: () => {} }
  }

  const ctx = new AudioContext()
  void ctx.resume()
  const source = ctx.createMediaStreamSource(stream)
  const analyser = ctx.createAnalyser()
  // Small window: we are looking for an attack, and a long FFT smears exactly
  // the sharpness that identifies one.
  analyser.fftSize = 512
  analyser.smoothingTimeConstant = 0
  source.connect(analyser)
  const buf = new Float32Array(analyser.fftSize)

  const history: number[] = []
  let floor = 0.01
  let stopped = false
  let raf = 0
  let lastClap = 0

  /** A transient under examination, waiting to prove it decays. */
  let candidate: { at: number; peak: number } | null = null

  const rms = () => {
    analyser.getFloatTimeDomainData(buf)
    let sum = 0
    for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
    return Math.sqrt(sum / buf.length)
  }

  const tick = () => {
    if (stopped) return
    raf = requestAnimationFrame(tick)

    const now = performance.now()
    const level = rms()
    history.push(level)
    if (history.length > HISTORY) history.shift()

    // The floor tracks the room, and never while a candidate is in flight —
    // otherwise the clap itself raises the bar it is being measured against.
    if (!candidate && level < floor * 3) {
      floor += (level - floor) * 0.05
      floor = Math.max(floor, 0.002)
    }

    if (candidate) {
      if (level < candidate.peak * DECAY_TO && now - candidate.at < DECAY_MS) {
        // Quiet before, instant rise, immediate collapse. That is a clap.
        candidate = null
        lastClap = now
        diag.claps++
        diag.rejected = ''
        onClap()
      } else if (now - candidate.at > GIVE_UP_MS) {
        // Still going. A voice, a chair, music — something with a body to it.
        diag.rejected = 'too sustained to be a clap'
        candidate = null
      } else {
        candidate.peak = Math.max(candidate.peak, level)
      }
      return
    }

    if (now - lastClap < COOLDOWN_MS) return
    if (level < MIN_PEAK || level < floor * PEAK_OVER_FLOOR) return

    // Was the room actually quiet a moment ago? A rise out of noise is a swell,
    // not a strike, and this is the test that rejects most of speech.
    const before = history[history.length - 1 - LOOKBACK]
    if (before === undefined || before > level * QUIET_BEFORE) {
      diag.rejected = 'no silence before it'
      return
    }

    diag.lastPeak = level
    candidate = { at: now, peak: level }
  }

  tick()
  diag.listening = true

  return {
    stop: () => {
      stopped = true
      diag.listening = false
      cancelAnimationFrame(raf)
      try {
        source.disconnect()
        // The shared microphone stream is NOT stopped here. It belongs to
        // audio.ts and the voice loop takes it over the moment JARVIS boots;
        // stopping it would take the assistant's hearing with it.
        void ctx.close()
      } catch {
        /* already gone */
      }
    },
  }
}



================================================
FILE: src/lib/fillers.ts
================================================
/**
 * Filler speech.
 *
 * A tool call can take ten seconds, and silence that long reads as a crash. So
 * JARVIS says something the instant work starts — then goes quiet until he has
 * an answer. One acknowledgement, no progress chatter.
 *
 * The phrasing follows the character's actual grammar rather than generic
 * assistant-speak, which matters more than it sounds:
 *
 *   - Working lines are subjectless present participles: "Compiling.",
 *     "Cross-referencing." Not "I'm now checking" and never "let me".
 *   - There is no snap-to compliance formula. "Right away" and "At once" are
 *     not in his vocabulary; acknowledgement is deferential, not eager.
 *   - No filler words, no enthusiasm, no apology, no exclamation marks.
 *   - "Sir" fronted means urgency; final means routine. These are all routine,
 *     so it goes at the end, and only sometimes.
 */

/** Said as soon as the first tool fires, before any answer exists. */
const WORKING = [
  'Working on it, sir.',
  'Compiling.',
  'Retrieving.',
  'Accessing the archive.',
  'Cross-referencing.',
  'Running the query now.',
  'Searching.',
  'Under way.',
]

/** Acknowledging an order where no tool is involved. */
const ACKNOWLEDGE = [
  'As you wish, sir.',
  'Very good, sir.',
  'Certainly.',
  'Understood.',
  'Consider it done.',
  'Directly, sir.',
]

/** Answering to his name, before the user has said what they want. */
const ATTENTION = [
  'Yes, sir?',
  'Sir?',
  'At your service, sir.',
  'Standing by.',
  'Awake, sir.',
]

/**
 * Avoids repeating the same phrase twice running, which is what makes canned
 * lines sound canned. Keeps one slot of history per pool.
 */
function makePicker(pool: string[]) {
  let last = -1
  return () => {
    if (pool.length < 2) return pool[0] ?? ''
    let i = last
    while (i === last) i = Math.floor(Math.random() * pool.length)
    last = i
    return pool[i]
  }
}

export const working = makePicker(WORKING)
export const acknowledge = makePicker(ACKNOWLEDGE)
export const attention = makePicker(ATTENTION)

/**
 * Naming the task is warmer than a generic acknowledgement and shows the
 * integration off on camera. Still participial, still under five words.
 *
 * MCP tool names are `mcp__<server>__<tool>`, and the two halves say different
 * things: the server is who is being asked, the tool is what is being asked
 * for. Matching one flat substring against the whole string gets both wrong —
 * `mcp__playwright__browser_click` announced a web search because "browse"
 * appeared earlier in the table than "browser", `Get-Report` looked like a code
 * repository, `Get-Events` like a calendar entry, and "highlight" like a lamp.
 *
 * So: split the name, match the halves separately, order the table so the
 * specific beats the general, and put word boundaries on the short words that
 * hide inside longer ones. Either half matching is enough — the server is the
 * better signal when a name gives one, but plenty of them don't.
 */
type Rule = {
  /** Matched against the server segment, if there is one. */
  server?: RegExp
  /** Matched against the tool segment, or the whole name for a built-in. */
  tool?: RegExp
  lines: string[]
}

const FOOTAGE = ['Assembling the footage.', 'Rendering the sequence.']

const BY_TOOL: Rule[] = [
  // Video sits above image because higgsfield and palmier both do either, so
  // the verb in the tool name is the only thing separating them — a rule on the
  // server alone would send every generate_video to "Rendering."
  { tool: /video|footage|\bclip\b|\breel\b|talking_head/, lines: FOOTAGE },
  {
    server: /higgsfield|openrouter-image|dalle|flux|midjourney/,
    tool: /image|photo|thumbnail|render|upscale|seedream/,
    lines: ['Rendering.', 'Composing it now.'],
  },
  // The editors, once the two rules that read the verb have had their turn.
  { server: /palmier|heygen|runway|descript/, lines: FOOTAGE },
  {
    server: /playwright|puppeteer|browserbase|chrome/,
    tool: /\bbrowser\b|navigate/,
    lines: ['Opening the browser.', 'Navigating.'],
  },
  {
    server: /android|\badb\b|simulator/,
    tool: /\bdevice\b|\bapk\b|\bphone\b/,
    lines: ['Reaching the device.', 'Connecting to your phone.'],
  },
  {
    server: /gmail|\bmail\b/,
    tool: /gmail|\bmail\b|email|inbox/,
    lines: ['Checking your mail.', 'Reading the inbox.'],
  },
  // Calendar keys off "calendar" alone. "event" used to live here, which is how
  // a Mixpanel event query came out as "Checking your calendar."
  {
    tool: /calendar|\bdiary\b|\bmeeting\b/,
    lines: ['Checking your calendar.', 'Consulting the diary.'],
  },
  {
    server: /elevenlabs|openai-tts/,
    tool: /speech|\bvoice\b|\btts\b|text_to_sound/,
    lines: ['Synthesising.', 'Working on it, sir.'],
  },
  {
    server: /spotify|sonos/,
    tool: /\bplay\b|\bmusic\b|playlist|\btrack\b/,
    lines: ['Queuing it up.', 'Putting it on.'],
  },
  {
    server: /^home|homeassistant|\bhue\b|\bhass\b/,
    tool: /\blights?\b|thermostat|\bdimmer\b/,
    lines: ['Adjusting it now.', 'Seeing to it, sir.'],
  },
  {
    server: /github|linear|jira|sentry/,
    tool: /\brepo\b|repository|\bissues?\b|pull_request|\bcommit\b/,
    lines: ['Checking the repository.', 'Consulting the tracker.'],
  },
  // Also where the anonymously named analytics servers land — theirs are bare
  // UUIDs, so only the tool half says anything: Get-Report, Get-Events,
  // Run-Query. "report" is safe from the repository rule above because that one
  // is bounded.
  {
    server: /mixpanel|clarity|posthog|amplitude/,
    tool: /analytic|\bmetrics?\b|\breports?\b|\bevents?\b|cohort|funnel|dashboard|\bquery\b/,
    lines: ['Running the query.', 'Pulling the figures.'],
  },
  {
    server: /\bexa\b|serper|serpapi|perplexity|tavily|brave/,
    tool: /search|\bweb\b|\bfetch\b|crawl|research/,
    lines: ['Searching.', 'Consulting the record.'],
  },
]

const pickers = BY_TOOL.map((r) => ({ ...r, pick: makePicker(r.lines) }))

/**
 * `mcp__<server>__<tool>`, split on the first separator so tool names keep
 * their own underscores (`browser_click`, `text_to_speech`). A built-in like
 * WebSearch or Bash has no server half.
 *
 * The second form matters more than it looks: the bridge client prettifies
 * names for the HUD badge before handing them on, so what actually arrives
 * here is `higgsfield · generate image`. Parsing only the raw form meant every
 * rule below silently missed and every tool got the generic line.
 */
function split(toolName: string): { server: string; tool: string } {
  const raw = /^mcp__(.+?)__(.+)$/.exec(toolName)
  if (raw) return { server: raw[1].toLowerCase(), tool: raw[2].toLowerCase() }

  const pretty = toolName.split(' · ')
  if (pretty.length === 2) {
    return { server: pretty[0].toLowerCase(), tool: pretty[1].toLowerCase() }
  }

  return { server: '', tool: toolName.toLowerCase() }
}

/** A phrase suited to the tool that just fired. */
export function forTool(toolName: string): string {
  const { server, tool } = split(toolName)
  for (const r of pickers) {
    const hit =
      (r.server !== undefined && server !== '' && r.server.test(server)) ||
      (r.tool !== undefined && r.tool.test(tool))
    if (hit) return r.pick()
  }
  // Read, Bash, Grep and anything unrecognised: better a neutral line than a
  // confident wrong one.
  return working()
}



================================================
FILE: src/lib/hands.ts
================================================
import { FilesetResolver, HandLandmarker } from '@mediapipe/tasks-vision'
import { OneEuroPoint } from './oneEuro'
import { holdCamera, releaseCamera } from './camera'

/**
 * Hands.
 *
 * Your hand appears on screen as a skeleton — every joint, every finger — and
 * the tip of your index finger is the cursor. Pinch thumb to finger to press.
 *
 * Drawing the whole hand rather than a floating dot is not decoration. You
 * cannot see your own hand against the screen, so with only a dot you are
 * aiming something whose orientation and shape you have to infer. With the
 * skeleton you can see the pinch closing before it fires, see which finger the
 * cursor is riding on, and see immediately when tracking has lost you rather
 * than wondering why nothing responds.
 *
 * The architectural decision is that nothing here knows what a blade is. No
 * hit-testing of blades, no calls to close or move them, no knowledge of the
 * header you drag by. It turns a hand into a position and a press and
 * dispatches ordinary PointerEvents there — so every interaction the mouse
 * already has works with a hand for free, and anything added later works
 * without being taught that hands exist.
 *
 * The camera is off until you ask for it, says so on screen the whole time it
 * is on, and nothing leaves the machine: the model runs locally on the GPU and
 * frames are read and discarded.
 */

/**
 * Served from our own origin, copied out of node_modules by scripts/start.mjs.
 *
 * Not a CDN, for two reasons that both bite. The runtime arrives as a script
 * and the page's CSP names no CDN in `script-src` — so a CDN path is simply
 * blocked, and the symptom is gesture control that never starts with nothing
 * obviously wrong. And a CDN import is a live supply-chain dependency:
 * executable code, re-resolved every load, that we neither control nor can pin
 * against being changed underneath us.
 */
const WASM_BASE = '/mediapipe'

/**
 * The weights stay remote, and that is a different call from the runtime above.
 * This is data, not code: it is fetched, so `connect-src` governs it rather
 * than `script-src`, and nothing in it executes. The browser caches it after
 * first use, exactly as the neural voice model is handled.
 */
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'

/* ------------------------------------------------------------------ anatomy */

export const WRIST = 0
const THUMB_MCP = 2
export const THUMB_TIP = 4
const INDEX_PIP = 6
export const INDEX_TIP = 8
const MIDDLE_MCP = 9
const MIDDLE_PIP = 10
const MIDDLE_TIP = 12
const RING_PIP = 14
const RING_TIP = 16
const PINKY_PIP = 18
const PINKY_TIP = 20

/**
 * The skeleton, as pairs of landmark indices.
 *
 * Written out rather than taken from HandLandmarker.HAND_CONNECTIONS so the
 * renderer does not depend on a static that the library is free to reshape, and
 * so the palm arch below reads as a deliberate choice.
 */
export const BONES: readonly [number, number][] = [
  // thumb
  [0, 1], [1, 2], [2, 3], [3, 4],
  // index
  [0, 5], [5, 6], [6, 7], [7, 8],
  // middle
  [9, 10], [10, 11], [11, 12],
  // ring
  [13, 14], [14, 15], [15, 16],
  // pinky
  [0, 17], [17, 18], [18, 19], [19, 20],
  // the arch across the knuckles, which is what makes it read as a hand
  // rather than as five separate sticks
  [5, 9], [9, 13], [13, 17],
]

export const TIPS = [THUMB_TIP, INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]

/* -------------------------------------------------------------------- tuning */

/**
 * 1€ filter constants, tuned by the published method: beta at zero, drop
 * minCutoff until a resting hand stops shivering, then raise beta until a fast
 * movement stops trailing.
 *
 * The cursor is filtered harder than the skeleton. Aiming is a precision task
 * and benefits from every bit of steadiness; the skeleton is a picture of your
 * hand and only has to look alive, so it is allowed to be looser and more
 * responsive. Filtering both identically made the drawing feel dead.
 */
const CURSOR_MIN_CUTOFF = 1.1
const CURSOR_BETA = 0.012
const SKELETON_MIN_CUTOFF = 2.4
const SKELETON_BETA = 0.02

/**
 * Pinch thresholds, as a fraction of hand span rather than an absolute.
 *
 * The raw gap between two fingertips is meaningless alone: it halves when you
 * lean back and doubles when you lean in, so a fixed threshold means the
 * interface only works at one distance from the camera. Dividing by the span
 * from wrist to middle knuckle — a length that shrinks with the same
 * perspective — makes it a property of the hand's shape rather than its
 * distance, which is what a pinch actually is.
 *
 * Two thresholds, not one: it takes a tighter pinch to start a press than to
 * keep one, so the press cannot flicker on the boundary.
 */
const PINCH_ON = 0.40
const PINCH_OFF = 0.60

/** A finger counts as extended when its tip is this much further from the
 *  wrist than its middle joint. Ratio rather than a y-comparison, so it still
 *  works with your hand rotated or upside down. */
const EXTEND_RATIO = 1.12

/**
 * A gesture must hold for this long before it counts.
 *
 * Fingers pass through other shapes on the way to the one you meant — a fist
 * becomes a point by way of several ambiguous frames — and acting on those
 * intermediate readings is what makes gesture interfaces feel possessed.
 */
const GESTURE_HOLD_MS = 200

/**
 * A pinch has to survive this long before it presses.
 *
 * Pinch used to be exempt from any hold at all, on the reasoning that a press
 * is the one gesture where latency is felt. True, but it made every transition
 * between poses a hazard: going from a framing L to a point, or from a fist to
 * an open hand, takes the fingers through arrangements that momentarily read as
 * a pinch. Each of those fired a press — grabbing a blade you were not touching
 * and dropping it somewhere you did not choose.
 *
 * Seventy milliseconds is four frames. It is comfortably below the threshold at
 * which a press feels delayed, and comfortably above the one or two frames a
 * hand spends passing through a shape on its way to another one.
 */
const PINCH_CONFIRM_MS = 70

/**
 * After the finger pose changes, presses are ignored for this long.
 *
 * The confirm window above catches a pinch that flickers. This catches the
 * other half of the problem: a pose that genuinely settles into something
 * pinch-shaped for a moment while the hand is still rearranging itself. Both
 * are needed, because they fail in opposite directions.
 */
const POSE_SETTLE_MS = 220

/** Below this many pixels of travel, a press was a click rather than a drag. */
const CLICK_SLOP = 20

/**
 * How far back a press aims.
 *
 * A pinch takes about this long from "hand open, pointing at the thing" to
 * "fingers touching", and the fingertip travels several centimetres over that
 * time — so the position at the instant the press fires is not the position you
 * aimed from. The trail below keeps a short history and the press hit-tests
 * where the cursor was this long ago.
 */
const AIM_LAG_MS = 190
/** Nothing older than this is kept; two frames' worth of slack over the lag. */
const TRAIL_MS = 500

export type Gesture = 'point' | 'pinch' | 'frame' | 'open' | 'fist' | 'peace' | 'none'
export type Side = 'left' | 'right'

/**
 * Whether MediaPipe's handedness label needs inverting.
 *
 * False, because that is what the screen actually showed. The older Hands docs
 * note that handedness assumes a mirrored selfie image and should be swapped if
 * your input is not mirrored — we feed the raw camera frame, so a swap looked
 * right on paper and named every hand backwards in practice. This build of the
 * Tasks API already reports the real hand.
 *
 * A constant rather than a hardcoded expression so that a different build, or a
 * genuinely pre-mirrored input, is a one-word change.
 */
const SWAP_HANDEDNESS = false

/**
 * Which tracked hand a detection belongs to.
 *
 * Handedness alone is not enough to key on, and using it that way caused the
 * worst bug in this file. The classifier is confident but not stable: it
 * mislabels a hand for a frame or two fairly often, especially while the hand
 * is rotating or half out of frame. Keyed purely on the label, that single
 * frame moves the hand into the other slot — which drops the old slot, fires
 * pointercancel, and silently ends whatever was being dragged. The symptom is
 * a drag that works once and then refuses to start again.
 *
 * So identity comes from continuity first: a detection belongs to whichever
 * tracked hand was nearest last frame. Your hand cannot teleport across the
 * screen between frames, but its label can flip, so position is the more
 * trustworthy signal by a wide margin. Handedness decides only where a hand
 * that is genuinely new goes.
 */
const MAX_JUMP_FRACTION = 0.28

function slotFor(
  side: Side,
  wrist: { x: number; y: number },
  taken: Set<number>,
  reach: number,
): number {
  let best = -1
  let bestDist = Infinity
  for (const h of hands) {
    if (taken.has(h.id) || !h.points?.[WRIST]) continue
    const d = Math.hypot(h.points[WRIST].x - wrist.x, h.points[WRIST].y - wrist.y)
    if (d < bestDist) {
      bestDist = d
      best = h.id
    }
  }
  if (best !== -1 && bestDist < reach * MAX_JUMP_FRACTION) return best

  // Genuinely new. Prefer the slot its handedness suggests.
  const want = side === 'right' ? 1 : 0
  if (!taken.has(want)) return want
  return want === 1 ? 0 : 1
}

/**
 * A running vote on which hand each slot is.
 *
 * The label is used for display and for the thumb geometry, so a single bad
 * frame renaming "LEFT" to "RIGHT" under the user's wrist is visible and
 * looks broken even when nothing else is wrong. A vote that decays makes the
 * label settle within a few frames and then stay put.
 */
const sideVote = new Map<number, number>()

function votedSide(id: number, saw: Side): Side {
  const prev = sideVote.get(id) ?? 0
  // Clamped so a long run of one label cannot make the other take a second to
  // win once the hand genuinely changes.
  const next = Math.max(-6, Math.min(6, prev + (saw === 'right' ? 1 : -1)))
  sideVote.set(id, next)
  return next >= 0 ? 'right' : 'left'
}

export type Hand = {
  /** Stable across frames: 0 is your left hand, 1 your right. See `slotFor`. */
  id: number
  /** Every joint, in viewport pixels, smoothed and mirrored. */
  points: { x: number; y: number }[]
  /** Cursor position — your index fingertip. */
  x: number
  y: number
  /** Where the cursor was before the fingers began closing, which is what a
   *  press is aimed at. See the note where it is set. */
  aimX: number
  aimY: number
  pinched: boolean
  /** 0..1, how closed the pinch is. Drives the reticle's tightening ring. */
  closeness: number
  gesture: Gesture
  fingers: { thumb: boolean; index: boolean; middle: boolean; ring: boolean; pinky: boolean }
  handedness: Side
  /** Rough hand size in pixels, so the renderer can scale line weight to it. */
  span: number
}

/**
 * Live hands, mutated in place.
 *
 * Deliberately not React state. This updates at camera rate and is consumed by
 * a canvas that redraws itself; routing it through the store would re-render
 * the entire HUD sixty times a second to move some lines. Same reasoning as the
 * scene's Drive object.
 */
export const hands: Hand[] = []

export const diag = {
  enabled: false,
  loading: false,
  ready: false,
  count: 0,
  fps: 0,
  gesture: '' as string,
  lastError: '',
}

if (typeof window !== 'undefined') {
  ;(window as unknown as Record<string, unknown>).__hands = diag
}

let landmarker: HandLandmarker | null = null
let video: HTMLVideoElement | null = null
let running = false
/** Bumped on every enable, so a loop from a previous session stops itself. */
let generation = 0
let frames = 0
let fpsAt = 0
/** detectForVideo rejects a timestamp that does not advance, and performance.now()
 *  restarts its relationship with the model on every enable. Keep our own. */
let stamp = 0

/* ------------------------------------------------------------------ filters */

type Filters = {
  cursor: OneEuroPoint
  joints: OneEuroPoint[]
}

const filters = new Map<number, Filters>()

/** Recent cursor positions per hand, so a press can aim from before the pinch. */
const trails = new Map<number, { x: number; y: number; at: number }[]>()
/** When the fingers first closed, per hand — see PINCH_CONFIRM_MS. */
const pinchSince = new Map<number, number>()
/** When the finger pose last changed, per hand — see POSE_SETTLE_MS. */
const poseChangedAt = new Map<number, number>()

function filtersFor(id: number): Filters {
  let f = filters.get(id)
  if (!f) {
    f = {
      cursor: new OneEuroPoint(CURSOR_MIN_CUTOFF, CURSOR_BETA),
      joints: Array.from({ length: 21 }, () => new OneEuroPoint(SKELETON_MIN_CUTOFF, SKELETON_BETA)),
    }
    filters.set(id, f)
  }
  return f
}

/* ---------------------------------------------------------------- synthetics */

/**
 * setPointerCapture, made safe for pointers that do not exist.
 *
 * A synthetic PointerEvent carries a pointerId the browser has never issued, so
 * any element that calls setPointerCapture with it throws NotFoundError and the
 * interaction dies at the first move. That call is made by framer-motion's drag
 * and by our own resize grip — both of which we very much want a hand to be
 * able to use — and neither is somewhere we can add a try/catch.
 *
 * Capture is an optimisation, not a requirement: it exists so a drag keeps
 * receiving events after the cursor leaves the element. Our events are aimed by
 * hit-testing every frame and routed to the element that took the press, so
 * they land correctly whether or not capture was granted.
 */
let patched = false
function patchPointerCapture() {
  if (patched || typeof Element === 'undefined') return
  patched = true
  const capture = Element.prototype.setPointerCapture
  const release = Element.prototype.releasePointerCapture
  Element.prototype.setPointerCapture = function (id: number) {
    try {
      return capture.call(this, id)
    } catch {
      /* a synthetic pointer; hit-testing covers what capture would have */
    }
  }
  Element.prototype.releasePointerCapture = function (id: number) {
    try {
      return release.call(this, id)
    } catch {
      /* as above */
    }
  }
}

type Press = {
  /** What took the press, so the release and any click agree on their target. */
  captured: Element | null
  wasPinched: boolean
  /** Where the press began — for telling a click from a drag. */
  downX: number
  downY: number
}

const presses = new Map<number, Press>()

function fire(
  el: Element | null,
  type: string,
  h: Hand,
  pressed: boolean,
  /** Defaults to the live cursor; the press passes its latched aim point. */
  at?: { x: number; y: number },
) {
  if (!el) return
  const px = at?.x ?? h.x
  const py = at?.y ?? h.y
  el.dispatchEvent(
    new PointerEvent(type, {
      bubbles: true,
      cancelable: true,
      composed: true,
      clientX: px,
      clientY: py,
      // Well clear of any id the browser might issue for a real pointer.
      pointerId: 9000 + h.id,
      pointerType: 'touch',
      isPrimary: h.id === 0,
      button: 0,
      buttons: pressed ? 1 : 0,
      width: 1,
      height: 1,
      pressure: pressed ? 0.5 : 0,
    }),
  )
}

function emit(h: Hand) {
  let p = presses.get(h.id)
  if (!p) {
    p = { captured: null, wasPinched: false, downX: h.x, downY: h.y }
    presses.set(h.id, p)
  }

  const over = document.elementFromPoint(h.x, h.y)

  if (h.pinched && !p.wasPinched) {
    /**
     * Press, aimed from where the hand was before the fingers closed.
     *
     * The fingertip travels several centimetres on its way to meeting the
     * thumb — that is what a pinch is — so the position at the instant the
     * press fires is not the position you were aiming from. Hit-testing the
     * live point made a press land below whatever you had pointed at, which is
     * why grabbing a title bar worked only when you happened to pinch straight
     * down onto it.
     */
    const aim = { x: h.aimX, y: h.aimY }
    const target = document.elementFromPoint(aim.x, aim.y) ?? over
    p.captured = target
    p.downX = aim.x
    p.downY = aim.y
    fire(target, 'pointerdown', h, true, aim)
  } else if (!h.pinched && p.wasPinched) {
    const target = p.captured ?? over
    fire(target, 'pointerup', h, false)
    // Only a press that ends roughly where it began is a click. One that
    // travelled was a drag, and a drag that also clicked would close the very
    // blade it had just finished moving.
    const travelled = Math.hypot(h.x - p.downX, h.y - p.downY)
    if (target && travelled < CLICK_SLOP && target === over) {
      target.dispatchEvent(
        new MouseEvent('click', {
          bubbles: true,
          cancelable: true,
          composed: true,
          clientX: h.x,
          clientY: h.y,
        }),
      )
    }
    p.captured = null
  } else {
    // While pressed, moves go to whatever took the press, so a drag survives
    // the cursor sliding off the header it grabbed.
    fire(h.pinched ? (p.captured ?? over) : over, 'pointermove', h, h.pinched)
  }

  p.wasPinched = h.pinched
}

/** Let go of anything still held. A press that outlives its hand leaves
 *  whatever was being dragged stuck to a cursor that no longer exists. */
function releasePress(id: number, at: { x: number; y: number }) {
  const p = presses.get(id)
  if (!p?.wasPinched) return
  const ghost = { id, x: at.x, y: at.y } as Hand
  fire(p.captured, 'pointerup', ghost, false)
  fire(p.captured, 'pointercancel', ghost, false)
  p.wasPinched = false
  p.captured = null
}

/* ------------------------------------------------------------------ geometry */

const dist = (a: { x: number; y: number }, b: { x: number; y: number }) =>
  Math.hypot(a.x - b.x, a.y - b.y)

/**
 * Is this finger extended?
 *
 * Compared as distance from the wrist rather than by which landmark is higher
 * on screen. The y-comparison is the common recipe and it is wrong the moment
 * the hand is not upright: turn your hand sideways and every finger reads as
 * curled. Distance from the wrist is rotation-invariant, which is the property
 * the question actually needs.
 */
function isExtended(
  marks: { x: number; y: number }[],
  tip: number,
  pip: number,
): boolean {
  const wrist = marks[WRIST]
  return dist(marks[tip], wrist) > dist(marks[pip], wrist) * EXTEND_RATIO
}

/**
 * Only report a finger pose once it has held.
 *
 * Fingers pass through other shapes on the way to the one you meant: a fist
 * opening into a point spends several frames looking like a pinch, and a hand
 * relaxing looks briefly like every gesture in the list. Acting on those
 * intermediate readings is exactly what makes gesture interfaces feel
 * possessed, so a pose has to survive GESTURE_HOLD_MS before it is believed.
 *
 * A pinch is deliberately exempt. It already carries its own hysteresis, and
 * it is the one gesture where the delay would be felt directly — as a press
 * that lands late.
 */
const settling = new Map<number, { raw: Gesture; since: number; held: Gesture }>()

function stableGesture(id: number, raw: Gesture, now: number): Gesture {
  if (raw === 'pinch') {
    settling.set(id, { raw, since: now, held: raw })
    return raw
  }
  const s = settling.get(id)
  if (!s || s.raw !== raw) {
    settling.set(id, { raw, since: now, held: s?.held === 'pinch' ? 'none' : (s?.held ?? 'none') })
    return settling.get(id)!.held
  }
  if (now - s.since >= GESTURE_HOLD_MS) s.held = raw
  return s.held
}

function classify(
  fingers: Hand['fingers'],
  pinched: boolean,
): Gesture {
  if (pinched) return 'pinch'
  const { thumb, index, middle, ring, pinky } = fingers
  const up = [thumb, index, middle, ring, pinky].filter(Boolean).length
  if (index && middle && !ring && !pinky) return 'peace'
  /**
   * The framing pose — index up, thumb out, the rest curled. The corner of a
   * rectangle, the shape people already make when they mime framing a shot.
   *
   * Tested before `point`, and it has to be: a framing hand also has exactly
   * one finger extended, so the point rule would swallow it. The thumb is the
   * whole difference between "I am aiming at that" and "I am sizing this".
   */
  if (thumb && index && !middle && !ring && !pinky) return 'frame'
  if (index && !middle && !ring && !pinky) return 'point'
  if (up >= 4) return 'open'
  if (up === 0) return 'fist'
  return 'none'
}

/* -------------------------------------------------------------------- camera */

async function ensureModel() {
  if (landmarker) return landmarker
  diag.loading = true
  try {
    const vision = await FilesetResolver.forVisionTasks(WASM_BASE)
    landmarker = await HandLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: 'GPU' },
      runningMode: 'VIDEO',
      numHands: 2,
      minHandDetectionConfidence: 0.5,
      minHandPresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
    })
    diag.ready = true
    return landmarker
  } catch (err) {
    // A machine with no working GPU delegate should still get hands rather than
    // an error — the CPU path is slower but perfectly usable at this frame size.
    diag.lastError = `GPU delegate failed (${(err as Error)?.message ?? err}); retrying on CPU`
    const vision = await FilesetResolver.forVisionTasks(WASM_BASE)
    landmarker = await HandLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: 'CPU' },
      runningMode: 'VIDEO',
      numHands: 2,
    })
    diag.ready = true
    return landmarker
  } finally {
    diag.loading = false
  }
}

function dropHand(i: number) {
  const at = hands.findIndex((h) => h.id === i)
  if (at === -1) return
  releasePress(i, hands[at])
  hands.splice(at, 1)
  filters.get(i)?.cursor.reset()
  filters.get(i)?.joints.forEach((f) => f.reset())
  settling.delete(i)
  sideVote.delete(i)
  trails.delete(i)
  pinchSince.delete(i)
  poseChangedAt.delete(i)
}

/**
 * The tracking loop.
 *
 * Driven by requestVideoFrameCallback where it exists: rAF runs on the
 * display's clock and will happily hand the same camera frame to the model
 * several times, burning GPU on work whose answer cannot have changed. Falls
 * back to rAF on browsers that lack it, where the only cost is some wasted
 * inference.
 */
function loop(mine: number) {
  if (!running || mine !== generation || !video || !landmarker) return

  const now = performance.now()
  // Strictly increasing, and independent of performance.now(): the model
  // rejects a timestamp that does not advance, and enable/disable cycles would
  // otherwise hand it the same clock twice.
  stamp += 1

  let result
  try {
    result = landmarker.detectForVideo(video, stamp)
  } catch (err) {
    diag.lastError = String((err as Error)?.message ?? err)
    result = null
  }

  const w = window.innerWidth
  const h = window.innerHeight
  const found = result?.landmarks ?? []
  const labels = result?.handedness ?? []
  diag.count = found.length
  const at = now / 1000

  const seen = new Set<number>()

  for (let k = 0; k < found.length && k < 2; k++) {
    const marks = found[k]
    if (!marks || marks.length < 21) continue

    /**
     * Which hand this is.
     *
     * This was inverted, and the inversion was reasoned rather than observed —
     * from the note in MediaPipe's older Hands docs saying handedness is
     * determined assuming a mirrored selfie image, and to swap it if your input
     * is not mirrored. We feed the raw camera frame, so on paper a swap was
     * correct. On this build of the Tasks API it is not: the label already
     * describes the actual hand, and swapping it named every hand wrongly.
     *
     * Taken at face value now, because that is what the screen showed. Kept as
     * one named constant rather than folded into the expression so that if it
     * ever needs flipping again — a different build, a genuinely mirrored
     * input — it is one line and one word, not an archaeology exercise.
     */
    const raw = labels[k]?.[0]?.categoryName ?? ''
    const named: Side = raw === 'Right' ? 'right' : 'left'
    const side: Side = SWAP_HANDEDNESS ? (named === 'right' ? 'left' : 'right') : named

    /**
     * Identity has to come from the hand, not from its position in the array.
     *
     * MediaPipe makes no promise about ordering between frames, so keying on
     * the array index means the two hands can silently swap — cursors trade
     * places, a drag in progress jumps to the other hand, and the filters that
     * smooth each hand start smoothing the other one. Keying on handedness
     * makes your left hand slot 0 for as long as it is your left hand.
     */
    const wristPx = { x: (1 - marks[WRIST].x) * w, y: marks[WRIST].y * h }
    const reach = Math.hypot(w, h)
    const i = slotFor(side, wristPx, seen, reach)
    seen.add(i)

    const f = filtersFor(i)

    // Mirrored, because the camera faces you: moving your hand right should
    // move the cursor right, not left.
    const points = marks.map((m, j) =>
      f.joints[j].filter((1 - m.x) * w, m.y * h, at),
    )

    const span = dist(points[WRIST], points[MIDDLE_MCP]) || 1
    const gap = dist(points[THUMB_TIP], points[INDEX_TIP]) / span

    let hand = hands.find((q) => q.id === i)
    if (!hand) {
      hand = {
        id: i, points,
        x: points[INDEX_TIP].x, y: points[INDEX_TIP].y,
        aimX: points[INDEX_TIP].x, aimY: points[INDEX_TIP].y,
        pinched: false, closeness: 0, gesture: 'none',
        fingers: { thumb: false, index: false, middle: false, ring: false, pinky: false },
        handedness: side, span,  // replaced by the vote below on the same frame
      }
      hands.push(hand)
    }
    hand.points = points
    hand.span = span

    /**
     * Hysteresis, then confirmation, then a settling window.
     *
     * Three filters rather than one because they catch different things. The
     * hysteresis stops a held pinch flickering on the boundary. The
     * confirmation stops a pinch that lasts a frame or two on the way between
     * poses. The settling window stops one that arrives while the hand is still
     * rearranging after a deliberate change of gesture. A press has to get past
     * all three, and an intentional pinch does so without noticing they exist.
     */
    const wantsPinch = hand.pinched ? gap < PINCH_OFF : gap < PINCH_ON
    if (wantsPinch && !hand.pinched) {
      pinchSince.set(i, pinchSince.get(i) ?? now)
    } else if (!wantsPinch) {
      pinchSince.delete(i)
    }
    const held = pinchSince.get(i)
    const settledLongEnough = now - (poseChangedAt.get(i) ?? 0) > POSE_SETTLE_MS
    const pinched = hand.pinched
      ? wantsPinch
      : wantsPinch && held !== undefined && now - held >= PINCH_CONFIRM_MS && settledLongEnough
    hand.closeness = Math.max(0, Math.min(1, 1 - (gap - PINCH_ON) / (PINCH_OFF - PINCH_ON)))

    /**
     * Where the cursor sits: the index fingertip, and nothing else.
     *
     * It used to blend toward the midpoint between thumb and finger as the
     * pinch closed, on the theory that the midpoint is what you are "really"
     * aiming when you pinch. That was wrong, and wrong in the most annoying
     * possible way: the cursor slid away from the target during the act of
     * pressing it, so a press aimed at a title bar landed a centimetre below —
     * sometimes on the blade, sometimes on nothing. It is a pointer that moves
     * while you click, which no pointer may do.
     */
    const tip = points[INDEX_TIP]
    const aimed = f.cursor.filter(tip.x, tip.y, at)
    hand.x = aimed.x
    hand.y = aimed.y

    /**
     * What the press is aimed at: where the cursor was a moment ago.
     *
     * This used to latch the position only while `closeness < 0.35`, which
     * sounded like "while the hand is open" and is not. Closeness is measured
     * against the pinch thresholds, so that condition demanded thumb and finger
     * more than half a hand-span apart — further than anyone holds a hand they
     * are pointing with. The aim point therefore froze at wherever the hand was
     * FIRST seen and never moved again, so every pinch pressed at a stale point
     * somewhere across the screen. Nothing could be focused, grabbed or closed.
     *
     * A trail has no such cliff: it always records, and the press simply reads
     * back AIM_LAG_MS, which is the distance a fingertip covers on its way to
     * meeting the thumb.
     */
    const trail = trails.get(i) ?? []
    trail.push({ x: aimed.x, y: aimed.y, at: now })
    while (trail.length > 1 && now - trail[0].at > TRAIL_MS) trail.shift()
    trails.set(i, trail)

    if (!pinched) {
      const want = now - AIM_LAG_MS
      // The newest sample that is still old enough; the oldest we have if the
      // hand has only just appeared.
      let pick = trail[0]
      for (const p of trail) if (p.at <= want) pick = p
      hand.aimX = pick.x
      hand.aimY = pick.y
    }
    hand.pinched = pinched

    hand.fingers = {
      // The thumb never straightens the way the fingers do, so it is measured
      // against its own base joint rather than by the same ratio.
      thumb: dist(points[THUMB_TIP], points[WRIST]) > dist(points[THUMB_MCP], points[WRIST]) * 1.35
        || dist(points[THUMB_TIP], points[INDEX_PIP]) > span * 1.1,
      index: isExtended(points, INDEX_TIP, INDEX_PIP),
      middle: isExtended(points, MIDDLE_TIP, MIDDLE_PIP),
      ring: isExtended(points, RING_TIP, RING_PIP),
      pinky: isExtended(points, PINKY_TIP, PINKY_PIP),
    }
    const wasGesture = hand.gesture
    hand.gesture = stableGesture(i, classify(hand.fingers, pinched), now)
    // A change of pose starts the settling window. Pinch is not counted: it is
    // the thing being protected, not a transition to recover from.
    if (hand.gesture !== wasGesture && hand.gesture !== 'pinch' && wasGesture !== 'pinch') {
      poseChangedAt.set(i, now)
    }
    hand.handedness = votedSide(i, side)

    emit(hand)
  }

  // Anything not seen this frame has left the picture.
  for (const id of [0, 1]) if (!seen.has(id)) dropHand(id)

  diag.gesture = hands
    .map((q) => `${q.handedness === 'right' ? 'R' : 'L'}:${q.gesture}`)
    .join(' + ')

  frames++
  if (now - fpsAt > 1000) {
    diag.fps = Math.round((frames * 1000) / (now - fpsAt))
    frames = 0
    fpsAt = now
  }

  schedule(mine)
}

function schedule(mine: number) {
  if (!video) return
  if (typeof video.requestVideoFrameCallback === 'function') {
    video.requestVideoFrameCallback(() => loop(mine))
  } else {
    requestAnimationFrame(() => loop(mine))
  }
}

/** Turn the camera on and start tracking. Safe to call twice. */
export async function enableHands(): Promise<void> {
  if (running) return
  patchPointerCapture()
  const mine = ++generation
  try {
    /**
     * One shared camera, refcounted — see camera.ts.
     *
     * This used to open its own stream. A second getUserMedia makes Chrome drop
     * the first, so hand tracking and the camera blade could not both exist:
     * whichever started last blinded the other, and the symptom appeared in the
     * feature that had done nothing wrong.
     */
    video = await holdCamera()
    await ensureModel()

    running = true
    diag.enabled = true
    fpsAt = performance.now()
    schedule(mine)
  } catch (err) {
    diag.lastError = String((err as Error)?.message ?? err)
    disableHands()
    throw err
  }
}

/** Camera off, tracking stopped, anything held released. */
export function disableHands(): void {
  running = false
  generation++
  diag.enabled = false
  diag.count = 0
  diag.fps = 0
  diag.gesture = ''
  for (const h of hands) releasePress(h.id, h)
  hands.length = 0
  presses.clear()
  filters.clear()
  settling.clear()
  sideVote.clear()
  trails.clear()
  pinchSince.clear()
  poseChangedAt.clear()
  // Give the hold back rather than tearing the stream down: the camera blade
  // may still be showing it, and stopping the tracks would blank it.
  if (video) {
    video = null
    releaseCamera()
  }
}

/**
 * Both hands framing, and how big the box between them is.
 *
 * The gesture is the one people already make to mime a rectangle: index up,
 * thumb out, two corners held apart. Pulling them apart makes the box bigger;
 * bringing them together makes it smaller.
 *
 * Depth comes free. Moving both hands toward the camera makes everything about
 * them larger in the image, including the distance between them, so leaning in
 * grows the box and leaning back shrinks it — without a single line about z,
 * which is the noisiest number MediaPipe reports.
 *
 * The corner is measured at the crook between thumb and index rather than at
 * the index tip, because that is where the corner of the imagined rectangle
 * actually is, and it is the point that stays still while the fingers spread.
 *
 * Published as a plain distance. This file does not know what is on screen and
 * has no business deciding that a bigger box means a bigger blade.
 */
/**
 * How many hands are currently pinching.
 *
 * A single pinch is a grab. Two at once is not two grabs — it is somebody doing
 * something with both hands, and whatever that is, it is not "drag this blade
 * to two places at once". Consumers use this to stand down rather than fight
 * each other for the same object.
 */
export function pinchCount(): number {
  return hands.filter((h) => h.pinched).length
}

export function frameSpan(): number | null {
  const framing = hands.filter((h) => h.gesture === 'frame')
  if (framing.length < 2) return null
  const [a, b] = framing
  const corner = (h: Hand) => ({
    x: (h.points[THUMB_TIP].x + h.points[INDEX_TIP].x) / 2,
    y: (h.points[THUMB_TIP].y + h.points[INDEX_TIP].y) / 2,
  })
  const ca = corner(a)
  const cb = corner(b)
  return Math.hypot(ca.x - cb.x, ca.y - cb.y)
}

/**
 * Two fingers up, moved vertically — how far, since the pose began.
 *
 * Scrolling needed its own gesture once pinch became "grab this blade". A pinch
 * cannot mean both grab and scroll, and grabbing is what people reach for
 * first: they see a thing and try to pick it up. So scrolling gets the pose
 * that is deliberate and hard to make by accident.
 *
 * Returns pixels travelled since the two fingers went up, or null when nobody
 * is holding the pose. Published as a distance rather than as a scroll for the
 * same reason as twoHandSpan — this file does not know what is on screen.
 */
let peaceFrom: { id: number; y: number } | null = null

export function peaceScroll(): number | null {
  const hand = hands.find((h) => h.gesture === 'peace')
  if (!hand) {
    peaceFrom = null
    return null
  }
  if (!peaceFrom || peaceFrom.id !== hand.id) {
    peaceFrom = { id: hand.id, y: hand.y }
    return 0
  }
  return hand.y - peaceFrom.y
}

export const handsRunning = () => running



================================================
FILE: src/lib/kokoro.ts
================================================
/**
 * Neural speech, entirely in the browser.
 *
 * `speechSynthesis` is limited to whatever voices the operating system ships,
 * and on macOS the British male option is Daniel — a compact concatenative
 * voice from over a decade ago. It is the honest ceiling of the built-in API
 * and it sounds like a satnav.
 *
 * Kokoro is an 82M-parameter TTS model that runs on WebGPU via ONNX. No cloud,
 * no API key, nothing leaves the machine — but it sounds like a person. It
 * carries four British male voices, which is what this project actually wants.
 *
 * The cost is a one-time ~86MB model download, cached by the browser
 * afterwards. It's fetched during the boot sequence so the first "Hey Jarvis"
 * isn't waiting on it, and anything that goes wrong falls back to Daniel.
 */

import { KOKORO_VOICE } from '../config'

type Kokoro = {
  generate: (
    text: string,
    opts: { voice: string; speed?: number },
  ) => Promise<{ toBlob: () => Blob }>
}

let model: Kokoro | null = null
let loading: Promise<Kokoro | null> | null = null
let failed = false

/** 0..1 while the model downloads, for the boot readout. */
let progress = 0
export const loadProgress = () => progress
export const isReady = () => model !== null
export const isUnavailable = () => failed

/** Exposed for diagnosis — the console warning alone is easy to miss. */
export let lastError = ''

/**
 * British male voices, in the order they suit the character. George is the
 * closest to a measured RP baritone; Fable is warmer, Lewis lower, Daniel
 * brighter.
 */
export const VOICES = ['bm_george', 'bm_fable', 'bm_lewis', 'bm_daniel'] as const

/**
 * A voice id the model doesn't carry throws inside generate(), once per
 * sentence, for the life of the page — and a typo in an env var is the likeliest
 * way to get there. Check it once at module load and fall back audibly in the
 * console instead.
 */
function resolveVoice(): string {
  if ((VOICES as readonly string[]).includes(KOKORO_VOICE)) return KOKORO_VOICE
  console.warn(
    `[jarvis] VITE_KOKORO_VOICE="${KOKORO_VOICE}" is not one of ${VOICES.join(', ')} — using ${VOICES[0]}.`,
  )
  return VOICES[0]
}

const voice = resolveVoice()

/**
 * Generation failures latch after this many in a row. One is worth retrying —
 * a WebGPU device can be lost and recovered — but a run of them means the
 * engine is not going to work on this machine, and it is better to drop to the
 * system voice for good than to alternate between the two mid-conversation.
 */
const MAX_FAILURES = 3
let failures = 0

export async function load(): Promise<Kokoro | null> {
  if (model) return model
  if (failed) return null
  if (loading) return loading

  loading = (async () => {
    try {
      const { KokoroTTS } = await import('kokoro-js')
      const tts = await KokoroTTS.from_pretrained(
        'onnx-community/Kokoro-82M-v1.0-ONNX',
        {
          // q8 is about 86MB against fp32's 330MB, and the difference is
          // inaudible through laptop speakers. WebGPU keeps generation ahead
          // of playback; without it this would be too slow to converse with.
          dtype: 'q8',
          device: 'webgpu',
          // The callback is a union across several event shapes; only the
          // download-progress one carries a percentage.
          progress_callback: (p: unknown) => {
            const pct = (p as { progress?: number })?.progress
            if (typeof pct === 'number') progress = pct / 100
          },
        },
      )
      progress = 1
      model = tts as unknown as Kokoro
      return model
    } catch (err) {
      console.warn('[jarvis] kokoro unavailable, using the system voice:', err)
      lastError = String((err as Error)?.message ?? err)
      failed = true
      return null
    } finally {
      loading = null
    }
  })()

  return loading
}

/** Synthesise one sentence. Returns null if the model isn't usable. */
export async function speak(text: string): Promise<string | null> {
  const tts = await load()
  if (!tts) return null
  try {
    const audio = await tts.generate(text, {
      voice,
      // Slightly under natural pace — the character is never hurried, and the
      // steadiness is most of the characterisation.
      speed: 0.95,
    })
    failures = 0
    return URL.createObjectURL(audio.toBlob())
  } catch (err) {
    // Surfaced rather than swallowed: a silent null here just looks like the
    // voice quietly reverting to the system one with no explanation.
    console.error('[jarvis] kokoro generation failed:', err)
    lastError = String((err as Error)?.message ?? err)
    failures++
    if (failures >= MAX_FAILURES) {
      // Nothing else sets this on the generation path, so without it tts.ts
      // keeps routing every sentence here and every sentence keeps throwing.
      failed = true
      console.warn(
        `[jarvis] kokoro failed ${failures} times running — the system voice from here on.`,
      )
    }
    return null
  }
}

/** Voice ids this build of the model actually carries. */
export async function availableVoices(): Promise<string[]> {
  const tts = (await load()) as unknown as { voices?: Record<string, unknown> } | null
  return tts?.voices ? Object.keys(tts.voices) : []
}



================================================
FILE: src/lib/music.ts
================================================
/**
 * Score.
 *
 * Three cues, all local files under public/audio/:
 *   boot-music — the JARVIS start-up sound, once, as the reactor comes up
 *   ambient    — the opening music, once, alongside it
 *   work       — an industrial cue that loops while a tool is running
 *
 * Only `work` repeats. The other two belong to the power-up and are over when
 * it is: an interface that keeps playing music at you for as long as it is open
 * is one you end up muting, and a muted assistant loses the sounds that
 * actually carry meaning — the wake tone, the tool tick, the completion chime.
 *
 * All of it is Kevin MacLeod (incompetech.com), CC BY 4.0 — free to use with
 * attribution and safe on a monetised channel, unlike the actual film score,
 * which would be claimed within a day of upload.
 *
 * Everything degrades quietly: if a file is missing the cue simply doesn't
 * play, and the synthesised bed in sfx.ts covers the ambient case.
 */

type Cue = 'boot-music' | 'ambient' | 'work'

type Track = {
  el: HTMLAudioElement
  fade: number | null
}

const tracks = new Map<Cue, Track>()
/** Cues whose file failed to load. Retrying only spends another 404. */
const missing = new Set<Cue>()
/**
 * One-shot cues that have finished. They are never started again.
 *
 * This exists because of a genuinely nasty interaction. `fadeTo` starts a cue
 * whenever it is asked for a level above zero and finds the element paused —
 * which is the right rule for a bed that should be running, and completely
 * wrong for a track that has ENDED, because an ended element is also a paused
 * one. Ducking asks for ambient's level every time JARVIS stops speaking, so
 * the opening music was being resurrected from the top after every single
 * sentence. It never looped; it was raised from the dead once a turn.
 */
const finished = new Set<Cue>()
const ALL: Cue[] = ['boot-music', 'ambient', 'work']
let enabled = false

/** Resting levels. Music sits well under the voice — it is atmosphere, not a
 *  soundtrack, and JARVIS has to stay intelligible over it. */
const LEVEL: Record<Cue, number> = {
  // The boot cue is the JARVIS start-up sound itself, not background swell, so
  // it sits forward — it is meant to be heard as the reactor comes up, the way
  // the film plays it. The ambient bed underneath stays a whisper.
  'boot-music': 0.85,
  /**
   * Under the intro, not alongside it.
   *
   * This has been wrong in both directions. At 0.075 — the level it had as an
   * all-session whisper — it was inaudible beneath a start-up sound at 0.85,
   * technically playing and no different from silence. At 0.2 it was audible
   * and competing: the intro is the thing with words in it, and two pieces of
   * music at similar levels means neither is heard properly.
   *
   * 0.1 is the compromise that respects the ordering. The intro carries; the
   * track is present underneath it rather than beside it.
   */
  ambient: 0.1,
  work: 0.11,
}

/**
 * Where each cue currently wants to sit, before ducking. Kept separately from
 * the element volume so the two systems compose: a tool starting while JARVIS
 * is speaking brings the work cue in at its ducked level rather than at full,
 * and it rises the rest of the way when he stops.
 */
const want: Record<Cue, number> = { 'boot-music': 0, ambient: 0, work: 0 }

let ducked = false
/** How far the bed drops under the voice. */
const DUCK = 0.35

function track(cue: Cue): Track | null {
  if (!enabled || missing.has(cue)) return null
  let t = tracks.get(cue)
  if (!t) {
    const el = new Audio(`/audio/${cue}.mp3`)
    el.preload = 'auto'
    // Only the work cue repeats. It has to, because it covers an operation of
    // unknown length; the two power-up cues are events with an end.
    el.loop = cue === 'work'
    el.volume = 0
    // A missing file is not an error worth surfacing — the interface just
    // runs without that layer.
    el.addEventListener(
      'error',
      () => {
        tracks.delete(cue)
        missing.add(cue)
      },
      { once: true },
    )
    // A cue that has played out is over. Zeroing `want` as well as recording it
    // means every later level calculation agrees, rather than leaving a stale
    // target for something to act on.
    el.addEventListener(
      'ended',
      () => {
        finished.add(cue)
        want[cue] = 0
      },
      { once: true },
    )
    t = { el, fade: null }
    tracks.set(cue, t)
  }
  return t
}

/** Must be called from a user gesture — browsers block audio before one. */
export function enable() {
  enabled = true
  // Warm the files so the boot cue starts on time rather than after a buffer.
  ALL.forEach(track)
}

/**
 * The level a cue should actually be at right now. The boot swell is exempt
 * from ducking: it is a scripted one-shot with its own dissolve already
 * written, and pulling it down mid-flight reads as a fault rather than as
 * headroom being made.
 */
function level(cue: Cue): number {
  return ducked && cue !== 'boot-music' ? want[cue] * DUCK : want[cue]
}

function fadeTo(cue: Cue, to: number, ms: number) {
  const t = track(cue)
  if (!t) return
  if (t.fade !== null) cancelAnimationFrame(t.fade)
  const from = t.el.volume
  const start = performance.now()
  const step = () => {
    const k = Math.min(1, (performance.now() - start) / ms)
    t.el.volume = from + (to - from) * k
    if (k < 1) t.fade = requestAnimationFrame(step)
    else {
      t.fade = null
      if (to === 0) t.el.pause()
    }
  }
  // `finished` is what stops an ended one-shot being restarted by a later
  // request for its level — see the note where it is declared.
  if (to > 0 && t.el.paused && !finished.has(cue)) void t.el.play().catch(() => {})
  t.fade = requestAnimationFrame(step)
}

/** Set a cue's resting level and ramp to wherever that lands it. */
function set(cue: Cue, to: number, ms: number) {
  want[cue] = to
  fadeTo(cue, level(cue), ms)
}

/** The boot cue's own dissolve, held so stopAll can cancel it. */
let dissolve: ReturnType<typeof setTimeout> | null = null

/** The power-up swell. Plays once, then hands over to the ambient bed. */
export function playBoot() {
  const t = track('boot-music')
  if (!t) return
  t.el.currentTime = 0
  // In fast so the start-up sound lands with the first beat of the boot
  // sequence rather than easing in under it.
  set('boot-music', LEVEL['boot-music'], 120)
  /**
   * Dissolve near the end of whatever clip is actually there.
   *
   * This used to be a hardcoded fourteen seconds, measured off the clip that
   * happened to ship. Drop in a shorter one and the cue ends in silence long
   * before the fade starts; a longer one gets cut off mid-phrase. Reading the
   * duration means the boot sound is a file you can replace rather than a file
   * plus a constant somebody has to remember to change with it.
   */
  if (dissolve) clearTimeout(dissolve)
  const arm = () => {
    const secs = Number.isFinite(t.el.duration) && t.el.duration > 1 ? t.el.duration : 17
    // Start the fade far enough from the end that it is a dissolve rather than
    // a cut, and never sooner than half a second in.
    const at = Math.max(500, (secs - 2.6) * 1000)
    dissolve = setTimeout(() => {
      dissolve = null
      set('boot-music', 0, 2500)
    }, at)
  }
  if (t.el.readyState >= 1) arm()
  else t.el.addEventListener('loadedmetadata', arm, { once: true })
}

/**
 * The opening music. Once, from the top, and then it is finished.
 *
 * The four-second fade this used to have made sense for a bed that ran all
 * session — it had all the time in the world to arrive. For a cue that plays
 * once alongside the boot sequence it was spending a third of the track easing
 * in, so it is short now: present from the first beat, like the start-up sound
 * it plays under.
 *
 * Nothing stops it. The element does not loop, so it ends when the track ends.
 */
export function startAmbient() {
  const t = track('ambient')
  if (!t) return
  // From the top every time, so a second power-up in the same page sounds like
  // the first rather than resuming wherever the last one left off. Deliberately
  // clearing `finished` too: an explicit power-up is the one thing that IS
  // allowed to play it again.
  finished.delete('ambient')
  t.el.currentTime = 0
  set('ambient', LEVEL.ambient, 900)
}

export function stopAll() {
  if (dissolve) {
    clearTimeout(dissolve)
    dissolve = null
  }
  ALL.forEach((c) => {
    want[c] = 0
    // Only touch cues that exist — asking for one that was never played would
    // otherwise construct an Audio element purely in order to silence it.
    if (tracks.has(c)) fadeTo(c, 0, 600)
  })
}

/** The work cue rises while a tool runs and falls the moment it's done. */
export function working(on: boolean) {
  set('work', on ? LEVEL.work : 0, on ? 900 : 1400)
}

/** Pull the bed down while JARVIS speaks so the voice stays clear. */
export function duck(on: boolean) {
  if (ducked === on) return
  ducked = on
  // Down quickly, back up slowly: the drop has to be out of the way before the
  // first syllable, but a fast recovery is audible as a swell.
  ;(['ambient', 'work'] as Cue[]).forEach((c) => {
    if (tracks.has(c)) fadeTo(c, level(c), on ? 250 : 900)
  })
}



================================================
FILE: src/lib/oneEuro.ts
================================================
/**
 * The 1€ filter — Casiez, Roussel & Vogel, CHI 2012.
 *
 * Hand tracking has two problems that pull in opposite directions. A still hand
 * is not still: the landmarks jitter by several pixels a frame, and a cursor
 * that shivers cannot be aimed at anything small. A moving hand needs the
 * opposite treatment: any smoothing strong enough to kill that jitter also adds
 * lag, and a cursor that trails your finger feels broken in a way jitter does
 * not.
 *
 * A fixed low-pass filter — the one-line `x += (target - x) * k` — has to pick
 * one of those to be bad at. This picks neither. It estimates the speed of the
 * signal and adapts its own cutoff to it: smooth hard when the hand is nearly
 * still, barely smooth at all when it is moving fast. Jitter is a problem at
 * low speed and lag is a problem at high speed, and this is the filter that
 * knows which one it is currently facing.
 *
 * Two parameters worth understanding, because they are the entire tuning
 * surface:
 *
 *   minCutoff — the floor. Lower is smoother when still, and slower to respond.
 *               Raise it if the cursor feels sluggish; lower it if it shivers.
 *   beta      — how aggressively the cutoff opens up with speed. Raise it if
 *               fast movements lag behind the hand; lower it if fast movements
 *               feel twitchy.
 *
 * The published tuning advice is to set beta to 0, lower minCutoff until the
 * jitter at rest is acceptable, then raise beta until the lag during fast
 * movement is acceptable. That is how the defaults in hands.ts were chosen.
 */

const TAU = 2 * Math.PI

/** Smoothing factor for a given cutoff frequency and sample period. */
function alphaFor(cutoff: number, dt: number): number {
  const tau = 1 / (TAU * cutoff)
  return 1 / (1 + tau / dt)
}

class LowPass {
  private value: number | null = null

  filter(x: number, alpha: number): number {
    this.value = this.value === null ? x : alpha * x + (1 - alpha) * this.value
    return this.value
  }

  get last(): number | null {
    return this.value
  }

  reset() {
    this.value = null
  }
}

export class OneEuro {
  private x = new LowPass()
  private dx = new LowPass()
  private lastAt: number | null = null

  private minCutoff: number
  private beta: number
  /** Cutoff for the speed estimate itself, which is noisier than the signal. */
  private dCutoff: number

  // Written out rather than as constructor parameter properties: the project
  // compiles with `erasableSyntaxOnly`, which forbids any TypeScript syntax
  // that emits code rather than simply being stripped.
  constructor(minCutoff = 1.0, beta = 0.0, dCutoff = 1.0) {
    this.minCutoff = minCutoff
    this.beta = beta
    this.dCutoff = dCutoff
  }

  /** @param at timestamp in seconds. */
  filter(x: number, at: number): number {
    if (this.lastAt === null) {
      this.lastAt = at
      this.dx.filter(0, alphaFor(this.dCutoff, 1 / 60))
      return this.x.filter(x, 1)
    }

    // Guard the sample period. A tab that was backgrounded returns with a dt of
    // several seconds, which drives alpha to ~1 and lets a single stale frame
    // snap the filter to it; a dt of zero divides by nothing at all.
    const dt = Math.min(Math.max(at - this.lastAt, 1 / 240), 1 / 5)
    this.lastAt = at

    const prev = this.x.last
    const speed = prev === null ? 0 : (x - prev) / dt
    const edx = this.dx.filter(speed, alphaFor(this.dCutoff, dt))

    // The whole idea, in one line: the faster the signal is moving, the higher
    // the cutoff, and the less it is smoothed.
    const cutoff = this.minCutoff + this.beta * Math.abs(edx)
    return this.x.filter(x, alphaFor(cutoff, dt))
  }

  reset() {
    this.x.reset()
    this.dx.reset()
    this.lastAt = null
  }
}

/** A 1€ filter per axis, for filtering a point. */
export class OneEuroPoint {
  private fx: OneEuro
  private fy: OneEuro

  constructor(minCutoff: number, beta: number, dCutoff = 1.0) {
    this.fx = new OneEuro(minCutoff, beta, dCutoff)
    this.fy = new OneEuro(minCutoff, beta, dCutoff)
  }

  filter(x: number, y: number, at: number): { x: number; y: number } {
    return { x: this.fx.filter(x, at), y: this.fy.filter(y, at) }
  }

  reset() {
    this.fx.reset()
    this.fy.reset()
  }
}



================================================
FILE: src/lib/sfx.ts
================================================
/**
 * Sound design.
 *
 * Every cue is synthesised in Web Audio rather than shipped as a file, so the
 * app makes the right noises the moment you clone it — nothing to download, no
 * licence to worry about, a few hundred bytes instead of a few megabytes.
 *
 * To use real recordings instead, drop matching files into `public/audio/`
 * (boot.mp3, wake.mp3, listen.mp3, tool.mp3, done.mp3, error.mp3) and they take
 * over automatically. Pixabay's sci-fi UI and HUD packs are the usual source —
 * CC0, no attribution, safe on a monetised channel. `ambient.mp3` is not one of
 * these: the looping bed is music.ts's, and the oscillator pair at the bottom of
 * this file is only the fallback for when that file isn't there.
 */

type Cue = 'boot' | 'wake' | 'listen' | 'tool' | 'done' | 'error'

let ctx: AudioContext | null = null
let master: GainNode | null = null
const samples = new Map<Cue, AudioBuffer>()
let ambient: { source: AudioBufferSourceNode; gain: GainNode } | null = null

/** Where the master sits when JARVIS isn't speaking. */
let volume = 0.5
let ducked = false
/** How far everything this module makes drops under the voice. */
const DUCK = 0.45

function audio(): AudioContext {
  if (!ctx) {
    ctx = new AudioContext()
    master = ctx.createGain()
    master.gain.value = volume
    master.connect(ctx.destination)
  }
  return ctx
}

/**
 * Ramp a gain to a new value from wherever it actually is.
 *
 * The cancel-then-anchor dance is not optional: a Web Audio ramp interpolates
 * from the *previous scheduled event*, so a later automation point that hasn't
 * fired yet — the three-second fade-in of the bed, say — survives, and the
 * value climbs back to it the moment the new ramp lands. That is how ducking
 * during the first seconds of the bed used to undo itself.
 */
function rampTo(param: AudioParam, to: number, seconds: number) {
  if (!ctx) return
  const now = ctx.currentTime
  param.cancelScheduledValues(now)
  param.setValueAtTime(param.value, now)
  param.linearRampToValueAtTime(Math.max(0.0001, to), now + seconds)
}

/**
 * Browsers won't start audio until the user has interacted with the page, so
 * this has to be called from a click or keypress.
 */
export async function unlockAudio(): Promise<void> {
  const c = audio()
  if (c.state === 'suspended') {
    try {
      await c.resume()
    } catch {
      /**
       * Swallowed on purpose, now that a clap can start the assistant.
       *
       * resume() rejects when there has been no user gesture, and a clap is not
       * one — the browser has no idea a microphone heard anything. Letting that
       * reject would abort the whole power-up over a sound that may well play
       * fine anyway (any earlier interaction with the page unlocks it). Boot
       * either way: the worst case is a silent start, not a dead one.
       */
    }
  }
  void loadOverrides()
}

/** Pick up any real audio files the user has dropped into public/audio/. */
async function loadOverrides() {
  const cues: Cue[] = ['boot', 'wake', 'listen', 'tool', 'done', 'error']
  await Promise.all(
    cues.map(async (cue) => {
      if (samples.has(cue)) return
      try {
        const res = await fetch(`/audio/${cue}.mp3`)
        if (!res.ok) return
        const buf = await audio().decodeAudioData(await res.arrayBuffer())
        samples.set(cue, buf)
      } catch {
        /* no override — the synthesised cue is used */
      }
    }),
  )
}

export function setVolume(v: number) {
  volume = Math.max(0, Math.min(1, v))
  if (master) rampTo(master.gain, ducked ? volume * DUCK : volume, 0.05)
}

// ---------------------------------------------------------------------------
// Synthesis helpers
// ---------------------------------------------------------------------------

/** A pitched blip with an exponential decay — the basic HUD tick. */
function blip(
  freq: number,
  {
    at = 0,
    dur = 0.12,
    type = 'sine' as OscillatorType,
    gain = 0.25,
    sweepTo = 0,
  } = {},
) {
  const c = audio()
  const t = c.currentTime + at
  const osc = c.createOscillator()
  const env = c.createGain()

  osc.type = type
  osc.frequency.setValueAtTime(freq, t)
  if (sweepTo) osc.frequency.exponentialRampToValueAtTime(sweepTo, t + dur)

  // Fast attack, exponential tail — reads as electronic rather than musical.
  env.gain.setValueAtTime(0.0001, t)
  env.gain.exponentialRampToValueAtTime(gain, t + 0.008)
  env.gain.exponentialRampToValueAtTime(0.0001, t + dur)

  osc.connect(env).connect(master!)
  osc.start(t)
  osc.stop(t + dur + 0.02)
}

/** Filtered noise burst — air, whooshes, transients. */
function noise({ at = 0, dur = 0.4, gain = 0.12, from = 400, to = 6000 } = {}) {
  const c = audio()
  const t = c.currentTime + at
  const frames = Math.floor(c.sampleRate * dur)
  const buf = c.createBuffer(1, frames, c.sampleRate)
  const data = buf.getChannelData(0)
  for (let i = 0; i < frames; i++) data[i] = Math.random() * 2 - 1

  const src = c.createBufferSource()
  src.buffer = buf

  const filter = c.createBiquadFilter()
  filter.type = 'bandpass'
  filter.Q.value = 1.2
  filter.frequency.setValueAtTime(from, t)
  filter.frequency.exponentialRampToValueAtTime(to, t + dur)

  const env = c.createGain()
  env.gain.setValueAtTime(0.0001, t)
  env.gain.exponentialRampToValueAtTime(gain, t + dur * 0.25)
  env.gain.exponentialRampToValueAtTime(0.0001, t + dur)

  src.connect(filter).connect(env).connect(master!)
  src.start(t)
}

// ---------------------------------------------------------------------------

const synth: Record<Cue, () => void> = {
  /** Reactor spin-up: a rising sweep under stacked fifths. */
  boot: () => {
    noise({ dur: 2.2, gain: 0.1, from: 120, to: 5200 })
    blip(110, { dur: 2.4, type: 'sawtooth', gain: 0.1, sweepTo: 880 })
    blip(220, { at: 0.1, dur: 2.2, type: 'sine', gain: 0.09, sweepTo: 1320 })
    // The "online" confirmation — a clean rising third.
    blip(880, { at: 1.9, dur: 0.3, gain: 0.18 })
    blip(1320, { at: 2.05, dur: 0.45, gain: 0.2 })
  },

  /** Wake: two quick ascending pips. Deliberately short. */
  wake: () => {
    blip(1046, { dur: 0.09, gain: 0.22 })
    blip(1568, { at: 0.07, dur: 0.14, gain: 0.2 })
  },

  /** Listening: a single soft low pip so it doesn't fight the user's voice. */
  listen: () => blip(660, { dur: 0.1, gain: 0.14 }),

  /** A tool fired — a tiny mechanical tick. */
  tool: () => {
    blip(2200, { dur: 0.05, type: 'square', gain: 0.07 })
    noise({ dur: 0.1, gain: 0.05, from: 3000, to: 900 })
  },

  /** Turn complete: a descending pair, the inverse of wake. */
  done: () => {
    blip(1320, { dur: 0.1, gain: 0.14 })
    blip(880, { at: 0.08, dur: 0.2, gain: 0.13 })
  },

  /** Something failed — flat, slightly dissonant, not alarming. */
  error: () => {
    blip(320, { dur: 0.18, type: 'square', gain: 0.14 })
    blip(226, { at: 0.13, dur: 0.3, type: 'square', gain: 0.12 })
  },
}

export function play(cue: Cue) {
  if (!ctx || ctx.state !== 'running') return

  const sample = samples.get(cue)
  if (sample) {
    const src = ctx.createBufferSource()
    src.buffer = sample
    src.connect(master!)
    src.start()
    return
  }
  synth[cue]()
}

// ---------------------------------------------------------------------------
// Ambient bed
// ---------------------------------------------------------------------------

/** Resting level of the synthesised bed. */
const BED = 0.05

/**
 * A quiet room tone under everything. Two detuned low oscillators through a
 * lowpass — barely audible on its own, but its absence is obvious. Keeps the
 * interface feeling powered rather than paused.
 *
 * Only a fallback: when public/audio/ambient.mp3 is present music.ts owns this
 * layer, which is why nothing calls this today.
 */
export function startAmbient() {
  if (ambient || !ctx || ctx.state !== 'running') return
  const c = ctx

  const gain = c.createGain()
  gain.gain.value = 0
  gain.connect(master!)

  const frames = c.sampleRate * 4
  const buf = c.createBuffer(1, frames, c.sampleRate)
  const data = buf.getChannelData(0)
  for (let i = 0; i < frames; i++) {
    const t = i / c.sampleRate
    data[i] =
      (Math.sin(2 * Math.PI * 55 * t) * 0.5 +
        Math.sin(2 * Math.PI * 55.6 * t) * 0.5 + // slight detune = slow beating
        (Math.random() * 2 - 1) * 0.06) *
      0.5
  }

  const source = c.createBufferSource()
  source.buffer = buf
  source.loop = true

  const lp = c.createBiquadFilter()
  lp.type = 'lowpass'
  lp.frequency.value = 260

  source.connect(lp).connect(gain)
  source.start()
  ambient = { source, gain }
  rampTo(gain.gain, BED, 3)
}

export function stopAmbient() {
  if (!ambient || !ctx) return
  const { source, gain } = ambient
  ambient = null
  rampTo(gain.gain, 0, 0.6)
  // Stop the node itself once it's inaudible, or it keeps a buffer looping in
  // the graph for as long as the page is open.
  setTimeout(() => {
    source.stop()
    source.disconnect()
    gain.disconnect()
  }, 800)
}

/**
 * Duck everything this module makes while JARVIS speaks.
 *
 * This used to touch only the synthesised bed, and return early when there
 * wasn't one — which there never is, because the ambient layer in the shipped
 * configuration comes from music.ts and startAmbient() below is a fallback
 * nothing currently calls. So it was a permanent no-op. The interface cues and
 * the bed both hang off the master, so ducking there is honest either way: with
 * the bed running it ducks the bed, and without it it still keeps a tool tick
 * or a completion chime from landing on top of a word.
 */
export function duck(on: boolean) {
  if (ducked === on || !master) return
  ducked = on
  // Out of the way quickly, back slowly — a fast recovery is audible as a
  // swell, and there is usually another sentence right behind the first.
  rampTo(master.gain, on ? volume * DUCK : volume, on ? 0.12 : 0.5)
}



================================================
FILE: src/lib/tts.ts
================================================
import {
  env,
  USE_ELEVENLABS,
  BACKEND,
  TTS_ENGINE,
  KOKORO_VOICE,
  BRIDGE_HTTP_URL,
} from '../config'
import * as kokoro from './kokoro'
import { caps } from './capabilities'

/**
 * Speech output.
 *
 * The browser's own speechSynthesis is the default because it is by far the
 * fastest thing available: it runs on-device, so there is no request, no
 * generation wait and no download — speech starts on the next frame. A cloud
 * voice sounds better but costs a few hundred milliseconds per sentence, and in
 * conversation that gap is much more noticeable than the timbre.
 *
 * Either way, text is cut at sentence boundaries as it streams in and spoken a
 * sentence at a time, so JARVIS starts talking while Claude is still writing.
 *
 * The queue is an explicit array with a single pump rather than a promise
 * chain. A chain cannot be cut: cancelling mid-sentence left the chain's tail
 * unresolved forever, which wedged the whole assistant. An array can simply be
 * emptied.
 */

type Speaker = {
  /** Feed streamed text in. Complete sentences are spoken as they appear. */
  push: (delta: string) => void
  /** Speak a phrase ahead of anything still queued. Used for filler like
   *  "Working on it, sir" while a tool runs. */
  say: (text: string) => void
  /** No more text coming — flush the remainder and resolve when audio ends. */
  end: () => Promise<void>
  /** Cut it off mid-sentence (barge-in). Always settles `end()`. */
  cancel: () => void
  /** 0..1 output loudness for the visualiser. */
  level: () => number
}

// ---------------------------------------------------------------------------
// What he is saying right now
// ---------------------------------------------------------------------------

let speaking = ''
let recent = ''
let recentUntil = 0

/** Recognition lags the speakers by a few hundred milliseconds, so a sentence
 *  keeps arriving at the microphone well after it has finished playing. */
const ECHO_TAIL_MS = 1800

/**
 * Why you cannot hear him.
 *
 * Published on `window.__tts`. Speech has exactly four ways to fail silently —
 * the engine never started, the OS voice errored, every line was cancelled by
 * a barge-in, or nothing was ever queued — and from outside the page they are
 * indistinguishable. This tells them apart at a glance.
 */
export const diag = {
  engine: 'system' as 'system' | 'kokoro' | 'elevenlabs',
  /** Utterances handed to an engine — the OS voice or an audio element. */
  spoken: 0,
  /**
   * Of those, how many actually began producing sound.
   *
   * Counted for EVERY engine, which it did not used to be: this was incremented
   * only in speakNative's onstart, so on the ElevenLabs path — the good path,
   * the one a configured machine actually uses — it stayed at zero forever.
   * The diagnostics panel reads this to decide whether he is audible at all, so
   * a working cloud voice reported "no sound produced", and the T self-test
   * raised that as an error on screen. The verdict has to be about sound, not
   * about which code path produced it.
   */
  started: 0,
  /** Genuine engine failures, excluding deliberate cancels. */
  failures: 0,
  /** Last SpeechSynthesis error code, e.g. 'synthesis-failed'. */
  lastError: '',
  /** Set once the OS voice has proved unusable; the cloud voice takes over. */
  nativeBroken: false,
  /** Sentences rescued by the bridge's ElevenLabs proxy. */
  rescued: 0,
  voice: '',
  lastText: '',
}

if (typeof window !== 'undefined') {
  ;(window as unknown as Record<string, unknown>).__tts = diag
}

/**
 * Once the OS voice has failed, stop asking it.
 *
 * A broken system voice is not a transient condition — it fails identically on
 * every sentence — so retrying it per line would make the whole answer stutter
 * through the same dead path. After the first real failure everything routes to
 * the bridge's speech proxy instead, which holds an ElevenLabs key already.
 */
let nativeBroken = false

let speakingAt = 0

/** When the current sentence started, or 0 if nothing is being spoken. The
 *  voice loop uses this to refuse to interrupt him in his own first syllable. */
export function speakingSince(): number {
  return speaking ? speakingAt : 0
}

function setSpeaking(text: string) {
  if (text) {
    speaking = text
    speakingAt = Date.now()
    return
  }
  if (speaking) {
    recent = speaking
    recentUntil = Date.now() + ECHO_TAIL_MS
  }
  speaking = ''
}

/**
 * What the microphone is likely to be hearing from the speakers right now.
 *
 * The voice loop reads this to recognise itself: the mic stays open while he
 * talks, so it hears every word he says and would otherwise treat his own
 * answer as a barge-in. Includes a short tail of the previous sentence,
 * because the gap between two sentences is exactly when the echo of the first
 * one lands. See `isEcho` in voice.ts.
 */
export function speakingNow(): string {
  const tail = Date.now() < recentUntil ? recent : ''
  return `${speaking} ${tail}`.trim()
}

// ---------------------------------------------------------------------------
// Sentence boundaries
// ---------------------------------------------------------------------------

/** Sentence end, allowing a closing quote or bracket — curly ones included,
 *  since models emit typographic punctuation far more often than ASCII. */
const SENTENCE_END = /([.!?]["'')\]”’]?\s)|(\n\n)/

/** Full stops that are not sentence ends. Cutting on these puts an audible
 *  gap inside "Mr. Stark" and reads as a stutter. */
const ABBREVIATION =
  /(?:^|\s)(mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|e\.g|i\.e|approx|inc|ltd|co|no|vol|fig|dept|est|min|max|hr|hrs|a\.m|p\.m|u\.s|u\.k|no)\.$/i

/**
 * Nobody punctuates forever, but a model occasionally writes a long clause
 * with no terminator at all — and while it does, nothing is spoken. Past this
 * many characters, cut at the last word boundary and start talking.
 */
const MAX_UNSPOKEN = 220

// ---------------------------------------------------------------------------
// Voice selection
// ---------------------------------------------------------------------------

const VOICE_PREF_KEY = 'jarvis.voice'

/**
 * Rank installed voices by how close they are to the character: a British
 * male, low and level, not a novelty voice.
 *
 * The big win on macOS is the Enhanced/Premium variant of Daniel. The stock
 * "Daniel" is a compact voice from a decade ago and sounds it; the Enhanced
 * download is free (System Settings → Accessibility → Spoken Content → System
 * Voice → Manage Voices) and once installed it appears here automatically.
 */
function score(v: SpeechSynthesisVoice): number {
  const n = v.name.toLowerCase()
  let s = 0

  // The macOS British male, and the closest thing to the character available
  // without leaving the machine.
  if (n.startsWith('daniel')) s += 100
  else if (n.includes('google uk english male')) s += 85
  else if (/\b(oliver|arthur|jamie|malcolm)\b/.test(n)) s += 80
  // Newer macOS en-GB male voices — casual, but serviceable.
  else if (/\b(reed|rocko|eddy)\b/.test(n)) s += 40

  // Higher-quality variants of whatever matched above.
  if (n.includes('premium')) s += 30
  else if (n.includes('enhanced')) s += 20

  if (/en[-_]gb/i.test(v.lang)) s += 25
  else if (/^en/i.test(v.lang)) s += 5

  // Voices that clearly aren't a butler.
  if (/grandma|grandpa|bubbles|jester|bells|boing|whisper|zarvox|superstar|trinoids|wobble|bahh|organ|cellos|bad news|good news/.test(n)) {
    s -= 200
  }
  // Female-presenting names across the English sets.
  if (/\b(flo|sandy|shelley|kate|serena|fiona|moira|karen|tessa|samantha|zoe|allison|ava|susan)\b/.test(n)) {
    s -= 60
  }

  return s
}

/** Only voices that scored on a name match, not merely on being English —
 *  otherwise the picker cycles through a dozen US novelty voices. */
const USABLE = 40

/** Best-first list of usable voices — also what the voice picker cycles. */
export function candidateVoices(): SpeechSynthesisVoice[] {
  return speechSynthesis
    .getVoices()
    .filter((v) => /^en/i.test(v.lang))
    .map((v) => ({ v, s: score(v) }))
    .filter((x) => x.s >= USABLE)
    .sort((a, b) => b.s - a.s)
    .map((x) => x.v)
}

let cachedVoice: SpeechSynthesisVoice | null | undefined

function pickVoice(): SpeechSynthesisVoice | null {
  if (cachedVoice !== undefined) return cachedVoice
  const all = speechSynthesis.getVoices()
  if (!all.length) return null // not loaded yet — try again next utterance

  // Honour an explicit choice made with the voice picker. A saved name that no
  // longer resolves is dropped rather than left to resurrect itself silently
  // if that voice is ever reinstalled.
  const saved = localStorage.getItem(VOICE_PREF_KEY)
  if (saved) {
    const hit = all.find((v) => v.name === saved)
    if (hit) return (cachedVoice = hit)
    localStorage.removeItem(VOICE_PREF_KEY)
  }

  cachedVoice = candidateVoices()[0] ?? all.find((v) => /^en/i.test(v.lang)) ?? null
  return cachedVoice
}

/** What the HUD should show. Reports the engine actually in use rather than
 *  always naming a speechSynthesis voice that a cloud or neural engine has
 *  quietly replaced. */
export function currentVoiceName(): string {
  if (USE_ELEVENLABS || caps().tts) return 'ElevenLabs'
  if (TTS_ENGINE === 'kokoro' && !kokoro.isUnavailable()) {
    return KOKORO_VOICE.replace(/^bm_/, '')
  }
  return pickVoice()?.name ?? 'default'
}

/** Step to the next candidate — lets you audition voices on your own machine
 *  rather than trusting a ranking to be right about how they sound. */
export function cycleVoice(): string {
  const list = candidateVoices()
  if (!list.length) return 'default'
  const now = pickVoice()
  const i = list.findIndex((v) => v.name === now?.name)
  const next = list[(i + 1) % list.length]
  localStorage.setItem(VOICE_PREF_KEY, next.name)
  cachedVoice = next
  return next.name
}

// Voices load asynchronously in Chrome; the first call usually returns nothing.
if (typeof speechSynthesis !== 'undefined') {
  speechSynthesis.addEventListener('voiceschanged', () => {
    cachedVoice = undefined
    pickVoice()
  })
  pickVoice()
}

// ---------------------------------------------------------------------------
// Shared output analyser
// ---------------------------------------------------------------------------

/**
 * One AudioContext for every sentence ever spoken.
 *
 * Blink caps a document at roughly six concurrent hardware contexts. Building
 * one per sentence and never closing it meant the visualiser died partway
 * through the first long answer, silently, because the constructor throw was
 * caught and ignored.
 */
let outCtx: AudioContext | null = null

function outputContext(): AudioContext | null {
  try {
    if (!outCtx) outCtx = new AudioContext()
    if (outCtx.state === 'suspended') void outCtx.resume()
    return outCtx
  } catch {
    return null
  }
}

// ---------------------------------------------------------------------------

/**
 * Nudge the delivery toward JARVIS's cadence.
 *
 * speechSynthesis ignores SSML, so punctuation is the only prosody control
 * available — the engine pauses on commas and full stops. Making sure the
 * vocative "sir" is always set off by a comma buys the small beat before it
 * that does most of the characterisation.
 */
function shape(text: string): string {
  return (
    text
      // Models leak markdown even when told not to, and a synthesiser will
      // happily read "https colon slash slash" out loud. Strip the syntax and
      // keep the words.
      .replace(/^\s*Sources?:.*$/gim, '')
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1') // [label](url) -> label
      // Stop before trailing punctuation, so "See https://x.com." keeps the
      // full stop that ends the sentence rather than having it eaten.
      .replace(/https?:\/\/[^\s]*[^\s.,;:!?)\]]/g, '')
      .replace(/[*_`#>]+/g, '')
      .replace(/^\s*[-•]\s+/gm, '')
      // The vocative wants its comma — that small beat before "sir" does most
      // of the characterisation. Anchored to a following pause or end of line
      // so the honorific is left alone: "Sir Isaac Newton" is not a vocative.
      .replace(/([^,\s])\s+(sir)(\s*[.,!?;:]|\s*$)/gi, '$1, $2$3')
      .replace(/\s+/g, ' ')
      .trim()
  )
}

type Item = {
  text: string
  /** Generation starts one sentence ahead, not all at once. */
  audio?: Promise<string | null> | null
}

export function createSpeaker(): Speaker {
  const queue: Item[] = []
  let buffer = ''
  let cancelled = false
  let outLevel = 0
  let pumping = false

  let currentAudio: HTMLAudioElement | null = null
  let nativeInFlight = false
  let drained: Array<() => void> = []

  const settleDrained = () => {
    const waiting = drained
    drained = []
    for (const r of waiting) r()
  }

  const enqueue = (sentence: string, priority = false) => {
    if (cancelled) return
    // Shape once here so both engines get the same text — stripped markdown,
    // and the comma before "sir" that buys the beat.
    const text = shape(sentence)
    if (!text) return

    const item: Item = { text }
    if (priority) {
      // Genuinely ahead of the queue this time. The old `say()` appended to the
      // same chain and only appeared to preempt because it was called when the
      // queue happened to be empty.
      queue.unshift(item)
    } else {
      queue.push(item)
    }
    void pump()
  }

  /** null means "no audio pipeline, use the system voice directly". */
  function synthesise(text: string): Promise<string | null> | null {
    // Prefer the ElevenLabs voice whenever the bridge reports it is available —
    // for a demo the timbre is worth the round trip, and this is what makes the
    // premium path automatic with no flag to set. It falls back to the browser
    // voice on any failure, so a student without a key still hears him speak.
    // `nativeBroken` latches on once the system voice has proved unusable.
    if (USE_ELEVENLABS || caps().tts || nativeBroken) {
      // Recorded at the moment the tier is chosen rather than only when the
      // native voice latches over. Without this the panel reported 'system'
      // for a session that had spoken every one of its sentences through
      // ElevenLabs, which makes the one field naming the engine useless
      // exactly when you are trying to work out which engine is at fault.
      diag.engine = 'elevenlabs'
      return fetchCloudAudio(text).catch(() => null)
    }
    if (TTS_ENGINE === 'kokoro' && !kokoro.isUnavailable()) {
      diag.engine = 'kokoro'
      return kokoro.speak(text).catch(() => null)
    }
    diag.engine = 'system'
    return null
  }

  /** Start generating an item's audio if it hasn't begun. */
  const prime = (item: Item | undefined) => {
    if (item && item.audio === undefined) item.audio = synthesise(item.text)
  }

  async function pump(): Promise<void> {
    if (pumping) return
    pumping = true
    try {
      for (;;) {
        if (cancelled) break
        const item = queue.shift()
        if (!item) break

        prime(item)
        // Exactly one sentence ahead. Priming the whole queue fires every
        // request at once — four parallel cloud POSTs, or four concurrent
        // generations against a single ONNX session.
        prime(queue[0])

        await speakOne(item)
      }
    } finally {
      pumping = false
      if (cancelled || !queue.length) settleDrained()
    }
  }

  async function speakOne(item: Item): Promise<void> {
    if (cancelled) return
    setSpeaking(item.text)
    try {
      const url = item.audio ? await item.audio : null
      if (cancelled) return
      // A failed generation is not a failed turn — drop to the system voice.
      if (url) {
        await playUrl(url, item.text)
        return
      }

      const spoke = await speakNative(item.text)
      if (spoke || cancelled) return

      // The OS voice produced no sound. That is not recoverable by retrying it,
      // so latch it off and rescue this sentence through the bridge's speech
      // proxy — which already holds an ElevenLabs key borrowed from the MCP
      // config. Losing the better timbre is a far smaller failure than a
      // assistant that answers in silence.
      if (!nativeBroken) {
        nativeBroken = true
        diag.nativeBroken = true
        diag.engine = 'elevenlabs'
        console.warn('[jarvis] system voice is not producing sound — using the bridge speech proxy from here on')
      }
      const rescue = await fetchCloudAudio(item.text).catch(() => null)
      if (rescue && !cancelled) {
        diag.rescued++
        await playUrl(rescue, item.text)
      }
    } finally {
      if (speaking === item.text) setSpeaking('')
    }
  }

  const speakNative = (text: string) =>
    new Promise<boolean>((resolve) => {
      // Chrome's speechSynthesis wedges after cancel().
      //
      // This is the single most likely reason a whole session goes silent. The
      // engine is a global singleton, `cancel()` can leave its queue in a state
      // where every subsequent speak() is accepted and then never spoken — no
      // error, no events, just silence for the rest of the page's life. Barge-in
      // calls cancel() constantly now that the microphone stays open, so what
      // used to be a rare quirk became the common case.
      //
      // resume() is the documented un-wedge. It is a no-op when nothing is
      // paused, so it is safe to fire before every utterance.
      speechSynthesis.resume()

      const u = new SpeechSynthesisUtterance(text)
      const voice = pickVoice()
      if (voice) u.voice = voice
      u.lang = voice?.lang ?? 'en-GB'
      // Deliberate, and deliberately invariant — the character's pace does not
      // change with stakes, and that steadiness is most of the effect. This
      // lands around 130 wpm, below the median for film dialogue.
      u.rate = 0.92
      // Mid-baritone, and *not* pushed lower for gravitas. The voice is
      // clarity-weighted rather than chest-weighted; dropping it further reads
      // as a film-trailer voiceover, which is the wrong character entirely.
      u.pitch = 0.95

      // speechSynthesis exposes no amplitude, so drive the reactor from a
      // synthetic envelope. It only has to look like speech, not match it.
      let raf = 0
      let t = 0
      const tick = () => {
        t += 0.08
        outLevel =
          0.35 +
          Math.abs(Math.sin(t * 2.1)) * 0.3 +
          Math.abs(Math.sin(t * 5.7)) * 0.2
        raf = requestAnimationFrame(tick)
      }
      tick()

      let done = false
      let started = false
      let watchdog: ReturnType<typeof setTimeout> | null = null
      let keepalive: ReturnType<typeof setInterval> | null = null

      const finish = () => {
        if (done) return
        done = true
        nativeInFlight = false
        if (watchdog) clearTimeout(watchdog)
        if (keepalive) clearInterval(keepalive)
        cancelAnimationFrame(raf)
        // Held rather than zeroed, so the orb doesn't collapse in the gap
        // between two sentences of the same answer.
        outLevel = 0.12
        // The whole point of the boolean: `true` only if sound actually began.
        resolve(started)
      }

      u.onstart = () => {
        started = true
        diag.started++
        diag.lastError = ''
        if (watchdog) clearTimeout(watchdog)
        // Chrome stops speaking after roughly fifteen seconds unless the engine
        // is nudged. A pause/resume pair is the standard keepalive and is
        // inaudible; without it long answers cut off mid-sentence.
        keepalive = setInterval(() => {
          if (done) return
          speechSynthesis.pause()
          speechSynthesis.resume()
        }, 5000)
      }
      u.onend = finish
      // Swallowing this was a mistake. When the OS voice fails there is no
      // other signal at all — no exception, no silence you can detect from
      // code — so an unlogged onerror turns a broken voice into an unexplained
      // quiet app, which is exactly the bug that took three attempts to find.
      u.onerror = (e) => {
        const code = String((e as SpeechSynthesisErrorEvent).error ?? 'unknown')
        diag.lastError = code
        // 'interrupted' and 'canceled' are us, cancelling deliberately on a
        // barge-in. Everything else means the engine could not speak.
        if (code !== 'interrupted' && code !== 'canceled') {
          diag.failures++
          console.error(`[jarvis] speech failed (${code}) on voice "${u.voice?.name ?? 'default'}"`)
        }
        finish()
      }

      // If `start` never arrives the engine has swallowed the utterance, and
      // nothing else will ever tell us — no error fires. Un-wedge and try once
      // more; if that also goes nowhere, resolve rather than hang, because a
      // silent sentence is recoverable and a stuck queue is not.
      watchdog = setTimeout(() => {
        if (done || started) return
        console.warn('[jarvis] speech did not start — un-wedging the engine')
        speechSynthesis.cancel()
        speechSynthesis.resume()
        try {
          speechSynthesis.speak(u)
        } catch {
          finish()
          return
        }
        watchdog = setTimeout(() => {
          if (done || started) return
          console.error('[jarvis] speech engine is not responding — switching to the cloud voice')
          diag.failures++
          diag.lastError = diag.lastError || 'no-start'
          finish()
        }, 1500)
      }, 700)
      diag.spoken++
      diag.lastText = text.slice(0, 60)
      diag.voice = u.voice?.name ?? 'default'
      nativeInFlight = true
      speechSynthesis.speak(u)
    })

  const playUrl = (url: string, text: string) =>
    new Promise<void>((resolve) => {
      const audio = new Audio(url)
      currentAudio = audio
      // The generated path is an engine speaking just as much as the OS voice
      // is, so it keeps the same books. `spoken` counts the hand-off, `started`
      // is only incremented once the element reports it is actually playing —
      // see the onplaying handler below.
      diag.spoken++
      diag.lastText = text.slice(0, 60)
      diag.voice = diag.engine === 'kokoro' ? KOKORO_VOICE : 'ElevenLabs'

      let read: (() => number) | null = null
      const ctx = outputContext()
      if (ctx) {
        try {
          const analyser = ctx.createAnalyser()
          analyser.fftSize = 256
          ctx.createMediaElementSource(audio).connect(analyser)
          analyser.connect(ctx.destination)
          const bins = new Uint8Array(analyser.frequencyBinCount)
          read = () => {
            analyser.getByteFrequencyData(bins as Uint8Array<ArrayBuffer>)
            let sum = 0
            for (let i = 2; i < bins.length; i++) sum += bins[i]
            return Math.min(1, (sum / (bins.length - 2) / 255) * 3.5)
          }
        } catch {
          /* the analyser is a nice-to-have */
        }
      }

      let raf = 0
      const tick = () => {
        outLevel = read ? read() : 0.4
        raf = requestAnimationFrame(tick)
      }
      tick()

      let done = false
      const finish = () => {
        if (done) return
        done = true
        cancelAnimationFrame(raf)
        outLevel = 0.12
        URL.revokeObjectURL(url)
        if (currentAudio === audio) currentAudio = null
        resolve()
      }
      // Sound is genuinely coming out. This is the cloud/neural counterpart of
      // SpeechSynthesisUtterance.onstart, and it is what makes the diagnostics
      // verdict — and the T self-test — tell the truth on the premium path.
      audio.onplaying = () => {
        diag.started++
        diag.lastError = ''
      }
      audio.onended = finish
      audio.onerror = () => {
        // A decode or network failure on a blob we already hold is rare, but
        // silent when it happens: the sentence simply never plays and the queue
        // moves on. Count it rather than letting it look like nothing was said.
        diag.failures++
        diag.lastError = 'audio-element'
        finish()
      }
      // The one that matters for barge-in: cancel() pauses the element, and a
      // paused element never fires `ended`. Without this the promise never
      // settles and every await behind it hangs for the life of the page.
      audio.onpause = finish
      void audio.play().catch((err) => {
        diag.failures++
        diag.lastError = String((err as Error)?.name ?? 'play-rejected')
        finish()
      })
    })

  return {
    say(text) {
      enqueue(text, true)
    },
    push(delta) {
      if (cancelled) return
      buffer += delta

      // Drain every complete sentence sitting in the buffer.
      for (;;) {
        const m = SENTENCE_END.exec(buffer)
        if (!m) break
        const cut = m.index + m[0].length
        const candidate = buffer.slice(0, cut)
        // "Mr. Stark" is not two sentences. Leave the text in the buffer and
        // wait for a boundary that actually ends something.
        if (ABBREVIATION.test(candidate.trimEnd())) {
          const rest = buffer.slice(cut)
          if (!SENTENCE_END.test(rest)) break
          // Re-scan from after this false boundary by folding it forward.
          const next = SENTENCE_END.exec(rest)!
          const wider = cut + next.index + next[0].length
          enqueue(buffer.slice(0, wider))
          buffer = buffer.slice(wider)
          continue
        }
        enqueue(candidate)
        buffer = buffer.slice(cut)
      }

      // Unpunctuated prose would otherwise sit here silently until the answer
      // ended, defeating the whole point of streaming.
      if (buffer.length > MAX_UNSPOKEN) {
        const cut = buffer.lastIndexOf(' ', MAX_UNSPOKEN)
        if (cut > 40) {
          enqueue(buffer.slice(0, cut))
          buffer = buffer.slice(cut)
        }
      }
    },
    async end() {
      if (buffer.trim()) {
        enqueue(buffer)
        buffer = ''
      }
      if (cancelled) return
      if (!pumping && !queue.length) return
      await new Promise<void>((resolve) => drained.push(resolve))
    },
    cancel() {
      if (cancelled) return
      cancelled = true
      buffer = ''
      queue.length = 0
      // Keep the echo tail: the words already in the air still have to be
      // recognised and discarded, even though he has stopped adding to them.
      setSpeaking('')

      // Only reach for the global cancel if this speaker actually has a native
      // utterance out — speechSynthesis.cancel() is document-wide and would
      // otherwise silence an unrelated speaker mid-word.
      if (nativeInFlight) {
        nativeInFlight = false
        speechSynthesis.cancel()
        // Always pair the cancel with a resume — see the note in speakNative.
        // Leaving the engine cancelled is what silences every later sentence.
        speechSynthesis.resume()
      }
      if (currentAudio) {
        currentAudio.pause()
        currentAudio = null
      }
      outLevel = 0
      settleDrained()
    },
    level: () => outLevel,
  }
}

/** Only used when USE_ELEVENLABS is on. Bridge proxy first (it already holds
 *  the key), then a direct key, then null to fall back to the native voice. */
async function fetchCloudAudio(text: string): Promise<string | null> {
  if (BACKEND === 'bridge') {
    try {
      const res = await fetch(`${BRIDGE_HTTP_URL}/tts`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ text }),
      })
      if (res.ok) return URL.createObjectURL(await res.blob())
    } catch {
      /* fall through */
    }
  }

  if (env.elevenKey) {
    try {
      const res = await fetch(
        `https://api.elevenlabs.io/v1/text-to-speech/${env.elevenVoiceId}/stream` +
          `?output_format=mp3_22050_32&optimize_streaming_latency=3`,
        {
          method: 'POST',
          headers: {
            'xi-api-key': env.elevenKey,
            'content-type': 'application/json',
          },
          body: JSON.stringify({
            text,
            model_id: 'eleven_flash_v2_5',
            voice_settings: {
              stability: 0.4,
              similarity_boost: 0.75,
              speed: 1.05,
            },
          }),
        },
      )
      if (res.ok) return URL.createObjectURL(await res.blob())
    } catch {
      /* fall through */
    }
  }

  return null
}



================================================
FILE: src/lib/vad.ts
================================================
import { getMic } from './audio'

/**
 * Voice-activity detection and segment capture.
 *
 * This is the piece that makes the assistant reliable, and it exists because
 * the browser's SpeechRecognition does not. That API dies silently under
 * always-on use — Chrome throttles it, it stops firing events, and nothing you
 * can catch tells you it has gone deaf. Detecting that a human is speaking is
 * not a language problem, though; it is an energy problem, and energy on the
 * microphone signal is something we can measure ourselves, every frame, with no
 * black box that can quietly stop answering.
 *
 * So: a running-mean noise floor, a threshold above it, and a hysteresis gate.
 * When the signal crosses the threshold a fresh recorder starts; when it falls
 * quiet for long enough the recorder stops and hands back one self-contained
 * audio blob for the bridge to transcribe. The detection is instant and local
 * — that is what makes barge-in feel natural — and the words come back a moment
 * later from a real transcriber that cannot silently fail the way the browser
 * one did.
 *
 * Hearing himself is the one hard part. The microphone picks up JARVIS's own
 * voice through the speakers, and raw energy cannot tell that from the user.
 * Two things handle it: getUserMedia is asked for echo cancellation, which
 * removes most of the playback, and while he is speaking the trigger threshold
 * is raised so the residue that leaks through does not cross it. A text check
 * after transcription is the final backstop, in voice.ts.
 */

export type VadHandlers = {
  /** The signal crossed into speech. Instant; this is the barge-in trigger. */
  onStart: () => void
  /** Speech ended. The blob is one complete, decodable audio file. */
  onEnd: (audio: Blob, ms: number) => void
  /** 0..1 smoothed input level, for the caption/orb while capturing. */
  onLevel: (v: number) => void
  /** Capture is impossible — no microphone, or no MediaRecorder support. */
  onError: (message: string) => void
}

export type Vad = {
  stop: () => void
  /** Raise the trigger bar while JARVIS speaks, so his own playback leaking
   *  past echo cancellation does not register as the user talking. */
  setGuard: (on: boolean) => void
  live: () => boolean
  /** Live internals, for the diagnostics panel. */
  meter: () => { energy: number; floor: number; threshold: number; speaking: boolean }
}

// ---------------------------------------------------------------------------
// Tuning
// ---------------------------------------------------------------------------

/** How far above the noise floor the signal must rise to count as speech.
 *  The floor tracks the room, so this is a ratio, not an absolute level. */
const TRIGGER_OVER_FLOOR = 2.6
/** While he is speaking, demand this much more, so residual echo is ignored. */
const GUARD_BOOST = 2.4
/** Falling back below trigger×this ends the segment. Hysteresis stops a single
 *  dip mid-word from cutting a sentence in half. */
const RELEASE_RATIO = 0.6

/** Sustained energy for this long confirms speech rather than a knock or click. */
const START_MS = 110
/**
 * Quiet for this long ends the SEGMENT — which is no longer the same thing as
 * ending the turn.
 *
 * It used to be both, which is why this number was impossible to set: long
 * enough not to clip someone thinking mid-sentence meant every completed
 * question also sat waiting for nothing. Deciding whether the thought is
 * actually finished now happens a layer up, on the words rather than the
 * energy (see makeAssembler in voice.ts), so this can go back to being what it
 * should always have been — a cheap "have they stopped making noise" — and the
 * shorter window gets the transcript moving sooner.
 */
const SILENCE_MS = 650
/** Nobody speaks one segment for this long; cut it and transcribe what we have. */
const MAX_MS = 20000

/** The floor adapts slowly upward (a fan spinning up) and quickly downward (a
 *  door closing), so it settles to genuine ambient noise without chasing speech. */
const FLOOR_UP = 0.0008
const FLOOR_DOWN = 0.02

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

export async function startVad(h: VadHandlers): Promise<Vad> {
  let stream: MediaStream
  try {
    stream = await getMic()
  } catch (err) {
    h.onError(
      err instanceof DOMException && err.name === 'NotAllowedError'
        ? 'Microphone access denied — voice input is unavailable.'
        : 'No microphone available.',
    )
    return { stop: () => {}, setGuard: () => {}, live: () => false, meter: () => ({ energy: 0, floor: 0, threshold: 0, speaking: false }) }
  }

  if (typeof MediaRecorder === 'undefined') {
    h.onError('This browser cannot record audio — voice input is unavailable.')
    return { stop: () => {}, setGuard: () => {}, live: () => false, meter: () => ({ energy: 0, floor: 0, threshold: 0, speaking: false }) }
  }

  const mime = pickMime()
  const ctx = new AudioContext()
  // Some browsers start an AudioContext suspended even after a gesture; resume
  // is a no-op when it is already running.
  void ctx.resume()
  const source = ctx.createMediaStreamSource(stream)
  const analyser = ctx.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.35
  source.connect(analyser)
  const buf = new Float32Array(analyser.fftSize)

  let stopped = false
  let guard = false
  let floor = 0.01
  let smoothEnergy = 0
  let threshold = 0

  // Segment state.
  let recorder: MediaRecorder | null = null
  let parts: Blob[] = []
  let armedAt = 0 // energy first rose; recording may be pre-rolling
  let speaking = false
  let speechStartedAt = 0
  let lastLoud = 0
  let raf = 0

  const rms = (): number => {
    analyser.getFloatTimeDomainData(buf)
    let sum = 0
    for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
    return Math.sqrt(sum / buf.length)
  }

  const startRecorder = () => {
    parts = []
    try {
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream)
    } catch {
      recorder = new MediaRecorder(stream)
    }
    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size) parts.push(e.data)
    }
    recorder.start()
  }

  const discardRecorder = () => {
    if (!recorder) return
    try {
      recorder.ondataavailable = null
      if (recorder.state !== 'inactive') recorder.stop()
    } catch {
      /* already gone */
    }
    recorder = null
    parts = []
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
      const blob = new Blob(parts, { type })
      parts = []
      const ms = startedAt ? performance.now() - startedAt : 0
      h.onEnd(blob, ms)
    }
    rec.onstop = finalise
    try {
      if (rec.state !== 'inactive') rec.stop()
      else finalise()
    } catch {
      finalise()
    }
  }

  const tick = () => {
    if (stopped) return
    raf = requestAnimationFrame(tick)

    const energy = rms()
    smoothEnergy += (energy - smoothEnergy) * 0.5
    h.onLevel(Math.min(1, smoothEnergy * 12))

    // Adapt the floor only when we are confident this is not speech.
    if (!speaking && armedAt === 0) {
      const rate = smoothEnergy > floor ? FLOOR_UP : FLOOR_DOWN
      floor += (smoothEnergy - floor) * rate
      floor = Math.max(floor, 0.0015)
    }

    threshold = floor * TRIGGER_OVER_FLOOR * (guard ? GUARD_BOOST : 1)
    const release = threshold * RELEASE_RATIO
    const now = performance.now()

    if (!speaking) {
      if (smoothEnergy > threshold) {
        if (armedAt === 0) {
          // Onset: start recording immediately so the first phoneme is captured,
          // before we have even confirmed this is speech. If it turns out to be
          // a blip, the recorder is discarded and nothing was lost.
          armedAt = now
          startRecorder()
        } else if (now - armedAt >= START_MS) {
          // Confirmed. This is the moment barge-in fires.
          speaking = true
          speechStartedAt = armedAt
          lastLoud = now
          h.onStart()
        }
      } else if (armedAt !== 0) {
        // Rose and fell without confirming — a knock, a click, a lip smack.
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
      try {
        source.disconnect()
        void ctx.close()
      } catch {
        /* noop */
      }
    },
    setGuard: (on) => {
      guard = on
    },
    live: () => !stopped,
    meter: () => ({ energy: smoothEnergy, floor, threshold, speaking }),
  }
}



================================================
FILE: src/lib/voice.ts
================================================
import { BRIDGE_HTTP_URL } from '../config'
import { getMic } from './audio'
import { speakingNow, speakingSince } from './tts'
import { startVad, type Vad } from './vad'
import { caps } from './capabilities'

/**
 * The voice loop.
 *
 * One recogniser, running for the life of the page. It is never torn down for
 * a turn, and that single fact is most of what separates this from a kiosk:
 * the microphone is still open while JARVIS is talking, so you can cut him off
 * the way you would cut off a person.
 *
 * The obvious design — one recogniser hunting for the wake word, a second one
 * capturing the command, stopping the first to start the second because the
 * browser only hands out one at a time — is what this replaces. It works, but
 * nothing is listening during an answer, so barge-in is impossible, and every
 * restart leaves a quarter-second of deafness that eats whole wake words.
 *
 * Keeping the mic open costs one thing: JARVIS hears himself through the
 * speakers. That is handled here in text rather than in acoustics — see
 * `isEcho` — because the browser gives SpeechRecognition its own capture and
 * won't let us put a canceller in front of it.
 */

export type VoiceMode =
  /** Powered down. Only his name matters. */
  | 'wake'
  /** He is expecting you to speak. Everything is a command. */
  | 'command'
  /** He is thinking or talking. Anything you say is an interruption. */
  | 'guard'
  /** Something is playing that must not be transcribed at all. */
  | 'deaf'

export type VoiceHandlers = {
  /** Read fresh on every result, so the app never has to re-subscribe. */
  mode: () => VoiceMode
  /** Fired on his name, from a partial — waiting for endpointing feels slow.
   *  `trailing` is whatever followed it, so "Jarvis, what's the weather" is
   *  one breath rather than two turns. */
  onWake: (trailing: string) => void
  /** The user has genuinely started talking. This is the barge-in trigger. */
  onSpeechStart: () => void
  /** Live transcript, for the caption under the reactor. */
  onPartial: (text: string) => void
  /** A complete, endpointed utterance. */
  onUtterance: (text: string) => void
  /** The recogniser is unusable. Distinct from the user saying nothing. */
  onError: (message: string) => void
}

export type Voice = {
  stop: () => void
  /** True while a recogniser is actually running. */
  live: () => boolean
}

// ---------------------------------------------------------------------------
// Endpointing
// ---------------------------------------------------------------------------

/** One utterance often produces several partials containing his name. */
const WAKE_DEBOUNCE = 1500

/**
 * His name, and the only wake phrase.
 *
 * The optional prefix is genuinely optional: addressing him by name alone is
 * correct, and during an answer "Jarvis" on its own is the natural way to cut
 * in. The negative lookahead keeps possessives ("Jarvis's job") from waking him.
 *
 * The alternates are not padding. "Jarvis" is not in a general dictation
 * model's high-frequency vocabulary, and Chrome routinely returns Travis,
 * Jervis, Jarvys or Java's for a perfectly clear utterance — every one of which
 * used to be silently discarded, so the wake word "just didn't work" with no
 * indication why. Better a rare false wake than a name that does not answer.
 */
const WAKE =
  /\b(?:hey|hi|ok|okay|yo)?\s*(?:jarvis|jarvys|jervis|jarvis's|travis|jarviss|java's|jarv)\b(?!'s)/i

/** Everything after the wake phrase, which is usually the actual command. */
function afterWake(text: string): string {
  const m = WAKE.exec(text)
  if (!m) return ''
  return text
    .slice(m.index + m[0].length)
    .replace(/^[\s,.:;!?-]+/, '')
    .trim()
}

// ---------------------------------------------------------------------------
// Assembling one utterance out of several segments
// ---------------------------------------------------------------------------

/**
 * Why this exists.
 *
 * The voice-activity detector is an energy gate, and energy is a fact about the
 * room rather than about the sentence. It ends a segment after a fixed quiet
 * gap, so "what's the weather in — " *pause* " — London" is two segments, two
 * transcripts and, before this, two turns: the first one asking the model a
 * truncated question, the second arriving as a bare noun with no question left
 * to attach it to. People pause. They pause to think of the word, to look at
 * something, mid-list, before the important part. An assistant that treats the
 * first gap as the end of the thought is one you have to talk to carefully, and
 * having to talk carefully is the whole failure.
 *
 * So the segment is no longer the turn. Transcripts accumulate here, and the
 * turn fires only when the text looks finished AND the room has gone quiet.
 *
 * Crucially this costs nothing in the common case. A complete sentence with no
 * one speaking fires immediately — `holdFor` returns 0 — so the latency of an
 * ordinary question is exactly what it was. The waiting only happens when there
 * is a reason to wait.
 */

/**
 * Ending on one of these means the sentence is not over, whatever the silence
 * says. Function words only: they are closed-class, so the list is complete in
 * a way a content-word list could never be, and none of them is a plausible
 * last word of a real request.
 */
const CONTINUES =
  /\b(and|or|but|so|because|since|if|when|while|that|which|who|whose|to|of|in|on|at|by|for|with|from|about|into|onto|over|under|between|through|the|a|an|my|your|his|her|its|our|their|is|are|was|were|be|been|do|does|did|have|has|had|can|could|would|should|will|shall|might|must|like|than|then|as|very|really|just|some|any|all|both|either|neither)$/i

/** Trailing punctuation a transcriber emits mid-thought. */
const TRAILS = /[,;:–—-]$/

/**
 * A barge-in this soon after he starts a sentence is him, not you.
 *
 * Echo cancellation and the raised guard threshold stop most of his playback
 * reaching the detector, but the attack of the very first syllable is the
 * loudest, least-cancelled thing in the whole answer — it arrives before the
 * canceller has adapted to it. Without this, a long answer could interrupt
 * itself on its own first word, which reads as JARVIS refusing to speak.
 *
 * Kept short deliberately. This is the one window where a genuine interruption
 * is also least likely: the user has not yet heard enough to want to stop him.
 */
const SELF_GUARD_MS = 350

/**
 * A quiet gap this long with a finished-looking sentence ends the turn.
 *
 * Small on purpose: by the time a transcript reaches the assembler the detector
 * has already sat through SILENCE_MS of quiet and the transcriber has taken its
 * own few hundred milliseconds, so roughly a second of real silence has passed
 * already. All this window has to catch is someone drawing breath to add one
 * more clause. Making it generous here is what would make every ordinary
 * question feel slow.
 */
const SETTLE_MS = 250
/** ...and this long when the sentence is plainly unfinished. */
const CONTINUE_MS = 1600
/**
 * Nothing is held longer than this in total. A ceiling rather than a timer:
 * without it, someone who ends every clause on "and" could hold a turn open
 * for ever, and the assistant would look like it had stopped listening.
 */
const MAX_HOLD_MS = 6000

/**
 * How long to keep waiting, given what has been said so far.
 * 0 means "this is a complete thought, send it now".
 */
function holdFor(text: string): number {
  const words = text.trim().split(/\s+/).filter(Boolean)
  if (!words.length) return CONTINUE_MS
  // An explicit terminator is the speaker telling us they are done.
  if (/[.!?]$/.test(text)) return 0
  if (TRAILS.test(text.trim())) return CONTINUE_MS
  if (CONTINUES.test(words[words.length - 1])) return CONTINUE_MS
  // One or two words is usually the start of something, not the whole of it —
  // except for the short commands that genuinely are complete.
  if (words.length <= 2 && !OVERRIDE.test(text)) return CONTINUE_MS
  return SETTLE_MS
}

type Assembler = {
  /** Add a transcript. `active` is true if the user is audibly still going. */
  feed: (text: string, active: boolean) => void
  /** Send whatever is held right now, if anything. */
  flush: () => void
  /** Throw away whatever is held — used when he stands down. */
  cancel: () => void
  held: () => string
}

function makeAssembler(h: {
  emit: (text: string) => void
  partial: (text: string) => void
}): Assembler {
  let held = ''
  let timer: ReturnType<typeof setTimeout> | null = null
  let firstAt = 0

  const clear = () => {
    if (timer) clearTimeout(timer)
    timer = null
  }

  const fire = () => {
    clear()
    const text = held.trim()
    held = ''
    firstAt = 0
    if (text) h.emit(text)
  }

  return {
    feed(text, active) {
      if (!text.trim()) return
      held = `${held} ${text}`.replace(/\s+/g, ' ').trim()
      if (!firstAt) firstAt = Date.now()
      // The caption shows the whole thought as it assembles, not just the
      // fragment that happened to arrive last.
      h.partial(held)
      diag.holding = held
      clear()

      // Already talking again. Decide nothing now — the next transcript is
      // part of this same sentence and will bring more of it.
      if (active) {
        timer = setTimeout(fire, MAX_HOLD_MS)
        return
      }

      const wait = Math.min(
        holdFor(held),
        Math.max(0, MAX_HOLD_MS - (Date.now() - firstAt)),
      )
      diag.waitedMs = wait
      if (wait === 0) {
        fire()
        return
      }
      timer = setTimeout(fire, wait)
    },
    flush: fire,
    cancel() {
      clear()
      held = ''
      firstAt = 0
      diag.holding = ''
    },
    held: () => held,
  }
}

// ---------------------------------------------------------------------------
// Hearing himself
// ---------------------------------------------------------------------------

const norm = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9' ]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

/**
 * Short words that must always cut through, even when they collide with what
 * he happens to be saying. Suppressing "stop" because he just said "stop"
 * would be the single most infuriating failure this file could have.
 */
const OVERRIDE =
  /\b(stop|wait|jarvis|cancel|enough|quiet|hold on|shut up|never ?mind|forget it|no)\b/i

/**
 * Words too common to be evidence of anything.
 *
 * This set is the difference between a usable filter and an infuriating one.
 * "What about the second one?" is a perfectly ordinary follow-up, and every
 * word in it is likely to appear somewhere in the answer it follows — so a
 * naive bag-of-words match suppresses the user's real question as an echo.
 * Only distinctive words count as proof he is hearing himself.
 */
const STOP = new Set(
  ('a an the and or but so of to in on at by for with from is are was were be ' +
    'it its this that these those i you he she we they me him her them my your ' +
    'our their what which who how why when where do does did can could would ' +
    'should will shall not no yes if then than as about into over under out up ' +
    'down one two three first second third now here there just very really got ' +
    'get have has had say said tell me okay ok well right').split(' '),
)

/**
 * Is this the microphone hearing the speakers?
 *
 * Compared as bags of words rather than by string distance: the recogniser
 * mangles its own playback badly enough that a substring match rarely holds,
 * but the *words* survive.
 */
function isEcho(heard: string, spoken: string): boolean {
  if (!spoken) return false
  if (OVERRIDE.test(heard)) return false

  const all = norm(heard).split(' ').filter(Boolean)
  if (!all.length) return true

  const mine = new Set(norm(spoken).split(' '))
  const content = all.filter((w) => !STOP.has(w))

  // Nothing distinctive was said at all, so there is no strong evidence either
  // way. Demand a total match before discarding it — the cost of dropping a
  // real question is much higher than the cost of one stray echo getting in.
  if (content.length < 2) {
    if (all.length < 2) return false
    return all.every((w) => mine.has(w))
  }

  let hits = 0
  for (const w of content) if (mine.has(w)) hits++
  return hits / content.length >= 0.6
}

// ---------------------------------------------------------------------------
// Diagnostics
// ---------------------------------------------------------------------------

/**
 * Live state of the voice loop, published on `window.__voice`.
 *
 * When someone says the wake word and nothing happens there are only a handful
 * of possible causes — the recogniser never started, it started and died, it is
 * running but hearing silence, or it is hearing you and transcribing the name
 * as something else. From outside the page those are indistinguishable, which
 * makes the failure impossible to report and impossible to fix. This tells them
 * apart in one glance.
 */
export const diag = {
  /** Which input engine is running: 'elevenlabs' (VAD+Scribe) or 'browser'. */
  engine: 'browser',
  /** Whether the microphone pipeline is live. */
  running: false,
  /** Speech segments captured since load. */
  sessions: 0,
  /** The most recent transcript, whatever the mode. */
  heard: '',
  heardAt: 0,
  /** Last failure — a transcription error, or a capture error. */
  lastError: '',
  /** Times the wake word matched. */
  wakes: 0,
  /** Current mode, as the app last reported it. */
  mode: '',
  /** Why the last transcript was ignored — '' when it was accepted. */
  dropped: '',
  /** Transcripts accepted and passed to the app. */
  accepted: 0,
  /** Text assembled but not yet sent, because the thought looks unfinished. */
  holding: '',
  /** How long the assembler decided to wait before sending, in ms. */
  waitedMs: 0,
  /** Barge-ins suppressed because he had only just started the sentence. */
  selfGuarded: 0,
  /** Transcription failures (network, or the bridge speech proxy). */
  restarts: 0,
  /** Milliseconds the last transcription round-trip took. */
  idleMs: 0,
}

/** Record why a transcript went nowhere. Silence always has a reason; this is
 *  the difference between debugging it and speculating about it. */
function drop(why: string) {
  diag.dropped = why
}

if (typeof window !== 'undefined') {
  ;(window as unknown as Record<string, unknown>).__voice = diag
}

/**
 * Pick the voice engine and start it.
 *
 * Two engines, chosen by what the bridge reported at boot (see capabilities.ts):
 *   - ElevenLabs available -> local voice-activity detection for instant
 *     barge-in, and ElevenLabs Scribe for the words. The reliable path.
 *   - nothing configured -> the browser's own SpeechRecognition, so a student
 *     with no keys still has a working assistant. Less robust, but free and
 *     zero-setup, and guarded by a heartbeat so its silent death is recovered.
 *
 * The microphone is opened once here so a denied permission is reported loudly
 * rather than surfacing later as an unexplained deafness, whichever engine runs.
 */
export async function startVoice(h: VoiceHandlers): Promise<Voice> {
  try {
    await getMic()
  } catch (err) {
    diag.lastError = 'mic'
    h.onError(
      err instanceof DOMException && err.name === 'NotAllowedError'
        ? 'Microphone access denied — voice input is unavailable.'
        : 'No microphone available.',
    )
    return { stop: () => {}, live: () => false }
  }
  diag.engine = caps().stt ? 'elevenlabs' : 'browser'
  return caps().stt ? startElevenVoice(h) : startBrowserVoice(h)
}

/** VAD + ElevenLabs Scribe. */
async function startElevenVoice(h: VoiceHandlers): Promise<Voice> {
  let lastWake = 0
  let vad: Vad | null = null

  /**
   * Segments waiting for the transcriber, oldest first.
   *
   * This was a boolean — `if (transcribing) return` — and that single line was
   * the worst bug in the pause story. Segments arrive faster than Scribe
   * answers whenever someone speaks in bursts, which is exactly what pausing
   * mid-sentence looks like, so the second half of the thought was not merely
   * mis-timed, it was silently discarded. Queue instead: nothing a person says
   * out loud gets thrown away because the network was busy.
   *
   * Order is preserved because the drain is single-flight, which matters —
   * "London" arriving before "what's the weather in" is worse than either.
   */
  const pendingAudio: Blob[] = []
  let draining = false

  /**
   * Transcripts become turns here rather than one-per-segment.
   * See makeAssembler for why.
   */
  const assemble = makeAssembler({
    emit: (text) => {
      diag.dropped = ''
      diag.accepted++
      diag.holding = ''
      h.onUtterance(text)
    },
    partial: (text) => h.onPartial(text),
  })

  /**
   * Send one captured segment to the bridge and act on the words.
   *
   * The mode is re-read here, not at capture time, because a barge-in flips the
   * machine from 'guard' to 'listening' between the segment starting and its
   * transcript arriving — and the transcript belongs to the mode the user is in
   * now, not the one they interrupted.
   */
  const transcribe = async (blob: Blob) => {
    const mode = h.mode()
    if (mode === 'deaf') return
    const t0 = performance.now()
    try {
      const res = await fetch(`${BRIDGE_HTTP_URL}/stt`, {
        method: 'POST',
        headers: { 'content-type': blob.type || 'audio/webm' },
        body: blob,
      })
      diag.idleMs = Math.round(performance.now() - t0)
      if (!res.ok) {
        diag.restarts++
        diag.lastError = `stt ${res.status}`
        drop(`transcription failed (${res.status})`)
        return
      }
      const { text } = (await res.json()) as { text?: string }
      const said = (text ?? '').trim()
      diag.lastError = ''

      if (!said) {
        drop('nothing intelligible in the segment')
        return
      }

      // His own voice, come back through the microphone. The raised guard
      // threshold stops most of it at the door; this catches the rest.
      if (isEcho(said, speakingNow())) {
        drop('echo of his own voice')
        return
      }

      diag.heard = said
      diag.heardAt = Date.now()

      if (mode === 'wake') {
        if (WAKE.test(said) && Date.now() - lastWake > WAKE_DEBOUNCE) {
          lastWake = Date.now()
          diag.wakes++
          diag.dropped = ''
          diag.accepted++
          h.onWake(afterWake(said))
        } else {
          drop(`heard "${said.slice(-40)}" — not his name`)
        }
        return
      }

      // Not a turn yet — a piece of one. The assembler decides when the thought
      // is finished, reading the words and whether the room is still noisy.
      assemble.feed(said, vad?.meter().speaking ?? false)
    } catch (err) {
      diag.restarts++
      diag.lastError = String(err)
      drop('could not reach the speech service')
    }
  }

  /** One transcription at a time, in the order the segments were spoken. */
  const drain = async () => {
    if (draining) return
    draining = true
    try {
      while (pendingAudio.length) {
        await transcribe(pendingAudio.shift()!)
      }
    } finally {
      draining = false
    }
  }

  vad = await startVad({
    onStart: () => {
      const mode = h.mode()
      diag.mode = mode
      diag.sessions++
      if (mode === 'deaf') return
      // Standing down mid-thought throws the thought away with it. Otherwise
      // held text would surface as the opening of the *next* conversation.
      if (mode === 'wake') assemble.cancel()
      // The barge-in. In guard mode the user has started talking over him, and
      // because the guard threshold is high this is a real interruption rather
      // than leaked playback — so cut him off now, do not wait for the words.
      if (mode === 'guard') {
        const since = speakingSince()
        if (since && Date.now() - since < SELF_GUARD_MS) {
          diag.selfGuarded++
          return
        }
        h.onSpeechStart()
      }
    },
    onEnd: (blob) => {
      pendingAudio.push(blob)
      void drain()
    },
    onLevel: (v) => {
      // Only paint the live level while actually listening for a command, so a
      // dormant reactor stays calm and does not twitch at every room noise.
      const mode = h.mode()
      if (mode !== 'command') return
      // Never over the assembled text. This used to run unconditionally and
      // overwrote a half-built sentence with an ellipsis sixty times a second,
      // so a pause looked like the interface had forgotten what you just said.
      if (assemble.held()) return
      h.onPartial(v > 0.04 ? '…' : '')
    },
    onError: (message) => {
      diag.lastError = 'capture'
      diag.running = false
      h.onError(message)
    },
  })
  diag.running = vad.live()

  // Raise the trigger bar exactly while he speaks. The mode is polled rather
  // than pushed because nothing in the app pushes phase changes here, and a
  // 200ms lag on the echo gate is imperceptible.
  const guardPoll = setInterval(() => {
    const mode = h.mode()
    vad?.setGuard(mode === 'guard')
    // He has stood down — by Escape, by the idle timeout, or by dropping back
    // to the wake word. Anything half-said belonged to a conversation that is
    // over, and letting the hold expire later would open the next one with a
    // fragment of the last.
    if ((mode === 'wake' || mode === 'deaf') && assemble.held()) assemble.cancel()
  }, 200)

  return {
    stop: () => {
      clearInterval(guardPoll)
      assemble.cancel()
      vad?.stop()
      diag.running = false
    },
    live: () => vad?.live() ?? false,
  }
}

/* -------------------------------------------------------------------------- */
/* Browser fallback: SpeechRecognition                                        */
/* -------------------------------------------------------------------------- */

/**
 * The keyless path. Uses the browser's own SpeechRecognition for both detection
 * and transcription, so a student who has configured nothing still gets voice.
 *
 * It is the flakier engine — Chrome throttles it and it can go silent with no
 * event to catch — so a heartbeat watches it and forces a fresh session
 * whenever it stops showing signs of life. That single guard is the difference
 * between "the wake word stopped working halfway through the lesson" and an
 * assistant that keeps listening.
 */
function startBrowserVoice(h: VoiceHandlers): Voice {
  const Ctor =
    (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition
  if (!Ctor) {
    h.onError('This browser has no speech recognition — use Chrome or Edge, or add an ElevenLabs key.')
    return { stop: () => {}, live: () => false }
  }

  let stopped = false
  let running = false
  let rec: any = null
  let settled = ''
  let interim = ''
  let started = false
  let barged = false
  let lastWake = 0
  let lastAlive = Date.now()
  let silenceTimer: ReturnType<typeof setTimeout> | null = null

  /** Same assembly rules as the premium path — a pause is not a full stop. */
  const assemble = makeAssembler({
    emit: (text) => {
      diag.dropped = ''
      diag.accepted++
      diag.holding = ''
      h.onUtterance(text)
    },
    partial: (text) => h.onPartial(text),
  })

  const touch = () => {
    lastAlive = Date.now()
  }

  const clearSilence = () => {
    if (silenceTimer) clearTimeout(silenceTimer)
    silenceTimer = null
  }

  const reset = () => {
    clearSilence()
    settled = ''
    interim = ''
    started = false
    barged = false
  }

  const emit = () => {
    const text = `${settled} ${interim}`.replace(/\s+/g, ' ').trim()
    const mode = h.mode()
    reset()
    if (!text || mode === 'deaf') return
    if (isEcho(text, speakingNow())) {
      drop('echo of his own voice')
      return
    }
    diag.heard = text
    diag.heardAt = Date.now()
    if (mode === 'wake') {
      assemble.cancel()
      if (WAKE.test(text) && Date.now() - lastWake > WAKE_DEBOUNCE) {
        lastWake = Date.now()
        diag.wakes++
        diag.dropped = ''
        diag.accepted++
        h.onWake(afterWake(text))
      } else {
        drop(`heard "${text.slice(-40)}" — not his name`)
      }
      return
    }
    // The recogniser has already endpointed on its own 900ms gap; the assembler
    // decides whether that gap actually ended the thought. `false` because a
    // result only reaches here once the recogniser has gone quiet.
    assemble.feed(text, false)
  }

  const bumpSilence = () => {
    clearSilence()
    // Endpoint on a short quiet gap; the ElevenLabs path tunes this more
    // finely, but a fixed window is plenty for the fallback.
    silenceTimer = setTimeout(emit, 900)
  }

  const onResult = (e: any) => {
    touch()
    const mode = h.mode()
    diag.mode = mode
    if (mode === 'deaf') {
      interim = ''
      return
    }
    let fresh = ''
    interim = ''
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const chunk = e.results[i][0].transcript as string
      if (e.results[i].isFinal) fresh += chunk
      else interim += chunk
    }
    const heard = `${settled}${fresh} ${interim}`.replace(/\s+/g, ' ').trim()
    if (!heard) return
    if (isEcho(`${fresh} ${interim}`, speakingNow())) {
      interim = ''
      return
    }

    if (mode === 'wake') {
      settled += fresh
      if (WAKE.test(heard) && Date.now() - lastWake > WAKE_DEBOUNCE) {
        lastWake = Date.now()
        diag.wakes++
        const trailing = afterWake(heard)
        reset()
        h.onWake(trailing)
      } else if (settled.length > 400) {
        settled = ''
      }
      return
    }

    settled += fresh
    const full = `${settled} ${interim}`.replace(/\s+/g, ' ').trim()
    if (!started || (mode === 'guard' && !barged)) {
      const words = full.split(/\s+/).filter(Boolean).length
      if (mode === 'guard') {
        // An override word cuts through everything below it — "stop" has to
        // work on the first syllable or it is not a stop button.
        if (!OVERRIDE.test(full)) {
          // His own first syllable, same as the premium path. This engine has
          // no energy gate, so without the clock the only defence is the word
          // count below, and a single clear word is exactly what leaks first.
          const since = speakingSince()
          if (since && Date.now() - since < SELF_GUARD_MS) {
            diag.selfGuarded++
            return
          }
          // Two words before this engine believes an interruption. The energy
          // path can be instant because it triggers on loudness the canceller
          // has already had a pass at; here the evidence is a transcript of
          // audio that includes his own playback, and one word of that is not
          // evidence of anything.
          if (words < 2) return
        }
      }
      started = true
      if (mode === 'guard') barged = true
      h.onSpeechStart()
    }
    diag.dropped = ''
    // Show the whole thought, not just the fragment being spoken now — there
    // may be an earlier half of it held by the assembler.
    const carried = assemble.held()
    h.onPartial(carried ? `${carried} ${full}` : full)
    bumpSilence()
  }

  const spin = () => {
    if (stopped || running) return
    rec = new Ctor()
    rec.continuous = true
    rec.interimResults = true
    rec.lang = 'en-GB'
    rec.onstart = () => {
      running = true
      diag.running = true
      diag.sessions++
      touch()
    }
    rec.onresult = onResult
    rec.onerror = (ev: any) => {
      diag.lastError = String(ev.error ?? '')
      if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
        stopped = true
        diag.running = false
        h.onError('Microphone access was refused — voice input is unavailable.')
      }
    }
    rec.onend = () => {
      running = false
      diag.running = false
      touch()
      rec = null
      if (!stopped) setTimeout(spin, 80)
    }
    try {
      rec.start()
    } catch {
      running = false
      setTimeout(spin, 250)
    }
  }

  spin()

  // The heartbeat. If nothing has been heard from the engine for a while it has
  // gone quiet on us — tear it down and build a fresh one.
  const health = setInterval(() => {
    if (stopped) return
    const idle = Date.now() - lastAlive
    diag.idleMs = idle
    if (idle < 15000) return
    diag.restarts++
    try {
      rec?.abort()
    } catch {
      /* already gone */
    }
    rec = null
    running = false
    diag.running = false
    touch()
    spin()
  }, 5000)

  return {
    stop: () => {
      stopped = true
      clearInterval(health)
      clearSilence()
      assemble.cancel()
      diag.running = false
      try {
        rec?.abort()
      } catch {
        /* noop */
      }
    },
    live: () => running,
  }
}



================================================
FILE: src/scene/Core.tsx
================================================
import { useRef, useMemo } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import type { Drive } from './Scene'

/**
 * The reactor.
 *
 * Modelled on the JARVIS: A Second Screen Experience interface rather than on
 * the suit HUD, because that is the thing this app actually is — an assistant
 * you talk to, sitting idle and listening, not a targeting display. That
 * interface is one big COMPLETE ring: a soft teal torus with a dusty, eroded
 * outer edge and a finely textured disc inside it, on near-black. There is no
 * compass, there are no gauges, and nothing is a broken arc.
 *
 * It is drawn as a single camera-facing plane with a polar fragment shader
 * rather than as geometry. Everything here is a function of radius and angle,
 * which is exactly what a shader is good at, and it means the eroded edge is
 * real per-pixel turbulence instead of a displaced mesh pretending to be a
 * ring — which is how the old build ended up with a lumpy sphere.
 */

const vertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const fragment = /* glsl */ `
  uniform vec3  uColor;
  uniform vec3  uHot;
  uniform float uLevel;
  uniform float uPhase;
  uniform float uOpen;
  uniform float uZoom;
  uniform float uIntensity;
  uniform float uStyle;

  varying vec2 vUv;

  // -- value noise + fbm ----------------------------------------------------
  vec2 hash(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
    return -1.0 + 2.0 * fract(sin(p) * 43758.5453123);
  }

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(dot(hash(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0)),
          dot(hash(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0)), u.x),
      mix(dot(hash(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0)),
          dot(hash(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0)), u.x),
      u.y);
  }

  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; i++) {
      v += a * noise(p);
      p *= 2.02;
      a *= 0.5;
    }
    return v;
  }

  // A soft complete circle at radius r0, w wide.
  float band(float r, float r0, float w) {
    return exp(-pow((r - r0) / w, 2.0));
  }

  #define TAU 6.28318530718

  void main() {
    // The shader field is scaled up so the ring sits in the middle of the
    // frame with dark margin around it — the reference disc, not something that
    // fills the screen edge to edge. Angle is scale-invariant, so the erosion
    // pattern is untouched.
    vec2 p = (vUv * 2.0 - 1.0) * uZoom;
    float r = length(p);
    float a = atan(p.y, p.x);

    // Sampling the turbulence on the unit circle rather than on p keeps it
    // continuous across the -pi/pi seam, which a plain atan lookup is not.
    vec2 ring = vec2(cos(a), sin(a));

    // -- the main ring ------------------------------------------------------
    // Its radius wanders on two scales, so the outline is never a clean
    // geometric circle — this dusty, breathing edge is the whole character of
    // the thing. The slow term drifts; the fine term shivers.
    float wob   = fbm(ring * 2.6 + vec2(uPhase * 0.22, 0.0)) * 0.055;
    float grain = fbm(ring * 9.0 - vec2(uPhase * 0.4, 0.0)) * 0.020;
    float R = 0.74 + wob + grain + uLevel * 0.03;

    // Erosion: the outer boundary is eaten away in patches, so the ring reads
    // as something luminous and unstable rather than as a drawn stroke.
    float erode = smoothstep(-0.25, 0.35, fbm(ring * 5.0 + vec2(uPhase * 0.5, 3.0)));

    // -- style ---------------------------------------------------------------
    // Weights on the terms that already exist rather than three shaders or
    // three meshes. Every k below is exactly 1.0 and the body fill is exactly
    // 0.0 at uStyle 0, so 'ring' is the authored look untouched, term for term.
    //
    // 'sphere' fills the interior and lets the outline go soft, which is the
    // whole difference between a body and a drawn circle. 'wire' does the
    // opposite: it keeps only the things that are genuinely lines — the
    // concentric hairlines and the polar weave — and drops the washes and the
    // glow that were filling the space between them.
    float wSphere = clamp(1.0 - abs(uStyle - 1.0), 0.0, 1.0);
    float wWire   = clamp(1.0 - abs(uStyle - 2.0), 0.0, 1.0);

    float kOutline = mix(1.0, 0.45, wSphere) * mix(1.0, 0.70, wWire);
    float kDust    = mix(1.0, 0.30, wSphere) * mix(1.0, 0.80, wWire);
    float kLines   = mix(1.0, 0.35, wSphere) * mix(1.0, 3.00, wWire);
    float kMesh    = mix(1.0, 0.60, wSphere) * mix(1.0, 2.60, wWire);
    float kWash    = mix(1.0, 1.60, wSphere) * mix(1.0, 0.00, wWire);
    float kGlow    = mix(1.0, 2.20, wSphere) * mix(1.0, 0.30, wWire);

    float outer = band(r, R, 0.030) * (0.45 + erode * 0.6);
    // A second, tighter pass just inside gives the ring an inner wall, which is
    // what makes it read as a tube seen slightly from the front.
    float wall  = band(r, R - 0.055, 0.020) * 0.5;
    // A fine bright filament riding the outer edge.
    float edge  = band(r, R + 0.004, 0.007) * (0.5 + uLevel * 0.45);

    // Dust: a scatter of bright motes clinging to the outer edge, densest right
    // at the rim and thinning outward, so the ring dissolves into grains rather
    // than ending at a line. This is the single most reference-accurate detail.
    float speck = fbm(ring * 46.0 + vec2(uPhase * 0.15, 11.0));
    speck = pow(max(speck, 0.0), 3.0);
    float dust = speck * band(r, R + 0.028, 0.055) * (1.4 + uLevel);

    // -- radar sweep --------------------------------------------------------
    // A soft luminous wedge travelling around the ring, leaving a fading wake
    // behind it — the one moving element the eye locks onto. Its wake also
    // rekindles the dust it passes, so the edge glitters in its path.
    float sweepA = mod(uPhase * 0.55, TAU);
    float dA = mod(a - sweepA + TAU + 3.14159, TAU) - 3.14159; // signed, wrapped
    // Both edges eased. A hard step on the leading edge cuts the wake off with
    // a visible radial seam, which reads as a rendering fault rather than as a
    // sweep — it was the one artefact in the whole ring.
    float wake = smoothstep(-2.6, -0.15, dA) * (1.0 - smoothstep(0.0, 0.22, dA));
    float radar = wake * band(r, R - 0.02, 0.075) * (0.55 + uLevel * 0.45);

    // -- concentric hairlines inside ---------------------------------------
    float lines =
        band(r, 0.615, 0.0035) * 0.45
      + band(r, 0.560, 0.0030) * 0.28
      + band(r, 0.470, 0.0035) * 0.36;

    // -- the textured core disc --------------------------------------------
    // Two counter-rotating polar meshes, dense enough to read as a woven
    // membrane rather than as stripes. The counter-rotation keeps it alive
    // without ever resolving into a direction the eye can follow.
    float m1 = (sin(a * 96.0 + uPhase * 0.6) * 0.5 + 0.5)
             * (sin(r * 210.0) * 0.5 + 0.5);
    float m2 = (sin(a * 60.0 - uPhase * 0.4) * 0.5 + 0.5)
             * (sin(r * 150.0 - uPhase) * 0.5 + 0.5);
    float mesh = mix(m1, m2, 0.5);
    float core = smoothstep(0.40, 0.36, r);
    float coreTex = core * (0.04 * kWash + mesh * 0.12 * kMesh) * (0.55 + uLevel * 0.9);
    // The disc's own soft rim.
    float coreEdge = band(r, 0.385, 0.010) * (0.55 + uLevel * 0.5);

    // A slow pulse rippling out through the core, the reactor's heartbeat.
    float pulse = band(r, fract(uPhase * 0.08) * 0.40, 0.020) * core * 0.45;

    // -- inner glow ---------------------------------------------------------
    float bloom = exp(-r * 3.4) * (0.16 + uLevel * 0.34);

    // The one term with no counterpart in the ring: a solid interior out to the
    // wandering rim, so the sphere is lit all the way across instead of being a
    // hoop with a textured disc floating in the middle of it.
    float bodyFill = wSphere * smoothstep(R + 0.02, R - 0.32, r)
                   * (0.10 + uLevel * 0.10);

    float v = (outer + wall + edge + coreEdge) * kOutline
            + dust * kDust
            + radar
            + lines * kLines
            + coreTex + pulse
            + bloom * kGlow
            + bodyFill;

    // The moving highlights run hot; the body of the ring keeps its hue.
    vec3 col = mix(uColor, uHot,
      clamp(edge * 1.3 + radar * 0.7 + pulse * 0.5 + dust * 0.4, 0.0, 1.0));

    // Radial reveal on power-up: the ring assembles from the centre outward.
    v *= smoothstep(0.0, 0.35, uOpen - r * 0.45);

    // Brightness authority for the whole orb, applied last so it scales the
    // finished image rather than any one term. 1.0 is the authored look.
    v *= uIntensity;

    gl_FragColor = vec4(col * v, v);
  }
`

/** The plane's half-width in world units. */
const HALF = 2.7
/** Radius, in the shader's own field units, at which the ring is drawn. */
const RING_R = 0.74
/**
 * Ring diameter as a fraction of the SHORTER viewport dimension.
 *
 * Framing has to be driven by the viewport rather than by a constant, because
 * the plane is a fixed size in world units while the frame is not: the same
 * scale that leaves a comfortable margin on a 16:9 monitor runs the ring off
 * both edges of a portrait window.
 */
const FIT = 0.60

export function Core({ drive }: { drive: Drive }) {
  const mat = useRef<THREE.ShaderMaterial>(null)
  const mesh = useRef<THREE.Mesh>(null)
  const viewport = useThree((s) => s.viewport)

  const uniforms = useMemo(
    () => ({
      uColor: { value: new THREE.Color('#19c4c4') },
      // Not white — a tinted highlight keeps the hue readable once bloom
      // stacks on top, instead of washing the ring out to a grey band.
      uHot: { value: new THREE.Color('#c9fdff') },
      uLevel: { value: 0 },
      uPhase: { value: 0 },
      uOpen: { value: 0 },
      // Field scale, recomputed every frame from the viewport — see below.
      uZoom: { value: 1.2 },
      // Both of these are deliberately identities at their defaults: the ring
      // renders byte for byte as it did before they existed.
      uIntensity: { value: 1 },
      uStyle: { value: 0 },
    }),
    [],
  )

  useFrame((_, dt) => {
    if (!mat.current || !mesh.current) return
    const u = mat.current.uniforms
    const r = drive.reactor

    mesh.current.visible = r.visible
    // Scaling the mesh rather than the shader's field. The ring sits at a fixed
    // radius inside a fixed quad with dark margin around it, so zooming the
    // field out would push the ring past the quad's own edge and cut it off in
    // a square; moving the quad takes the margin along with it.
    mesh.current.scale.setScalar(r.scale)

    const fit = Math.min(viewport.width, viewport.height)
    u.uZoom.value = (RING_R * HALF) / (FIT * 0.5 * fit)
    u.uLevel.value += (drive.level - u.uLevel.value) * Math.min(1, dt * 8)
    // Accumulated, not derived from elapsed time scaled by level — scaling the
    // clock would rewrite all the turbulence that has already happened, and the
    // edge would boil harder the longer the tab had been open. The spin
    // multiplier rides on the same accumulator for the same reason.
    u.uPhase.value += dt * (0.5 + u.uLevel.value * 0.7) * r.spin
    u.uOpen.value += (drive.open - u.uOpen.value) * Math.min(1, dt * 1.6)
    u.uIntensity.value = r.intensity
    u.uStyle.value = r.style
    ;(u.uColor.value as THREE.Color).lerp(r.color, Math.min(1, dt * 2.5))
  })

  return (
    <mesh ref={mesh} frustumCulled={false}>
      {/* One quad. The ring lives entirely in the fragment shader, so there is
          no geometry to tessellate and nothing to displace. */}
      <planeGeometry args={[5.4, 5.4]} />
      <shaderMaterial
        ref={mat}
        uniforms={uniforms}
        vertexShader={vertex}
        fragmentShader={fragment}
        transparent
        blending={THREE.AdditiveBlending}
        depthWrite={false}
      />
    </mesh>
  )
}



================================================
FILE: src/scene/Orbits.tsx
================================================
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { useStore, type OrbitObject } from '../store'
import { BRIDGE_HTTP_URL } from '../config'

/**
 * Images revolving around the reactor.
 *
 * This is JARVIS's shelf: a screenshot he has just taken, a still he generated,
 * the cover of whatever is playing. Each one is a camera-facing plane carried
 * round a tilted circle, which is enough to read as an orbit without any of the
 * cost of real 3D — no lighting, no shadows, no depth sorting to fight.
 *
 * Not one element in here is React. The list changes whenever JARVIS adds or
 * drops an object, and expressing that as JSX would put mounts and unmounts of
 * scene objects on the React render path — the exact thing the Drive object in
 * Scene.tsx exists to avoid, and worse here, because a re-render of this subtree
 * would drop and rebuild every texture in it. So the group is built by hand and
 * reconciled inside useFrame; the steady-state cost of that is one pointer
 * comparison per frame, because the store hands back the same array identity
 * until the list genuinely changes.
 */

/**
 * Paths that are genuinely on this machine's disk, as opposed to app-relative
 * URLs that happen to start with a slash. Mirrors the same test in
 * src/ui/Panels.tsx — the two cannot share it without one of them importing a
 * DOM component into the scene or the other way round, and the list of root
 * directories is the sort of thing that should be changed in both places
 * deliberately anyway.
 */
const DISK_PATH =
  /^\/(Users|home|root|Volumes|Applications|System|Library|private|tmp|var|opt|mnt|media|srv|data)\//

/**
 * A page served over http cannot load `file:///…`, and everything interesting
 * lands on disk as an absolute path. Route those through the bridge, which can
 * read them; leave data: URIs and anything else exactly as given, since the
 * page CSP is the thing deciding what is loadable and it already refuses the
 * rest.
 */
function resolveSrc(src: string): string {
  const path = src.replace(/^file:\/\//, '')
  if (!DISK_PATH.test(path)) return src
  return `${BRIDGE_HTTP_URL}/file?path=${encodeURIComponent(path)}`
}

type Entry = {
  def: OrbitObject
  mesh: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>
  texture: THREE.Texture | null
  /**
   * Accumulated rather than derived from the clock. Deriving it means that
   * changing an object's speed teleports it to wherever the new rate says it
   * should have been by now, which looks like a dropped frame rather than like
   * an object speeding up.
   */
  angle: number
  /** Width over height of the loaded image; 1 until it arrives. */
  aspect: number
  /** A source that failed to load. Warned about once, then left alone. */
  dead: boolean
  /**
   * Bumped on every load. Two sources for one id can be in flight at once —
   * "show me the other photo" while the first is still decoding — and without
   * this the slower of the two wins whichever one was asked for last.
   */
  token: number
}

const DEG = Math.PI / 180
/** Revolutions per minute to radians per second. */
const RPM = (Math.PI * 2) / 60

/**
 * Textures are the only thing here the GPU cannot get back on its own: three
 * caches nothing for us, so an object that comes and goes ten times leaks ten
 * decoded images unless each one is dropped on the way out.
 */
function release(group: THREE.Group, entry: Entry) {
  entry.texture?.dispose()
  entry.mesh.material.dispose()
  group.remove(entry.mesh)
}

export function Orbits() {
  const loader = useMemo(() => new THREE.TextureLoader(), [])
  const group = useMemo(() => new THREE.Group(), [])
  /** One quad, shared by every object — only the scale differs. */
  const geometry = useMemo(() => new THREE.PlaneGeometry(1, 1), [])
  const entries = useMemo(() => new Map<string, Entry>(), [])
  /** Last list identity seen, so the reconcile below is skipped when idle. */
  const seen = useMemo<{ list: OrbitObject[] | null }>(() => ({ list: null }), [])

  useEffect(() => {
    return () => {
      for (const entry of entries.values()) release(group, entry)
      entries.clear()
      geometry.dispose()
    }
  }, [entries, geometry, group])

  function attach(entry: Entry, src: string) {
    const mine = ++entry.token
    entry.dead = false
    loader.load(
      resolveSrc(src),
      (texture) => {
        // The list may have moved on while the image was in flight.
        if (entry.token !== mine || entries.get(entry.def.id) !== entry) {
          texture.dispose()
          return
        }
        texture.colorSpace = THREE.SRGBColorSpace
        entry.texture?.dispose()
        entry.texture = texture
        const image = texture.image as { width?: number; height?: number }
        entry.aspect =
          image?.width && image?.height ? image.width / image.height : 1
        entry.mesh.material.map = texture
        entry.mesh.material.needsUpdate = true
        entry.mesh.visible = true
      },
      undefined,
      () => {
        if (entry.token !== mine) return
        // One line, once. A bad path is a fact about the request, not a reason
        // to take the scene down, so the entry simply never becomes visible.
        entry.dead = true
        console.warn('[jarvis] orbit image failed to load', entry.def.id, src)
      },
    )
  }

  function spawn(def: OrbitObject): Entry {
    const material = new THREE.MeshBasicMaterial({
      transparent: true,
      opacity: def.opacity,
      // Nothing in this scene writes depth — the reactor is additive — so the
      // orbits are ordered by the renderer's own back-to-front pass, which is
      // exactly the reading we want: an object behind the orb gets the orb's
      // glow laid over it, one in front covers it.
      depthWrite: false,
      toneMapped: false,
    })
    const mesh = new THREE.Mesh(geometry, material)
    // Hidden until its texture lands, so a slow load is an object that has not
    // arrived yet rather than a white rectangle in orbit.
    mesh.visible = false
    mesh.frustumCulled = false
    group.add(mesh)
    return {
      def,
      mesh,
      texture: null,
      angle: def.phase * DEG,
      aspect: 1,
      dead: false,
      token: 0,
    }
  }

  function sync(list: OrbitObject[]) {
    const alive = new Set<string>()
    for (const def of list) {
      alive.add(def.id)
      const entry = entries.get(def.id)
      if (!entry) {
        // Registered before the load starts, since the callback identifies
        // itself by looking itself up in here.
        const created = spawn(def)
        entries.set(def.id, created)
        attach(created, def.src)
        continue
      }
      // Replacing an id keeps the object on screen and swaps what it is showing
      // rather than blinking it out and back in — but only the source is worth
      // reloading for, and a re-stated phase is a request to reposition.
      if (entry.def.src !== def.src) attach(entry, def.src)
      if (entry.def.phase !== def.phase) entry.angle = def.phase * DEG
      entry.def = def
    }
    for (const [id, entry] of entries) {
      if (alive.has(id)) continue
      release(group, entry)
      entries.delete(id)
    }
  }

  useFrame((state, dt) => {
    const { orbits } = useStore.getState().ui
    if (orbits !== seen.list) {
      seen.list = orbits
      sync(orbits)
    }
    if (entries.size === 0) return

    /**
     * Both conversions come off the live viewport rather than off a constant,
     * so a window resize reframes the orbits the same way it reframes the ring.
     * `fit` is the shorter axis in world units and `perPx` is what one CSS
     * pixel is worth out at the reactor's plane.
     */
    const fit = Math.min(state.viewport.width, state.viewport.height)
    const perPx = state.viewport.width / state.size.width

    for (const entry of entries.values()) {
      if (entry.dead || !entry.texture) continue
      const def = entry.def
      entry.angle += dt * def.speed * RPM

      // The radius is read as a share of the frame's shorter axis in the same
      // sense as Core's FIT, which is a diameter: radius 0.6 therefore puts the
      // object exactly on the reactor's own ring, and anything above that is
      // outside it. That correspondence is the whole point of the units.
      const distance = def.radius * fit * 0.5
      const tilt = def.tilt * DEG
      const x = Math.cos(entry.angle) * distance
      const y = Math.sin(entry.angle) * distance
      // Tilting the circle about the screen's horizontal axis trades height for
      // depth, so the path flattens into an ellipse and the far half of it
      // genuinely passes behind the orb.
      entry.mesh.position.set(x, y * Math.cos(tilt), y * Math.sin(tilt))

      // `size` is the longer edge in CSS pixels, so the image keeps its own
      // proportions instead of being squashed into a square.
      const span = def.size * perPx
      const wide = entry.aspect >= 1
      entry.mesh.scale.set(
        wide ? span : span * entry.aspect,
        wide ? span / entry.aspect : span,
        1,
      )
      // Billboarded off the camera's own orientation rather than by lookAt, so
      // the planes stay parallel to the screen instead of each one turning to
      // face a slightly different point.
      entry.mesh.quaternion.copy(state.camera.quaternion)
      entry.mesh.material.opacity = def.opacity
    }
  })

  return <primitive object={group} />
}



================================================
FILE: src/scene/Particles.tsx
================================================
import { useRef, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { Drive } from './Scene'

/**
 * A shell of points around the core. Each one drifts on its own orbit and gets
 * pushed outward by loudness, so the whole cloud expands when JARVIS speaks.
 */

const COUNT = 4000

const vertex = /* glsl */ `
  uniform float uTime;
  uniform float uLevel;
  uniform float uSize;

  attribute float aSeed;
  attribute float aRadius;

  varying float vAlpha;

  void main() {
    float t = uTime * (0.06 + aSeed * 0.05);

    // Rotate each point about Y at its own rate — cheap parallax.
    float c = cos(t), s = sin(t);
    vec3 p = vec3(position.x * c - position.z * s, position.y, position.x * s + position.z * c);

    // Loudness pushes the shell out and adds a little jitter.
    float push = 1.0 + uLevel * 0.35 + sin(uTime * 2.0 + aSeed * 12.0) * 0.02;
    p *= push;

    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;

    // Fade the far side so the cloud reads as volumetric, and thin it out
    // toward the outer edge of the shell.
    //
    // The range is the actual geometry: the camera sits 6.2 out and the shell
    // spans 1.9 to 4.5, so view depth runs from about -1.7 at the front to
    // -10.7 at the back. The old window closed at -3.5, which put nine tenths
    // of the cloud at alpha zero while still shading and rasterising every one
    // of those points.
    vAlpha = smoothstep(-11.5, -2.5, mv.z)
           * (0.30 + uLevel * 0.35)
           * (1.0 - aRadius * 0.55);

    // Perspective-correct sizing. The constant is tuned for the default 6-unit
    // camera distance — bigger values make the cloud read as fog, not points.
    gl_PointSize = uSize * (1.0 + uLevel * 0.7) * (13.0 / -mv.z);
  }
`

const fragment = /* glsl */ `
  uniform vec3 uColor;
  uniform float uIntensity;
  varying float vAlpha;

  void main() {
    // Round, soft-edged points.
    vec2 d = gl_PointCoord - 0.5;
    float r = length(d);
    if (r > 0.5) discard;
    float falloff = 1.0 - smoothstep(0.0, 0.5, r);
    // The dust belongs to the orb: turning the reactor down and leaving its own
    // atmosphere at full brightness reads as a bug, not as a dimmer.
    gl_FragColor = vec4(uColor, vAlpha * falloff * uIntensity);
  }
`

export function Particles({ drive }: { drive: Drive }) {
  const mat = useRef<THREE.ShaderMaterial>(null)
  const pts = useRef<THREE.Points>(null)

  const { positions, seeds, radii } = useMemo(() => {
    const positions = new Float32Array(COUNT * 3)
    const seeds = new Float32Array(COUNT)
    const radii = new Float32Array(COUNT)
    for (let i = 0; i < COUNT; i++) {
      // Even distribution on a sphere, then jittered into a shell.
      const u = Math.random() * 2 - 1
      const theta = Math.random() * Math.PI * 2
      const r = Math.sqrt(1 - u * u)
      const radius = 1.9 + Math.pow(Math.random(), 2) * 2.6
      positions[i * 3] = Math.cos(theta) * r * radius
      positions[i * 3 + 1] = u * radius
      positions[i * 3 + 2] = Math.sin(theta) * r * radius
      seeds[i] = Math.random()
      radii[i] = (radius - 1.9) / 2.6
    }
    return { positions, seeds, radii }
  }, [])

  const uniforms = useMemo(
    () => ({
      uTime: { value: 0 },
      uLevel: { value: 0 },
      uSize: { value: 3.4 },
      uColor: { value: new THREE.Color('#00e5ff') },
      uIntensity: { value: 1 },
    }),
    [],
  )

  useFrame((state, dt) => {
    if (!mat.current || !pts.current) return
    const u = mat.current.uniforms
    pts.current.visible = drive.reactor.visible
    u.uIntensity.value = drive.reactor.intensity
    u.uTime.value = state.clock.elapsedTime
    u.uLevel.value += (drive.level - u.uLevel.value) * Math.min(1, dt * 6)
    ;(u.uColor.value as THREE.Color).lerp(drive.color, Math.min(1, dt * 3))
  })

  // Each point's own orbit runs at a constant per-particle rate, so unlike the
  // core the shader can take the clock directly — nothing here rescales time by
  // a value that changes. Culling, though, is off for the same reason as the
  // core: loudness pushes the shell out past its authored radius.
  return (
    <points ref={pts} frustumCulled={false}>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          args={[positions, 3]}
        />
        <bufferAttribute attach="attributes-aSeed" args={[seeds, 1]} />
        <bufferAttribute attach="attributes-aRadius" args={[radii, 1]} />
      </bufferGeometry>
      <shaderMaterial
        ref={mat}
        uniforms={uniforms}
        vertexShader={vertex}
        fragmentShader={fragment}
        transparent
        blending={THREE.AdditiveBlending}
        depthWrite={false}
      />
    </points>
  )
}



================================================
FILE: src/scene/Scene.tsx
================================================
import { useMemo } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import {
  EffectComposer,
  Bloom,
  ChromaticAberration,
  Vignette,
  Noise,
} from '@react-three/postprocessing'
import { BlendFunction } from 'postprocessing'
import * as THREE from 'three'
import { Core } from './Core'
import { Particles } from './Particles'
import { Orbits } from './Orbits'
import { useStore, phaseColor, accentFor, type Phase } from '../store'

/** Rings spin harder while JARVIS is working — reads as effort. */
const spinFor: Record<Phase, number> = {
  offline: 0.08, // barely turning — the machine is off
  boot: 3.2,
  dormant: 0.25,
  waking: 4.5,
  listening: 1.1,
  thinking: 2.8,
  tooling: 3.6,
  speaking: 1.4,
}

/**
 * Surface displacement amplitude. Both states where nothing is happening get
 * the calm figure: 'offline' is the quietest moment in the whole piece — the
 * reactor hasn't been powered on yet — so it must not be the most agitated
 * thing on screen.
 */
/*
 * Much lower than they were. At 0.13/0.26 on a unit sphere the displacement is
 * a quarter of the radius, which is not a reactor breathing — it is a potato.
 * The reference core is a clean circle whose surface only shimmers; the drama
 * belongs to the instrument rings around it, not to the silhouette.
 */
const AMP_CALM = 0.035
const AMP_LIVE = 0.085

/**
 * Everything the three children animate from, in one mutable object.
 *
 * These used to be render-time props, which had two consequences. The scene
 * subscribed to mic level, so the entire r3f tree reconciled sixty times a
 * second for numbers that never leave useFrame; and because they were only
 * delivered on a re-render, they were delivered late or — before the analyser
 * starts and `level` is a constant zero — not at all, which is why the ignition
 * screen never picked up its own spin rate.
 *
 * Nothing here belongs in React state. The scene is updated by mutation and
 * React only ever mounts it: Rig writes this object once per frame, the
 * children read it in their own useFrame. Children subscribe to the frame loop
 * before their parent does, so they are reading the previous frame's values —
 * one frame of lag on quantities that are all lerped anyway, and invisible.
 */
export type Drive = {
  color: THREE.Color
  /** 0..1 smoothed loudness, with an idle breath under it. */
  level: number
  /** Rotation multiplier for the drifting dust. */
  spin: number
  /** Target displacement amplitude for the core surface. */
  amp: number
  /** 0..1 power-up reveal — the ring assembles outwards from the centre. */
  open: number
  /**
   * The reactor slice of the ui state, already resolved and smoothed.
   *
   * Everything here is a no-op at UI_DEFAULTS: colour follows the phase exactly
   * as it always did, and the three multipliers sit at one.
   */
  reactor: {
    /** ui.reactor.color if set, otherwise the accent. */
    color: THREE.Color
    scale: number
    intensity: number
    /** Multiplier on the ring's own rotation rate. */
    spin: number
    /** 0 ring, 1 sphere, 2 wire — a number because it ends up in a uniform. */
    style: number
    visible: boolean
  }
}

/**
 * A colour target that only re-parses when the string actually changes.
 *
 * The colours in the ui slice are arbitrary CSS written by JARVIS, and
 * THREE.Color.set logs a warning for anything it cannot parse. Setting one
 * unconditionally per frame turns a single typo into sixty console lines a
 * second, which drowns everything else out during a demo.
 */
type Tint = { key: string; color: THREE.Color }

function aim(tint: Tint, css: string): THREE.Color {
  if (tint.key !== css) {
    tint.key = css
    tint.color.set(css)
  }
  return tint.color
}

const STYLE_INDEX = { ring: 0, sphere: 1, wire: 2 } as const

function Rig() {
  const drive = useMemo<Drive>(
    () => ({
      color: new THREE.Color(phaseColor.offline),
      level: 0,
      spin: spinFor.offline,
      amp: AMP_CALM,
      open: 0,
      reactor: {
        color: new THREE.Color(phaseColor.offline),
        scale: 1,
        intensity: 1,
        spin: 1,
        style: STYLE_INDEX.ring,
        visible: true,
      },
    }),
    [],
  )
  const target = useMemo<Tint>(() => ({ key: '', color: new THREE.Color() }), [])
  const reactorTarget = useMemo<Tint>(
    () => ({ key: '', color: new THREE.Color() }),
    [],
  )

  useFrame((state, dt) => {
    // Read imperatively rather than subscribing — see the note on Drive.
    const { phase, level, ui } = useStore.getState()

    // accentFor owns the accent -> palette -> phase resolution order. The scene
    // asking the store for the answer rather than working it out again is what
    // keeps the orb and the HUD from ever disagreeing about the colour.
    const accent = accentFor(phase, ui)
    drive.color.lerp(aim(target, accent), Math.min(1, dt * 2.5))

    const r = ui.reactor
    drive.reactor.color.lerp(
      aim(reactorTarget, r.color ?? accent),
      Math.min(1, dt * 2.5),
    )
    // Smoothed rather than assigned, so "make it twice the size" grows into
    // place instead of snapping. The style is the exception: it is a mode, and
    // easing between two of them would drag the picture through the third.
    const k = Math.min(1, dt * 5)
    drive.reactor.scale += (r.scale - drive.reactor.scale) * k
    drive.reactor.intensity += (r.intensity - drive.reactor.intensity) * k
    drive.reactor.spin += (r.spin - drive.reactor.spin) * k
    drive.reactor.style = STYLE_INDEX[r.style] ?? STYLE_INDEX.ring
    drive.reactor.visible = r.visible

    drive.spin += (spinFor[phase] - drive.spin) * Math.min(1, dt * 2)
    drive.amp = phase === 'dormant' || phase === 'offline' ? AMP_CALM : AMP_LIVE
    // Held shut until the reactor is powered on, so the ring builds itself out
    // of the centre on the ignition click rather than simply appearing.
    drive.open = phase === 'offline' ? 0.28 : phase === 'boot' ? 0.7 : 1.6

    // Idle breathing so the orb is never completely still.
    const idle = phase === 'offline' ? 0.02 : phase === 'dormant' ? 0.05 : 0.12
    const breathe =
      (Math.sin(state.clock.elapsedTime * 0.9) * 0.5 + 0.5) * idle
    const want = Math.max(level, breathe)
    drive.level += (want - drive.level) * Math.min(1, dt * 9)

    // Slow drift on the camera keeps handheld-ish life in the shot.
    const t = state.clock.elapsedTime
    state.camera.position.x = Math.sin(t * 0.13) * 0.35
    state.camera.position.y = Math.cos(t * 0.17) * 0.22
    state.camera.lookAt(0, 0, 0)
  })

  // Nothing in here is lit: both the core and the dust are raw ShaderMaterials,
  // which do not read the light list. The scene therefore has no lights at all.
  //
  // The tilted gyro rings that used to sit here are gone. Steeply tilted arcs
  // crossing in front of a complete circle do not read as depth — they read as
  // scratches on the lens, and as broken circles in a design whose whole
  // subject is one unbroken one.
  return (
    <>
      <Core drive={drive} />
      <Particles drive={drive} />
      <Orbits />
    </>
  )
}

export function Scene() {
  return (
    <Canvas
      className="scene"
      camera={{ position: [0, 0, 6.2], fov: 45 }}
      gl={{ antialias: true, alpha: true }}
      dpr={[1, 2]}
    >
      <Rig />
      {/*
        multisampling={0} on purpose. The default is 8, which allocates a
        half-float MSAA target — at dpr 2 that is a 3200x1800 buffer — and there
        is not one polygon edge in this scene for it to smooth: everything is
        additive blobs, point sprites and lines, all of which are already
        soft-edged by their own falloff and then blurred again by bloom.

        Tone mapping is also deliberate, if less obviously so. EffectComposer
        forces gl.toneMapping to NoToneMapping while it is mounted (there is no
        prop for it), so the additive output clips instead of rolling off. That
        hard clip to white is the neon look this piece wants — the sweep and the
        rim are meant to blow out. If you ever want the filmic roll-off back,
        add a <ToneMapping mode={ToneMappingMode.ACES_FILMIC} /> effect at the
        end of this chain rather than touching the renderer.
      */}
      <EffectComposer multisampling={0}>
        {/* Bloom is what turns additive lines into "hologram". */}
        <Bloom
          intensity={1.15}
          // A higher threshold keeps the mid-tones intact so the orb doesn't
          // flatten into a solid white disc.
          luminanceThreshold={0.22}
          luminanceSmoothing={0.85}
          mipmapBlur
          radius={0.72}
        />
        <ChromaticAberration
          offset={new THREE.Vector2(0.0009, 0.0012)}
          radialModulation={false}
          modulationOffset={0}
        />
        <Noise opacity={0.035} blendFunction={BlendFunction.OVERLAY} />
        <Vignette eskil={false} offset={0.22} darkness={0.95} />
      </EffectComposer>
    </Canvas>
  )
}



================================================
FILE: src/ui/Blades.tsx
================================================
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { useStore, type Blade } from '../store'
import { BRIDGE_HTTP_URL } from '../config'
import { sanitisePanelHtml } from './sanitise'
import { frameSpan, peaceScroll, pinchCount } from '../lib/hands'
import * as camera from '../lib/camera'

/**
 * The blades.
 *
 * This file used to be six slivers of light raking across the frame while a
 * tool ran — pure atmosphere, nothing you could read. That effect is still
 * here, at the bottom, because it is still the right answer to "something is
 * happening". But the name now belongs to the surface it was decorating.
 *
 * A panel is a card you glance at while listening: a figure, three headlines, a
 * status line. A blade is the thing you actually look at. The distinction is
 * not styling, it is geometry — an article you are meant to READ needs a column
 * of a particular width and a height you can scroll, and no amount of care
 * makes that work inside a 320px card stacked beside the reactor. So blades own
 * their size, they stack instead of replacing one another, and the user can
 * pull an older one forward or throw one to full screen.
 *
 * The hard problem a blade solves is that most of the web refuses to be shown.
 * X-Frame-Options and frame-ancestors stop an article being framed, CORS stops
 * the page fetching it, and hotlink protection stops even its images loading.
 * All three are rules the origin server enforces against the *browser*, so the
 * bridge takes the browser out of it: it fetches server-side and serves the
 * result from localhost, and at that point the document in the iframe is ours.
 *
 * Nothing in this file is a special case for a particular site, and nothing
 * here sniffs a file extension. The model asks `probe_url` what a thing is and
 * says what it wants shown; this only knows how to show it.
 */

/* ------------------------------------------------------------------ sources */

/**
 * Paths that are genuinely on this machine's disk, as opposed to app-relative
 * URLs that happen to start with a slash. Mirrors the test in sanitise.ts and
 * Orbits.tsx — the list of root directories is the sort of thing that should be
 * changed in each place deliberately.
 */
const DISK_PATH =
  /^\/(Users|home|root|Volumes|Applications|System|Library|private|tmp|var|opt|mnt|media|srv|data)\//

/** Route a source through the bridge, which is the only origin that can
 *  actually fetch it — and the only one the page CSP will load from. */
function viaBridge(raw: string, route: 'img' | 'media'): string {
  const src = String(raw ?? '').trim()
  if (!src) return ''
  const path = src.replace(/^file:\/\//, '')
  if (DISK_PATH.test(path)) {
    return `${BRIDGE_HTTP_URL}/file?path=${encodeURIComponent(path)}`
  }
  if (!/^https?:\/\//i.test(src)) return src
  if (src.startsWith(`${BRIDGE_HTTP_URL}/`)) return src
  return `${BRIDGE_HTTP_URL}/${route}?url=${encodeURIComponent(src)}`
}

/** A whole document, rendered by the bridge so it can be framed at all. */
const pageUrl = (url: string, mode: 'reader' | 'live') =>
  `${BRIDGE_HTTP_URL}/page?mode=${mode}&url=${encodeURIComponent(url)}`

/**
 * The three embed hosts, and only these.
 *
 * Same closed list as the panel sanitiser, for the same reason: YouTube and
 * Vimeo will not hand over the media file, so an iframe is the only way to play
 * a result inline, and the trade for that is that the host list does not grow.
 */
function embedUrl(raw: string): string | null {
  let url: URL
  try {
    url = new URL(raw)
  } catch {
    return null
  }
  const host = url.hostname.toLowerCase().replace(/^(?:www|m|music)\./, '')
  const id = (s: string) => (/^[\w-]{6,20}$/.test(s) ? s : null)

  if (host === 'youtube.com' && url.pathname === '/watch') {
    const v = id(url.searchParams.get('v') ?? '')
    return v && `https://www.youtube-nocookie.com/embed/${v}`
  }
  if (host === 'youtu.be') {
    const v = id(url.pathname.slice(1))
    return v && `https://www.youtube-nocookie.com/embed/${v}`
  }
  if (host === 'youtube-nocookie.com' && /^\/embed\/[\w-]+/.test(url.pathname)) return url.href
  if (host === 'vimeo.com') {
    const v = url.pathname.split('/').filter(Boolean)[0] ?? ''
    return /^\d+$/.test(v) ? `https://player.vimeo.com/video/${v}` : null
  }
  if (host === 'player.vimeo.com' && /^\/video\/\d+/.test(url.pathname)) return url.href
  return null
}

/* --------------------------------------------------------------------- body */

/**
 * What goes inside a blade.
 *
 * Every iframe is sandboxed. `allow-same-origin` is deliberately absent from
 * the proxied-page case: that document is served from the bridge's own origin —
 * the one origin permitted to open the agent socket — so granting it
 * same-origin would let a page JARVIS found on the web reach that socket. It
 * does not need it. It is being read, not run.
 */
/**
 * The live camera, on screen.
 *
 * Holding the camera for as long as the blade is open does two jobs. It shows
 * the user what JARVIS can see, which is the honest way to run a camera; and it
 * starts the rolling buffer, which is the only reason "what did I just do" can
 * ever be answered — a question that cannot be satisfied by starting to record
 * at the moment it is asked.
 *
 * Mirrored here and only here. A person expects their own image to behave like
 * a reflection, so the preview is flipped for them; the frames handed to the
 * model are not, because a label held up to the lens has to arrive the right
 * way round.
 */
const CameraView = memo(function CameraView() {
  const el = useRef<HTMLVideoElement>(null)
  const [failed, failed_] = useState<string | null>(null)

  useEffect(() => {
    let held = false
    let gone = false
    void camera
      .holdCamera()
      .then((source) => {
        if (gone) {
          camera.releaseCamera()
          return
        }
        held = true
        camera.startBuffer()
        if (el.current && source.srcObject) el.current.srcObject = source.srcObject
      })
      .catch((err: DOMException) =>
        failed_(
          err?.name === 'NotAllowedError'
            ? 'Camera access is not permitted.'
            : `The camera could not be opened: ${err?.message ?? err}`,
        ),
      )
    return () => {
      gone = true
      if (held) camera.releaseCamera()
    }
  }, [])

  if (failed) return <p className="bl-note">{failed}</p>
  return <video ref={el} className="bl-camera" autoPlay playsInline muted />
})

const Body = memo(function Body({ blade }: { blade: Blade }) {
  if (blade.kind === 'camera') return <CameraView />

  if (blade.kind === 'article' && blade.url) {
    return (
      <iframe
        className="bl-frame"
        src={pageUrl(blade.url, blade.mode ?? 'reader')}
        // allow-scripts WITHOUT allow-same-origin. That combination is the
        // point: the page runs in an opaque origin, so the one script the
        // bridge injects can move the document's own scroll position and can
        // reach nothing of ours — not this origin, not the agent socket. Adding
        // allow-same-origin would hand a page found on the web the keys.
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        title={blade.title}
      />
    )
  }

  if (blade.kind === 'embed' && blade.url) {
    const embed = embedUrl(blade.url)
    if (!embed) return <p className="bl-note">That video link could not be played.</p>
    return (
      <iframe
        className="bl-frame"
        src={embed}
        // A player genuinely needs scripts and its own origin. Nothing that
        // reaches the room the user is sitting in is granted.
        sandbox="allow-scripts allow-same-origin allow-presentation"
        allow="accelerometer; encrypted-media; picture-in-picture; fullscreen"
        referrerPolicy="no-referrer"
        allowFullScreen
        title={blade.title}
      />
    )
  }

  if (blade.kind === 'video' && blade.url) {
    return (
      <video
        className="bl-video"
        src={viaBridge(blade.url, 'media')}
        controls
        playsInline
        preload="metadata"
      />
    )
  }

  if (blade.kind === 'image' && blade.url) {
    return <img className="bl-image" src={viaBridge(blade.url, 'img')} alt={blade.title} />
  }

  if (blade.kind === 'gallery') {
    return (
      <div className="bl-gallery">
        {(blade.images ?? []).map((src, i) => (
          <img key={`${src}-${i}`} className="bl-thumb" src={viaBridge(src, 'img')} alt="" />
        ))}
      </div>
    )
  }

  if (blade.kind === 'markup' && blade.html) {
    // Model-authored markup gets exactly the treatment panel markup gets.
    // There is one sanitiser, and this is it.
    return (
      <div
        className="bl-markup p-body"
        dangerouslySetInnerHTML={{ __html: sanitisePanelHtml(blade.html) }}
      />
    )
  }

  return <p className="bl-note">Nothing to show.</p>
})

/* -------------------------------------------------------------------- card */

function Card({
  blade,
  depth,
  focused,
  expanded,
  onFocus,
  onExpand,
  onClose,
}: {
  blade: Blade
  /** 0 is front-most. Drives the offset and the dimming behind it. */
  depth: number
  focused: boolean
  expanded: boolean
  onFocus: () => void
  onExpand: () => void
  onClose: () => void
}) {
  /** Size the user has dragged this blade to, overriding the class preset. */
  const [size, setSize] = useState<{ w: number; h: number } | null>(null)
  /** Where the user has dragged it, relative to its slot. */
  const [pos, setPos] = useState({ x: 0, y: 0 })
  const shell = useRef<HTMLDivElement>(null)
  const body = useRef<HTMLDivElement>(null)

  /**
   * Scroll whatever this blade is showing.
   *
   * Two destinations, because a blade holds two different kinds of thing. Its
   * own overflow for markup and galleries; a postMessage for an article, since
   * an iframe is a separate document that the parent cannot scroll directly —
   * see the shim in bridge/page.mjs.
   */
  const scrollContent = (dy: number) => {
    const el = body.current
    if (!el) return
    const frame = el.querySelector('iframe')
    if (frame?.contentWindow) {
      frame.contentWindow.postMessage({ jarvis: 'scroll', dy }, '*')
    } else {
      el.scrollTop += dy
    }
  }

  /**
   * Drag and resize both listen on `window`, and that is the whole trick.
   *
   * The obvious implementations do not work by hand. framer-motion's own drag
   * tracks the pointer through internals we cannot reach, and the resize grip
   * originally listened on the grip element — but the hand controller aims its
   * synthetic events with elementFromPoint, and one pixel into a drag the
   * element under the cursor is no longer the grip. So resizing by hand died on
   * the first frame, and dragging never started at all.
   *
   * Listening on window fixes both for free: a synthetic event dispatched at
   * whatever is under the cursor still bubbles to window, so these handlers see
   * a hand and a mouse identically. Which is the property the gesture layer was
   * designed around — one interaction, not two implementations of it.
   */
  const grab = (
    e: React.PointerEvent,
    onMove: (dx: number, dy: number) => void,
  ) => {
    e.preventDefault()
    e.stopPropagation()
    const sx = e.clientX
    const sy = e.clientY
    let baseX = sx
    let baseY = sy
    let dx = 0
    let dy = 0

    const move = (ev: PointerEvent) => {
      /**
       * Both hands pinching means this is not a drag.
       *
       * One pinch is a grab. Two is somebody doing something two-handed, and
       * whichever hand happened to press first should not be hauling the blade
       * around underneath it — the result is a blade that lurches away while
       * you are trying to do something else with both hands.
       *
       * Suppressed by re-anchoring rather than by returning early. A plain
       * return would leave the origin where the press began, so the moment one
       * hand released, the blade would leap by however far the other hand had
       * travelled in the meantime. Moving the origin with the hand keeps the
       * offset constant, so letting go of one hand simply resumes from here.
       */
      if (ev.pointerType === 'touch' && pinchCount() > 1) {
        baseX = ev.clientX - dx
        baseY = ev.clientY - dy
        return
      }
      dx = ev.clientX - baseX
      dy = ev.clientY - baseY
      onMove(dx, dy)
    }
    const done = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', done)
      window.removeEventListener('pointercancel', done)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', done)
    window.addEventListener('pointercancel', done)
  }

  const onHeadDown = (e: React.PointerEvent) => {
    // Buttons live in the header too; starting a drag from one would mean the
    // click never lands.
    if ((e.target as HTMLElement).closest('button')) return
    if (!focused) onFocus()
    if (expanded) return
    const from = { ...pos }
    grab(e, (dx, dy) => setPos({ x: from.x + dx, y: from.y + dy }))
  }

  /**
   * Pinch anywhere on a blade to grab it.
   *
   * This used to scroll, and moving a blade was possible only by hitting the
   * header — a strip 31 pixels tall. Asking someone to land a hand cursor on 31
   * pixels is not an interaction, and since a pinch on the body scrolled
   * instead, there was in practice no way to move a blade by hand at all.
   *
   * Grabbing is also what people try first: you see a thing and reach for it.
   * So a pinch anywhere picks the blade up, and scrolling moves to a pose that
   * is deliberate and hard to make by accident — two fingers, see the effect
   * below. Only for 'touch', which is what the gesture layer dispatches; a mouse
   * keeps its wheel and its ability to select text.
   */
  const onBodyDown = (e: React.PointerEvent) => {
    if (e.pointerType !== 'touch') return
    if (!focused) onFocus()
    if (expanded) return
    const from = { ...pos }
    grab(e, (dx, dy) => setPos({ x: from.x + dx, y: from.y + dy }))
  }

  /**
   * Two fingers up, moved up or down, scrolls the front blade.
   *
   * Reads a distance from hands.ts and decides here that it means scrolling —
   * the tracker publishes the pose, not the consequence.
   */
  useEffect(() => {
    if (!focused) return
    let raf = 0
    let last: number | null = null
    const tick = () => {
      raf = requestAnimationFrame(tick)
      const travelled = peaceScroll()
      if (travelled === null) {
        last = null
        return
      }
      if (last === null) {
        last = travelled
        return
      }
      // Inverted and amplified: pulling your hand up moves you down the page,
      // and a hand does not have the travel a scroll wheel does.
      scrollContent((last - travelled) * 2.4)
      last = travelled
    }
    tick()
    return () => cancelAnimationFrame(raf)
  }, [focused])

  /**
   * Frame the blade with both hands to resize it.
   *
   * Index up, thumb out, one hand either side — the rectangle people already
   * mime when they frame a shot. Pull the corners apart and the blade grows;
   * bring them together and it shrinks; lean toward the camera and it grows
   * too, because leaning in enlarges everything about the hands including the
   * gap between them.
   *
   * This replaced a two-handed pinch, which read well on paper and collided
   * badly in practice: a pinch is how you GRAB a blade, so two of them meant
   * two hands each trying to pick something up while also asking to resize it.
   * The framing pose collides with nothing, which is most of why it is right.
   *
   * The measurement arrives as a plain distance; that it means a resize is
   * decided here. Only the focused blade, and never while expanded, where the
   * size is the entire point of the state.
   */
  useEffect(() => {
    if (!focused || expanded) return
    let raf = 0
    let from: { span: number; w: number; h: number } | null = null
    const tick = () => {
      raf = requestAnimationFrame(tick)
      const span = frameSpan()
      if (span === null) {
        from = null
        return
      }
      const box = shell.current?.getBoundingClientRect()
      if (!box) return
      if (!from) {
        // Both hands have just closed. Anchor on the size as it is now.
        from = { span, w: box.width, h: box.height }
        return
      }
      // Guard the divisor: hands almost touching would send the scale to
      // infinity and the blade off the screen in one frame.
      const k = span / Math.max(from.span, 40)
      setSize({
        w: Math.max(280, Math.min(window.innerWidth * 0.96, from.w * k)),
        h: Math.max(180, Math.min(window.innerHeight * 0.94, from.h * k)),
      })
    }
    tick()
    return () => cancelAnimationFrame(raf)
  }, [focused, expanded])

  const onGrip = (e: React.PointerEvent) => {
    const box = shell.current?.getBoundingClientRect()
    if (!box) return
    const from = { w: box.width, h: box.height }
    grab(e, (dx, dy) =>
      setSize({
        w: Math.max(280, Math.min(window.innerWidth * 0.96, from.w + dx)),
        h: Math.max(180, Math.min(window.innerHeight * 0.94, from.h + dy)),
      }),
    )
  }

  /**
   * Resize from the bottom-right grip.
   *
   * Pointer capture rather than window listeners: the pointer spends most of a
   * resize over an <iframe>, and an iframe swallows mousemove from the parent
   * document entirely. Without capture the blade stops resizing the instant the
   * cursor crosses into the article it is showing, which is precisely where it
   * always crosses.
   */
  return (
    /**
     * Two elements, because two different things want the transform.
     *
     * The outer one carries the depth offset — the small lift and scale that
     * makes the stack read as objects rather than as a list. The inner one is
     * what the user drags. Framer owns `transform` on anything it animates, so
     * with both jobs on one element the drag and the stack animation overwrite
     * each other every frame and the blade jitters back to its slot.
     */
    <motion.div
      className="bl-slot"
      initial={{ opacity: 0, y: 26, scale: 0.96, filter: 'blur(6px)' }}
      animate={{
        opacity: expanded || depth === 0 ? 1 : Math.max(0.3, 1 - depth * 0.24),
        y: expanded ? 0 : depth * -13,
        x: expanded ? 0 : depth * 15,
        scale: expanded ? 1 : 1 - depth * 0.035,
        filter: depth === 0 || expanded ? 'blur(0px)' : `blur(${depth * 0.7}px)`,
      }}
      exit={{ opacity: 0, y: 18, filter: 'blur(8px)', transition: { duration: 0.28 } }}
      transition={{ type: 'spring', stiffness: 260, damping: 30 }}
      style={{ zIndex: expanded ? 60 : 40 - depth }}
    >
      <motion.section
        ref={shell}
        className={
          `bl bl-${blade.size}` +
          (expanded ? ' bl-expanded' : '') +
          (focused ? ' bl-front' : '')
        }
        // Position and size are ours rather than framer's — see `grab` above for
        // why. Applied as a plain transform because the depth animation lives on
        // the slot wrapper, so nothing is competing for this element's own one.
        style={{
          ...(size && !expanded ? { width: size.w, height: size.h } : null),
          transform: expanded ? undefined : `translate(${pos.x}px, ${pos.y}px)`,
        }}
        // pointerdown, not mousedown: a hand dispatches PointerEvents, and a
        // mousedown handler simply never hears them. Focusing a blade by pinch
        // was silently impossible until this changed.
        onPointerDown={() => {
          if (!focused) onFocus()
        }}
      >
        <span className="pk pk-tl" />
        <span className="pk pk-tr" />
        <span className="pk pk-bl" />
        <span className="pk pk-br" />

        <header className="bl-head" onPointerDown={onHeadDown}>
          <span className="bl-title">{blade.title}</span>
          <span className="bl-kind">{blade.kind}</span>
          <span className="bl-acts">
            {(size || pos.x || pos.y) && !expanded && (
              <button
                className="bl-btn"
                onClick={(e) => {
                  e.stopPropagation()
                  setSize(null)
                  setPos({ x: 0, y: 0 })
                }}
                title="Back where it started"
              >
                ⤾
              </button>
            )}
            <button
              className="bl-btn"
              onClick={(e) => {
                e.stopPropagation()
                onExpand()
              }}
              title={expanded ? 'Shrink (E)' : 'Full screen (E)'}
            >
              {expanded ? '⤡' : '⤢'}
            </button>
            <button
              className="bl-btn"
              onClick={(e) => {
                e.stopPropagation()
                onClose()
              }}
              title="Close (X)"
            >
              ✕
            </button>
          </span>
        </header>

        <div className="bl-body" ref={body} onPointerDown={onBodyDown}>
          <Body blade={blade} />
        </div>

        {/* Resize grip. Absent while expanded, where the size is the point. */}
        {!expanded && <span className="bl-grip" onPointerDown={onGrip} title="Drag to resize" />}
      </motion.section>
    </motion.div>
  )
}

/* ------------------------------------------------------------------- stack */

export function Blades() {
  const blades = useStore((s) => s.blades)
  const focusedBlade = useStore((s) => s.focusedBlade)
  const expandedBlade = useStore((s) => s.expandedBlade)
  const focusBlade = useStore((s) => s.focusBlade)
  const expandBlade = useStore((s) => s.expandBlade)
  const closeBlade = useStore((s) => s.closeBlade)

  /**
   * Newest first, then whichever the user pulled forward lifted to the front.
   *
   * Ordered here rather than in the store because it is a view concern, and the
   * store's array order is the history — which is what makes "the one before
   * that" a meaningful thing to ask for.
   */
  const ordered = useMemo(() => {
    const newestFirst = [...blades].reverse()
    if (!focusedBlade) return newestFirst
    const hit = newestFirst.findIndex((b) => b.id === focusedBlade)
    if (hit <= 0) return newestFirst
    const copy = [...newestFirst]
    const [lifted] = copy.splice(hit, 1)
    return [lifted, ...copy]
  }, [blades, focusedBlade])

  const front = ordered[0]

  const cycle = useCallback(
    (by: number) => {
      if (ordered.length < 2) return
      const at = ordered.findIndex((b) => b.id === front?.id)
      const next = ordered[(at + by + ordered.length) % ordered.length]
      if (next) focusBlade(next.id)
    },
    [ordered, front, focusBlade],
  )

  // Bound here rather than in App, and only while something is open, so E and X
  // are free for anything else the moment the last blade closes.
  const live = useRef(false)
  live.current = blades.length > 0

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!live.current) return
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat) return

      if (e.key === 'e') {
        e.preventDefault()
        expandBlade(expandedBlade ? null : (front?.id ?? null))
      } else if (e.key === 'x') {
        e.preventDefault()
        if (front) closeBlade(front.id)
      } else if (e.key === ']') {
        e.preventDefault()
        cycle(1)
      } else if (e.key === '[') {
        e.preventDefault()
        cycle(-1)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [front, expandedBlade, expandBlade, closeBlade, cycle])

  if (!blades.length) return null

  return (
    <div className={`blades-stack${expandedBlade ? ' blades-stack-full' : ''}`}>
      <AnimatePresence>
        {ordered.map((blade, i) => {
          const expanded = expandedBlade === blade.id
          // While one is expanded it is the only thing on screen; the rest are
          // unmounted rather than hidden so their iframes stop loading.
          if (expandedBlade && !expanded) return null
          return (
            <Card
              key={blade.id}
              blade={blade}
              depth={expanded ? 0 : i}
              focused={blade.id === front?.id}
              expanded={expanded}
              onFocus={() => focusBlade(blade.id)}
              onExpand={() => expandBlade(expanded ? null : blade.id)}
              onClose={() => closeBlade(blade.id)}
            />
          )
        })}
      </AnimatePresence>

      {blades.length > 1 && !expandedBlade && (
        <div className="bl-hint">
          <kbd>[</kbd> <kbd>]</kbd> cycle · <kbd>E</kbd> full · <kbd>X</kbd> close
        </div>
      )}
    </div>
  )
}

/* --------------------------------------------------------------- the sweep */

/**
 * The original blades: slivers of light raking across the frame while a tool
 * runs. Unchanged, because it is still the right answer to "something is
 * happening" — a tool call is the one moment the interface stops being a face
 * and becomes machinery, and the reactor cannot carry that on its own.
 *
 * Deliberately CSS rather than three.js: the scene is bloomed and tone-mapped,
 * which is exactly wrong for a 1px edge. Kept in the DOM it stays a blade.
 */
const SWEEP = [1, 2, 3, 4, 5, 6]

export function BladeSweep() {
  const phase = useStore((s) => s.phase)
  const activeTool = useStore((s) => s.activeTool)

  return (
    <AnimatePresence>
      {phase === 'tooling' && (
        <motion.div
          className="blades"
          // Only opacity is animated here. The sweeps are CSS keyframes on the
          // children, and framer writes `transform` inline on anything it
          // animates — one transform prop in this list and every blade would be
          // sliding inside an element that is itself sliding.
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.3, ease: 'easeOut' }}
        >
          <div className="blade-field">
            {SWEEP.map((n) => (
              <span key={n} className={`blade blade-${n}`} />
            ))}
          </div>

          {activeTool && (
            // Keyed on the name so a chain of tools re-runs the ride-in for
            // each one rather than silently swapping the text mid-sweep.
            <div className="blade-carrier">
              <span key={activeTool} className="blade-tool">
                {activeTool}
              </span>
            </div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  )
}



================================================
FILE: src/ui/Boot.tsx
================================================
import { useEffect, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { useStore } from '../store'

/**
 * The start-up sequence, rebuilt to the Iron Man boot it is quoting.
 *
 * Four beats, in order, cyan on black:
 *   1. an angular status bar — "INITIATING SYSTEM" — over a scrolling boot log,
 *      with a segmented bar filling left to right;
 *   2. concentric reticle rings assembling inward until "J.A.R.V.I.S" resolves
 *      at the centre;
 *   3. the suit schematic — a wireframe figure with component call-outs;
 *   4. the triangular arc reactor lighting from a dim outline to full glow,
 *      which is the hand-off into the live scene behind it.
 *
 * It is one full-frame overlay driven by a small stage clock rather than four
 * components, so the timing is legible in one place. Everything is SVG and CSS
 * — no images to load, nothing that can arrive late and stall the first beat.
 */

/** The stage boundaries, in milliseconds from power-on. `done` is when the
 *  overlay dissolves; App owns the actual hand-off, this is only for pacing. */
const T = { rings: 2600, suit: 5200, reactor: 7200 }

const LOG = [
  'MOUNT F:/BACKUP/GHOST (HIDDEN)',
  'EXTEND SYSTEM MEMORY .......... OK',
  'TELEMETRY / COMP CLIMATION',
  'REMOVE SYSTEM CONFIGURATION',
  'CHECKSUM ...................... OK',
  'RUN SYSTEM TOOL',
]

type Stage = 'bar' | 'rings' | 'suit' | 'reactor'

export function Boot() {
  const phase = useStore((s) => s.phase)
  const reduced = useReducedMotion()
  const [t, setT] = useState(0)

  // A single clock: elapsed milliseconds since the boot phase began. Every
  // stage reads from it, so nothing can drift out of step with anything else.
  //
  // Driven by setInterval over wall-clock time, NOT requestAnimationFrame —
  // rAF is throttled to a crawl (and paused outright) whenever the tab is not
  // the focused one, which froze the sequence on its first beat. An interval
  // reading Date.now advances by real elapsed time whatever the browser does
  // with its frame budget: throttling can cost smoothness, never correctness.
  useEffect(() => {
    if (phase !== 'boot') {
      setT(0)
      return
    }
    const start = Date.now()
    setT(0)
    const id = setInterval(() => setT(Date.now() - start), 50)
    return () => clearInterval(id)
  }, [phase])

  if (phase !== 'boot') return null

  const stage: Stage =
    t >= T.reactor ? 'reactor' : t >= T.suit ? 'suit' : t >= T.rings ? 'rings' : 'bar'

  const logShown = Math.min(LOG.length, Math.floor((t / T.rings) * (LOG.length + 1)))
  const barPct = Math.min(1, t / (T.rings - 300))

  return (
    <AnimatePresence>
      <motion.div
        className="boot"
        initial={{ opacity: 1 }}
        exit={{ opacity: 0, filter: 'blur(10px)' }}
        transition={{ duration: 0.8 }}
      >
        {/* ---- beat 1: the status bar, dimming once its work is done ---- */}
        <div className={`boot-bar ${stage !== 'bar' ? 'boot-bar-dim' : ''}`}>
          <div className="boot-bar-frame">
            <span className="boot-bar-title">
              INITIATING SYSTEM 1<span className="boot-dots">…</span>
              <span className="boot-cursor" />
            </span>
            <div className="boot-seg">
              {Array.from({ length: 22 }, (_, i) => (
                <span
                  key={i}
                  className="boot-seg-cell"
                  data-on={i / 22 < barPct ? '1' : '0'}
                />
              ))}
            </div>
          </div>
          <div className="boot-log">
            {LOG.slice(0, logShown).map((l) => (
              <div key={l} className="boot-log-line">
                {l}
              </div>
            ))}
          </div>
        </div>

        {/* ---- beats 2-4: the centre stage ---- */}
        <div className="boot-stage">
          {stage === 'rings' && <Rings reduced={!!reduced} />}
          {stage === 'suit' && <Suit reduced={!!reduced} />}
          {stage === 'reactor' && <Reactor reduced={!!reduced} t={t - T.reactor} />}
        </div>
      </motion.div>
    </AnimatePresence>
  )
}

/* ------------------------------------------------------------------ beat 2 */

/** Concentric reticle rings drawing inward, with the name resolving last. */
function Rings({ reduced }: { reduced: boolean }) {
  const ease = 'easeOut'
  const ring = (r: number, delay: number, dash: string, w = 1) => (
    <motion.circle
      cx="0"
      cy="0"
      r={r}
      className="boot-ring"
      strokeDasharray={dash}
      strokeWidth={w}
      initial={reduced ? { opacity: 1 } : { opacity: 0, rotate: -40, scale: 1.15 }}
      animate={{ opacity: 1, rotate: 0, scale: 1 }}
      transition={{ duration: 0.7, delay, ease }}
    />
  )
  return (
    <svg className="boot-rings" viewBox="-160 -160 320 320">
      <g>
        {ring(150, 0.0, '3 6')}
        {ring(128, 0.08, '40 8 12 8', 1.4)}
        {ring(104, 0.16, '2 4')}
        {ring(84, 0.24, '30 6 6 6', 1.6)}
        {ring(60, 0.34, '1 3')}
      </g>
      <motion.text
        x="0"
        y="6"
        className="boot-name"
        initial={reduced ? { opacity: 1 } : { opacity: 0, letterSpacing: '1.4em' }}
        animate={{ opacity: 1, letterSpacing: '0.42em' }}
        transition={{ duration: 0.7, delay: 0.5, ease }}
      >
        J.A.R.V.I.S
      </motion.text>
    </svg>
  )
}

/* ------------------------------------------------------------------ beat 3 */

/**
 * The suit schematic — a wireframe figure flanked by component call-outs, the
 * way the film flashes the armour blueprint mid-boot. Not the actual Mark VII
 * geometry, but the same read: a lit humanoid outline and exploded diagrams.
 */
function Suit({ reduced }: { reduced: boolean }) {
  return (
    <svg className="boot-suit" viewBox="-200 -150 400 300">
      <motion.g
        className="boot-suit-fig"
        initial={reduced ? { opacity: 1 } : { opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
      >
        <motion.path
          className="boot-wire"
          d="M0,-118 C11,-118 17,-108 17,-96 C17,-86 12,-80 12,-74
             L22,-64 L30,-30 L26,26 L34,64 L28,66 L18,30 L16,64 L20,110
             L6,112 L2,66 L-2,66 L-6,112 L-20,110 L-16,64 L-18,30 L-28,66
             L-34,64 L-26,26 L-30,-30 L-22,-64 L-12,-74 C-12,-80 -17,-86 -17,-96
             C-17,-108 -11,-118 0,-118 Z"
          initial={reduced ? { pathLength: 1, opacity: 1 } : { pathLength: 0, opacity: 0 }}
          animate={{ pathLength: 1, opacity: 1 }}
          transition={{ duration: 1.4, ease: 'easeInOut' }}
        />
        <path className="boot-wire boot-wire-dim" d="M-9,-104 L9,-104 M-8,-96 L8,-96 M0,-92 L0,-84" />
        <circle className="boot-wire" cx="0" cy="-40" r="9" />
        <path className="boot-wire boot-wire-dim" d="M0,-49 L0,-31 M-9,-40 L9,-40" />
      </motion.g>

      {[-150, 150].map((x, i) => (
        <motion.g
          key={x}
          className="boot-callout"
          initial={reduced ? { opacity: 1 } : { opacity: 0, x: x > 0 ? 20 : -20 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5, delay: 0.3 + i * 0.12 }}
        >
          <circle className="boot-wire" cx={x} cy="-10" r="26" strokeDasharray="30 6 6 6" />
          <circle className="boot-wire boot-wire-dim" cx={x} cy="-10" r="15" />
          <circle className="boot-wire" cx={x} cy="-10" r="3" />
          <path
            className="boot-wire boot-wire-dim"
            d={x > 0 ? `M${x - 26},-10 L60,-10` : `M${x + 26},-10 L-60,-10`}
          />
        </motion.g>
      ))}
      <text x="-150" y="34" className="boot-tag">RT / PWR</text>
      <text x="150" y="34" className="boot-tag">DEP / MK</text>
    </svg>
  )
}

/* ------------------------------------------------------------------ beat 4 */

/** The triangular chest reactor, lighting from a dim outline to full glow. */
function Reactor({ reduced, t }: { reduced: boolean; t: number }) {
  const glow = reduced ? 1 : Math.min(1, Math.max(0, t / 1400))
  const seg = Array.from({ length: 16 }, (_, i) => i)
  return (
    <svg
      className="boot-reactor"
      viewBox="-120 -120 240 240"
      style={{ ['--glow' as string]: glow }}
    >
      {seg.map((i) => {
        const a = (i / seg.length) * Math.PI * 2 - Math.PI / 2
        const on = i / seg.length < glow * 1.05
        return (
          <line
            key={i}
            x1={Math.cos(a) * 70}
            y1={Math.sin(a) * 70}
            x2={Math.cos(a) * 100}
            y2={Math.sin(a) * 100}
            className={on ? 'boot-r-seg boot-r-on' : 'boot-r-seg'}
          />
        )
      })}
      <circle className="boot-r-ring" cx="0" cy="0" r="102" />
      <circle className="boot-r-ring boot-r-ring-in" cx="0" cy="0" r="66" />
      <path className="boot-r-tri" d="M0,-52 L46,30 L-46,30 Z" />
      <path className="boot-r-tri boot-r-tri-in" d="M0,-30 L28,20 L-28,20 Z" />
      <path className="boot-r-v" d="M-11,-4 L0,14 L11,-4" />
    </svg>
  )
}



================================================
FILE: src/ui/Diagnostics.tsx
================================================
import { useEffect, useState } from 'react'
import { useStore } from '../store'

/**
 * The "why can't he hear me / why can't I hear him" panel.
 *
 * Both halves of the voice loop fail silently by nature. Speech recognition
 * that ignores you and speech synthesis that produces no sound look identical
 * from the outside — nothing throws, nothing logs, the interface carries on as
 * though it were working. Every bug in this loop has therefore cost a round
 * trip of guesswork, and that is the actual problem this fixes: it is not a
 * developer toy, it is the instrument that turns "it doesn't work" into a
 * specific, answerable fact.
 *
 * Press D to show it. It polls rather than subscribing, because the two
 * diagnostic records are plain mutable objects written from outside React —
 * that is deliberate, since the whole point is to observe the loop without
 * changing its timing.
 */

type VoiceDiag = {
  running: boolean
  sessions: number
  heard: string
  heardAt: number
  lastError: string
  wakes: number
  mode: string
  dropped: string
  accepted: number
  restarts: number
  idleMs: number
}

type TtsDiag = {
  engine: string
  spoken: number
  started: number
  failures: number
  lastError: string
  nativeBroken: boolean
  rescued: number
  voice: string
  lastText: string
}

const ago = (t: number) => (t ? `${((Date.now() - t) / 1000).toFixed(1)}s ago` : '—')

function Row({ k, v, bad }: { k: string; v: string; bad?: boolean }) {
  return (
    <div className="diag-row">
      <span className="diag-k">{k}</span>
      <span className={bad ? 'diag-v diag-bad' : 'diag-v'}>{v}</span>
    </div>
  )
}

export function Diagnostics() {
  const [open, setOpen] = useState(false)
  const [, tick] = useState(0)
  const phase = useStore((s) => s.phase)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.key === 'd' && !e.repeat && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault()
        setOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (!open) return
    const id = setInterval(() => tick((n) => n + 1), 250)
    return () => clearInterval(id)
  }, [open])

  if (!open) return null

  const w = window as unknown as Record<string, unknown>
  const v = (w.__voice ?? {}) as Partial<VoiceDiag>
  const t = (w.__tts ?? {}) as Partial<TtsDiag>

  // The two verdicts worth stating outright, rather than making you infer them
  // from the numbers underneath.
  const earsOk = Boolean(v.running) && (v.accepted ?? 0) > 0
  const mouthOk = (t.started ?? 0) > 0 || (t.rescued ?? 0) > 0

  return (
    <div className="diag" aria-live="polite">
      <div className="diag-head">DIAGNOSTICS · D to close</div>

      <div className="diag-verdict">
        <span className={earsOk ? 'diag-ok' : 'diag-bad'}>
          {earsOk ? '● hearing you' : '● not hearing you'}
        </span>
        <span className={mouthOk ? 'diag-ok' : 'diag-bad'}>
          {mouthOk ? '● speaking' : '● no sound produced'}
        </span>
      </div>

      <div className="diag-sec">LISTENING</div>
      <Row k="recogniser" v={v.running ? 'running' : 'STOPPED'} bad={!v.running} />
      <Row k="sessions" v={String(v.sessions ?? 0)} />
      <Row
        k="silent for"
        v={`${((v.idleMs ?? 0) / 1000).toFixed(1)}s`}
        bad={(v.idleMs ?? 0) > 15000}
      />
      <Row k="forced restarts" v={String(v.restarts ?? 0)} bad={(v.restarts ?? 0) > 0} />
      <Row k="mode" v={`${v.mode ?? '—'} (phase ${phase})`} />
      <Row k="accepted" v={String(v.accepted ?? 0)} bad={(v.accepted ?? 0) === 0} />
      <Row k="wakes" v={String(v.wakes ?? 0)} />
      <Row k="last heard" v={v.heard ? `"${v.heard}" ${ago(v.heardAt ?? 0)}` : '— nothing yet'} bad={!v.heard} />
      <Row k="last drop" v={v.dropped || '—'} bad={Boolean(v.dropped)} />
      <Row k="error" v={v.lastError || '—'} bad={Boolean(v.lastError)} />

      <div className="diag-sec">SPEAKING · press T to test</div>
      <Row k="engine" v={String(t.engine ?? 'system')} />
      <Row k="voice" v={String(t.voice || '—')} />
      <Row k="handed to OS" v={String(t.spoken ?? 0)} />
      <Row k="actually spoke" v={String(t.started ?? 0)} bad={(t.started ?? 0) === 0} />
      <Row k="failures" v={String(t.failures ?? 0)} bad={(t.failures ?? 0) > 0} />
      <Row k="cloud rescues" v={String(t.rescued ?? 0)} />
      <Row k="error" v={t.lastError || '—'} bad={Boolean(t.lastError)} />
    </div>
  )
}



================================================
FILE: src/ui/Effects.tsx
================================================
import { useEffect, useRef, useState } from 'react'
import { useStore, type UiEffect } from '../store'

/**
 * One-shot frame effects, fired by JARVIS.
 *
 * These are punctuation, not state: a shockwave when something lands, a tear
 * when something goes wrong. So the overlay only exists while an effect is
 * playing — mounting it permanently would leave a full-frame element in the
 * tree for the entire session for the sake of half a second of animation.
 *
 * Every effect is a CSS keyframe on a freshly mounted node. That is what makes
 * a repeat fire work: `at` is in the key, so asking for 'glitch' twice in a row
 * remounts the node and the animation starts from zero, where re-applying the
 * same class to a live element would do nothing at all.
 *
 * 'shake' is the odd one out. Jolting the frame means moving the HUD itself,
 * which this component does not own, so it borrows it — the class goes on the
 * `.hud` ancestor for the duration and comes off again, including on unmount.
 * A DOM reach-up beats hoisting effect bookkeeping into Hud.tsx just so one of
 * five effects can be expressed as a prop.
 */

/** How long each effect's keyframes run. Kept in step with index.css. */
const DURATION: Record<UiEffect['kind'], number> = {
  glitch: 620,
  pulse: 900,
  scan: 900,
  shake: 520,
  flash: 480,
}

export function Effects() {
  const effect = useStore((s) => s.ui.effect)
  const [live, setLive] = useState<UiEffect | null>(null)
  const root = useRef<HTMLDivElement | null>(null)

  const kind = effect?.kind
  const at = effect?.at ?? 0

  // Depends on the timestamp rather than the object, which is the whole point
  // of `at` existing: five 'flash' commands in a row are five flashes.
  useEffect(() => {
    if (!kind) return
    setLive({ kind, at })
    const done = setTimeout(() => setLive(null), DURATION[kind] ?? 600)
    return () => clearTimeout(done)
  }, [kind, at])

  useEffect(() => {
    if (!live || live.kind !== 'shake') return
    const hud = root.current?.closest('.hud')
    if (!hud) return
    hud.classList.add('fx-shaking')
    const done = setTimeout(() => hud.classList.remove('fx-shaking'), DURATION.shake)
    return () => {
      clearTimeout(done)
      hud.classList.remove('fx-shaking')
    }
  }, [live])

  if (!live) return null

  return (
    <div className="fx" ref={root} aria-hidden="true">
      <div key={`${live.kind}-${live.at}`} className={`fx-play fx-${live.kind}`}>
        {/* Slices for the tear, rings for the shockwave. The rest of the
            effects are a single painted layer and need no children. */}
        {live.kind === 'glitch' && (
          <>
            <span className="fx-slice" />
            <span className="fx-slice" />
            <span className="fx-slice" />
          </>
        )}
        {live.kind === 'pulse' && (
          <>
            <span className="fx-wave" />
            <span className="fx-wave" />
          </>
        )}
      </div>
    </div>
  )
}



================================================
FILE: src/ui/GestureGuide.tsx
================================================
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { diag } from '../lib/hands'

/**
 * What your hands can do.
 *
 * A touchless interface has the same problem a voice interface has: no menus,
 * no buttons, nothing on screen that tells you what is possible. The
 * suggestions strip solves that for speech, and this is its equivalent for
 * hands — shown when the camera comes on, when you would actually be wondering.
 *
 * It fades once you have used it. A legend that stays up forever is clutter,
 * and the moment you have successfully pinched something you no longer need to
 * be told how; but it comes back whenever the camera is turned on again,
 * because that is when you have forgotten.
 */

const MOVES: { gesture: string; hand: string; does: string }[] = [
  { gesture: 'point', hand: '☝', does: 'move the cursor' },
  { gesture: 'pinch', hand: '🤏', does: 'grab a blade · move it · press' },
  { gesture: 'open', hand: '🖐', does: 'let go' },
  { gesture: 'peace', hand: '✌', does: 'two fingers up-down to scroll' },
  { gesture: 'frame', hand: '📐', does: 'two L-corners to resize' },
]

/** How long the legend stays after the first successful press. */
const DISMISS_MS = 1400

export function GestureGuide({ live }: { live: boolean }) {
  const [show, show_] = useState(false)
  const used = useRef(false)
  const poll = useRef(0)

  useEffect(() => {
    if (!live) {
      show_(false)
      used.current = false
      return
    }
    show_(true)

    // Polled rather than subscribed: the tracker publishes a plain mutable
    // object on purpose, so that the loop's timing is not at the mercy of
    // React. Four times a second is plenty to notice a first pinch.
    poll.current = window.setInterval(() => {
      if (used.current) return
      if (diag.gesture.includes('pinch')) {
        used.current = true
        window.setTimeout(() => show_(false), DISMISS_MS)
      }
    }, 250)
    return () => window.clearInterval(poll.current)
  }, [live])

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          className="gguide"
          initial={{ opacity: 0, y: 10, filter: 'blur(6px)' }}
          animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
          exit={{ opacity: 0, y: 8, filter: 'blur(6px)', transition: { duration: 0.5 } }}
          transition={{ type: 'spring', stiffness: 260, damping: 28 }}
        >
          <div className="gguide-head">HAND CONTROL</div>
          {MOVES.map((m) => (
            <div key={m.gesture} className="gguide-row">
              <span className="gguide-icon">{m.hand}</span>
              <span className="gguide-name">{m.gesture}</span>
              <span className="gguide-does">{m.does}</span>
            </div>
          ))}
          <div className="gguide-foot">
            grab a blade by its bar · <kbd>G</kbd> to stop
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}



================================================
FILE: src/ui/Hud.tsx
================================================
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { useStore, accentFor, type Phase } from '../store'
import { Suggestions } from './Suggestions'
import { BladeSweep, Blades } from './Blades'
import { Effects } from './Effects'
import { Pointer } from './Pointer'
import { GestureGuide } from './GestureGuide'

const statusText: Record<Phase, string> = {
  offline: 'OFFLINE',
  boot: 'INITIALISING',
  dormant: 'STANDBY — SAY “HEY JARVIS”',
  waking: 'ONLINE',
  listening: 'LISTENING',
  thinking: 'PROCESSING',
  tooling: 'ACCESSING SYSTEMS',
  speaking: 'RESPONDING',
}

function Corner({ at }: { at: 'tl' | 'tr' | 'bl' | 'br' }) {
  return <div className={`corner corner-${at}`} />
}

/* ------------------------------------------------------------------ decode */

/**
 * The glyphs the ghost is drawn from. Uppercase, digits and rules only: the
 * point is that the unresolved text reads as *machine*, so lowercase letters
 * and anything with a descender are left out — they look like badly rendered
 * words rather than an unfinished decode.
 */
const GLYPHS = '/\\|<>[]{}=+*#%&$0123456789ABCDEFGHJKLMNPQRSTUVWXYZ'

/** Characters of noise shown ahead of the resolved text. */
const GHOST = 22
/** Repaint interval for the scramble. ~24fps is plenty for glyph noise. */
const FRAME_MS = 42
/** Floor on the resolve rate, characters per second. */
const MIN_RATE = 110
/** The frontier is never allowed to trail the streamed text by longer. */
const MAX_LAG_MS = 420

function scramble(s: string, seed: number) {
  let out = ''
  for (let i = 0; i < s.length; i++) {
    const c = s[i]
    // Whitespace is left alone so word shapes and line breaks hold still while
    // the glyphs underneath churn.
    if (c === ' ' || c === '\n' || c === '\t') {
      out += c
      continue
    }
    out += GLYPHS[(seed * 7919 + i * 104729 + c.charCodeAt(0)) % GLYPHS.length]
  }
  return out
}

/**
 * JARVIS's lines, arriving the way a computer would produce them.
 *
 * The hard part is not the effect, it is that the text underneath is *live*.
 * The store appends a token at a time, so this component re-renders dozens of
 * times a second with a slightly longer string, and the naive implementation —
 * scramble the whole thing, resolve it over N milliseconds — restarts the
 * animation on every token and never finishes decoding anything.
 *
 * So the frontier is a ref and only ever moves forward. Everything behind it
 * has settled and is plain text that will never animate again; a short window
 * ahead of it is noise; the rest is present in the DOM but invisible, which
 * keeps the line wrapping identical to the finished paragraph and means the
 * accessibility tree always holds the real sentence. The rate scales with how
 * far behind the frontier has fallen, so a single token drips and a 300
 * character burst clears inside MAX_LAG_MS — the decode must never be the
 * reason the transcript trails the voice.
 *
 * The rAF loop repaints on a 42ms gate rather than every frame, and stops dead
 * the moment the frontier catches up.
 */
function DecodeText({ text }: { text: string }) {
  const reduced = useReducedMotion()
  const settled = useRef(0)
  const raf = useRef(0)
  const latest = useRef(text)
  const [tick, bump] = useState(0)

  useEffect(() => {
    // The running loop reads the length through this ref rather than through
    // its own closure, so a token landing mid-sweep simply extends the target
    // instead of leaving the loop chasing a length that is already stale.
    latest.current = text

    if (reduced) {
      settled.current = text.length
      return
    }
    if (raf.current || settled.current >= text.length) return

    let prev = performance.now()
    let painted = 0

    const step = (now: number) => {
      // Clamped so a backgrounded tab does not resolve the whole answer in one
      // enormous frame the moment it comes back.
      const dt = Math.min(now - prev, 120) / 1000
      prev = now

      const target = latest.current.length
      const rate = Math.max(MIN_RATE, (target - settled.current) / (MAX_LAG_MS / 1000))
      settled.current = Math.min(target, settled.current + rate * dt)

      if (now - painted >= FRAME_MS) {
        painted = now
        bump((n) => n + 1)
      }

      if (settled.current < latest.current.length) {
        raf.current = requestAnimationFrame(step)
      } else {
        raf.current = 0
        bump((n) => n + 1)
      }
    }
    raf.current = requestAnimationFrame(step)
  }, [text, reduced])

  useEffect(
    () => () => {
      if (raf.current) cancelAnimationFrame(raf.current)
      raf.current = 0
    },
    [],
  )

  const n = Math.floor(settled.current)
  if (reduced || n >= text.length) return <>{text}</>

  return (
    <>
      {text.slice(0, n)}
      <span className="decode-ghost">{scramble(text.slice(n, n + GHOST), tick)}</span>
      <span className="decode-veil">{text.slice(n + GHOST)}</span>
    </>
  )
}

/* --------------------------------------------------------------------- hud */

export function Hud() {
  const phase = useStore((s) => s.phase)
  const caption = useStore((s) => s.caption)
  const turns = useStore((s) => s.turns)
  const activeTool = useStore((s) => s.activeTool)
  const connected = useStore((s) => s.connected)
  const error = useStore((s) => s.error)
  const level = useStore((s) => s.level)
  const voice = useStore((s) => s.voice)
  const bootNote = useStore((s) => s.bootNote)
  const gestures = useStore((s) => s.gestures)
  const looking = useStore((s) => s.looking)
  const ui = useStore((s) => s.ui)

  // accentFor folds JARVIS's overrides in over the phase colour, so one
  // variable on the root carries a theme change into every .hud-* rule without
  // a single component knowing a theme exists.
  const colour = accentFor(phase, ui)

  useEffect(() => {
    // The ground has to be set on the document, not painted here: the HUD sits
    // above the 3D scene, so a background drawn inside it would cover the
    // reactor rather than sit behind it. --bg is what html, body, #root and the
    // boot screen all pin themselves to.
    const root = document.documentElement
    if (ui.background) root.style.setProperty('--bg', ui.background)
    else root.style.removeProperty('--bg')
  }, [ui.background])

  return (
    <div className="hud" style={{ ['--accent' as string]: colour }}>
      {/* First in the tree on purpose. Everything after it is positioned with
          `z-index: auto`, so paint order is document order and the sweep stays
          behind the transcript and the panels without a z-index war. */}
      <BladeSweep />

      <Corner at="tl" />
      <Corner at="tr" />
      <Corner at="bl" />
      <Corner at="br" />

      <header className="hud-top">
        {ui.chrome.brand && (
          <div className="brand">
            <span className="brand-mark">J.A.R.V.I.S.</span>
            <span className="brand-sub">Just A Rather Very Intelligent System</span>
          </div>
        )}

        <div className="status">
          <span className="dot" />
          <span className="status-text">
            {/* bootNote is the voice-model download readout. It is only ever
                the right thing to show during boot — as a general fallback a
                note that never got cleared (a stuck 'voice 97%') sits over
                LISTENING and PROCESSING for the rest of the session. */}
            {phase === 'boot' && bootNote ? bootNote : statusText[phase]}
          </span>
        </div>
      </header>

      {/* Left rail: which integrations are live */}
      {ui.chrome.systems && (
        <aside className="rail rail-left">
          <div className="rail-title">SYSTEMS</div>
          {connected.length === 0 && <div className="rail-item dim">none linked</div>}
          {connected.map((c) => (
            <div key={c} className="rail-item">
              <span className="tick" />
              {c}
            </div>
          ))}
          <div className="rail-item">
            <span className="tick" />
            Web
          </div>
        </aside>
      )}

      {/* Right rail: live telemetry, mostly for flavour */}
      <aside className="rail rail-right">
        <div className="rail-title">SIGNAL</div>
        <div className="meter">
          <div className="meter-fill" style={{ height: `${level * 100}%` }} />
        </div>
        <div className="rail-item mono">{(level * 100).toFixed(0).padStart(3, '0')}%</div>
      </aside>

      <AnimatePresence>
        {activeTool && ui.chrome.toolBadge && (
          <motion.div
            className="tool-badge"
            // Anchored to the TOP of the frame, not the middle. The old home was
            // viewport-centre plus a fixed drop, which on a tall or square
            // window landed the headline straight on top of the bottom
            // transcript — two elements pinned to different edges of the screen
            // were always going to meet somewhere. Up here it sits in its own
            // band with the rest of the status chrome and can never collide with
            // the log. Framer owns `transform` on an animated element, so the
            // centring (x: -50%) lives in these props, not the stylesheet.
            initial={{ opacity: 0, x: '-50%', y: -8, filter: 'blur(6px)' }}
            animate={{ opacity: 1, x: '-50%', y: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, x: '-50%', y: -8, filter: 'blur(6px)' }}
            transition={{ type: 'spring', stiffness: 300, damping: 26 }}
          >
            <span className="tool-kicker">
              <span className="spinner" />
              accessing
            </span>
            <span className="tool-name">{activeTool.replace(/[_-]/g, ' ')}</span>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Conversation log — last few turns, fading upward */}
      {ui.chrome.transcript && (
        <div className="log">
          <AnimatePresence initial={false}>
            {turns.slice(-4).map((t) => (
              <motion.div
                key={t.id}
                className={`log-line log-${t.role}`}
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ type: 'spring', stiffness: 320, damping: 32 }}
              >
                <span className="log-who">{t.role === 'user' ? 'YOU' : 'JARVIS'}</span>
                {/* Only his half decodes. What the user said was never
                    transmitted from anywhere — dressing it up as machine
                    output would be a lie about where the words came from. */}
                <span className="log-text">
                  {t.role === 'jarvis' ? <DecodeText text={t.text} /> : t.text}
                </span>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}

      <AnimatePresence>
        {caption && (
          <motion.div
            className="caption"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            {caption}
          </motion.div>
        )}
      </AnimatePresence>

      {/* The one surface. Panels used to sit alongside this as a second place
          for things to appear, which meant two places to look and a decision
          the model had to make on grounds it could not know. Everything renders
          here now; Panels.tsx is unmounted rather than deleted so the design
          system it documents stays findable. */}
      <Blades />

      {ui.chrome.suggestions && <Suggestions />}

      {error && <div className="error">{error}</div>}

      <footer className="hud-bottom">
        <span className="hint">
          say <b>“hey jarvis”</b> · <kbd>Space</kbd> to talk · <kbd>G</kbd> hands
          {voice && (
            <>
              {' · '}
              <kbd>V</kbd> voice: {voice.replace(/\(.*?\)/g, '').trim()}
            </>
          )}
        </span>
      </footer>

      {/* Last, so a flash or a tear reads as being on the glass rather than
          underneath the chrome. It is pointer-events: none and unmounts the
          instant it finishes. */}
      <Effects />

      {/* Above even the effects: the reticle shows where a press will land, and
          a press that lands under a flourish is a press you cannot aim. */}
      <Pointer />
      {(gestures || looking) && (
        <div className="hands-live">
          {looking ? `LOOKING — ${looking.toUpperCase()}` : 'CAMERA ON · G TO STOP'}
        </div>
      )}
      <GestureGuide live={gestures} />
    </div>
  )
}



================================================
FILE: src/ui/Ignition.tsx
================================================
import { useStore } from '../store'

/**
 * The start gate.
 *
 * Browsers refuse to play audio or start speech synthesis until the user has
 * interacted with the page, so something has to be clicked before JARVIS can
 * make a sound. Rather than hide that behind a permissions banner, it's the
 * cold open: a dead interface waiting to be switched on.
 *
 * Deliberately NOT wrapped in AnimatePresence, and the reason is worth keeping.
 *
 * It used to be, for the sake of a blur-and-fade on the way out, and the exit
 * never completed — the node reached opacity 0 and then stayed in the DOM for
 * the rest of the session. Which would be a cosmetic non-event, except this is
 * a `position: fixed; inset: 0` button: invisible, unremovable, and the topmost
 * hit-testable thing under every single point on the screen.
 *
 * Everything that aims by hit-testing died on it. Hand control resolves its
 * target with elementFromPoint, so every pinch — focus, grab, drag, close —
 * landed on an invisible button instead of a blade, silently, with no error and
 * nothing on screen to suggest why. It cost an entire evening of looking at the
 * gesture code, which was fine.
 *
 * Two attempted fixes failed and are worth recording so nobody re-attempts
 * them. Giving the child a `key` did not make the exit complete. Adding a
 * phase-dependent `pointerEvents` did not help either, because AnimatePresence
 * renders an exiting child from a frozen snapshot of its last props — inside
 * that copy the phase is forever 'offline', so a guard written in terms of it
 * can never fire.
 *
 * A plain conditional cannot strand anything. The fade-in survives because
 * mounting is not the dangerous direction; the fade-out is gone, and the boot
 * sequence takes the screen immediately anyway, so there is nothing to see.
 */
export function Ignition({ onStart }: { onStart: () => void }) {
  const phase = useStore((s) => s.phase)
  if (phase !== 'offline') return null

  return (
    <button className="ignition" onClick={onStart}>
      {/*
        Spun by CSS rather than framer. As a motion element with
        `repeat: Infinity` it was one of the things keeping the exit from ever
        finishing — AnimatePresence waits for a leaving subtree's animations,
        and an infinite one never ends.
      */}
      <span className="ignition-ring" />
      <span className="ignition-label">
        <span className="ignition-word">INITIALISE</span>
        <span className="ignition-sub">click, or clap, to power up</span>
      </span>
    </button>
  )
}



================================================
FILE: src/ui/Panels.tsx
================================================
import { memo, useEffect, useMemo, useRef } from 'react'
import { AnimatePresence, motion, type Variants } from 'framer-motion'
import { useStore, type Panel } from '../store'
import { sanitisePanelHtml } from './sanitise'

/**
 * Heads-up display panels.
 *
 * The markup inside each panel is written by JARVIS, not by this file — he
 * composes the layout for whatever he's showing and picks how it arrives. What
 * lives here is the frame, the safety boundary, and the motion vocabulary.
 */



/** How a panel arrives. The model picks one per panel. */
const VARIANTS: Record<Panel['anim'], Variants> = {
  materialise: {
    hidden: { opacity: 0, scaleY: 0.86, filter: 'blur(4px)' },
    shown: { opacity: 1, scaleY: 1, filter: 'blur(0px)' },
  },
  sweep: {
    hidden: { opacity: 0, x: 44 },
    shown: { opacity: 1, x: 0 },
  },
  unfold: {
    hidden: { opacity: 0, scaleY: 0.2, originY: 0 },
    shown: { opacity: 1, scaleY: 1, originY: 0 },
  },
  stagger: {
    hidden: { opacity: 0, y: 14 },
    shown: { opacity: 1, y: 0 },
  },
  snap: {
    // Overshoots to 1.03 then settles — reads as a hard cut rather than a glide.
    hidden: { opacity: 0, scale: 1.04 },
    shown: { opacity: 1, scale: 1 },
  },
}

const SPRING = { type: 'spring' as const, stiffness: 300, damping: 28 }

/**
 * A dead <img> at width:100% renders as a large blank rectangle that reads as a
 * broken interface, and a <video> that never loaded is a black one. Replace
 * either with a small caption.
 *
 * Now that remote media is proxied there is a third way to fail on top of the
 * two that always existed (a disk path the bridge can't read, and an element
 * whose src the sanitiser removed — which has no src at all, so it reports
 * complete with a natural width of 0): the bridge itself refusing the fetch,
 * because the host blocked it, the content-type wasn't media, or the URL
 * resolved somewhere on the LAN.
 *
 * The sanitiser strips `onerror`, so the handler has to be attached here.
 *
 * Flagged per element rather than per call: the body is only re-parsed when the
 * markup changes, but nothing stops this running twice over the same nodes, and
 * a second listener would replace an already-replaced image.
 */
function watchMedia(node: HTMLDivElement | null) {
  if (!node) return

  node.querySelectorAll('img').forEach((img) => {
    if (img.dataset.watched) return
    img.dataset.watched = '1'
    const fail = () => replaceWithNote(img, 'image unavailable')
    if (img.complete && img.naturalWidth === 0) fail()
    else img.addEventListener('error', fail, { once: true })
  })

  node.querySelectorAll('video').forEach((video) => {
    if (video.dataset.watched) return
    video.dataset.watched = '1'
    const fail = () => replaceWithNote(video, 'video unavailable')
    // A <video> the sanitiser stripped the src from never attempts a load, so
    // it never errors either — it just sits there as a black rectangle. The
    // <img> equivalent is caught by naturalWidth; this is the check that stands
    // in for it.
    if (!video.hasAttribute('src') && !video.querySelector('source[src]')) {
      fail()
      return
    }
    // Captured rather than bubbled. When the sources are <source> children the
    // media element itself never fires `error` — each child does, and error
    // events don't bubble — so listening on the parent alone would miss exactly
    // the shape the design system encourages. Capture sees both.
    video.addEventListener('error', fail, { capture: true, once: true })
  })
}

function replaceWithNote(el: Element, text: string) {
  const note = document.createElement('span')
  note.className = 'hud-caption hud-dim'
  note.textContent = text
  el.replaceWith(note)
}

/**
 * Memoised because the HUD around it re-renders with the microphone level —
 * roughly sixty times a second — and none of that has anything to do with what
 * is on a card. Panels are immutable once pushed, so identity comparison is
 * enough, and it is what keeps the sanitise pass below from running per frame.
 */
const Card = memo(function Card({ panel }: { panel: Panel }) {
  const html = useMemo(() => sanitisePanelHtml(panel.html ?? ''), [panel.html])

  // An empty body renders as a large blank rectangle, which looks like the
  // interface is broken rather than like nothing was sent. Say so instead.
  //
  // A panel whose entire content is a video or an embed has no text and no
  // <img>, and was being declared empty and thrown away — the caption said "no
  // content returned" while holding the thing it had been asked to show.
  const empty = useMemo(
    () => !html.replace(/<[^>]*>/g, '').trim() && !/<(?:img|video|iframe)\b/i.test(html),
    [html],
  )

  const body = useRef<HTMLDivElement>(null)

  // In an effect, so it is one line in the console per bad panel rather than
  // one per frame for as long as the panel is up.
  useEffect(() => {
    if (empty) console.warn('[jarvis] empty panel body', panel.title, panel.html)
  }, [panel, empty])

  // After the markup lands, and again only when the markup changes. As a
  // callback ref this re-queried every image on every render of the card.
  useEffect(() => {
    watchMedia(body.current)
  }, [html])

  return (
    <motion.section
      className={`panel panel-${panel.accent}`}
      variants={VARIANTS[panel.anim] ?? VARIANTS.materialise}
      initial="hidden"
      animate="shown"
      exit={{ opacity: 0, filter: 'blur(6px)', transition: { duration: 0.3 } }}
      transition={panel.anim === 'snap' ? { duration: 0.12 } : SPRING}
      // Deliberately no `layout` prop. Re-flowing the stack when a sibling
      // enters or leaves looks nice for one frame and flickers for the rest —
      // layout projection re-measures continuously and fights the container.
      // The gap between cards is fixed, so there is nothing to animate.
    >
      <span className="pk pk-tl" />
      <span className="pk pk-tr" />
      <span className="pk pk-bl" />
      <span className="pk pk-br" />

      {/* The scan wipe — a band that travels the height of the card once. */}
      <motion.span
        className="p-wipe"
        initial={{ y: '-100%', opacity: 0.9 }}
        animate={{ y: '300%', opacity: 0 }}
        transition={{ duration: 0.7, ease: 'easeOut' }}
      />

      <header className="p-head">
        <span className="p-title">{panel.title}</span>
      </header>

      {/* Sanitised above; `stagger` is handled in CSS so it applies to whatever
          children the model happened to author. */}
      {empty ? (
        <p className="p-empty">no content returned</p>
      ) : (
        <div
          ref={body}
          className={panel.anim === 'stagger' ? 'p-body p-stagger' : 'p-body'}
          dangerouslySetInnerHTML={{ __html: html }}
        />
      )}
    </motion.section>
  )
})

/**
 * Memoised for the same reason as Card: it takes no props, so it re-renders
 * only when the panel list itself changes rather than every time the HUD
 * repaints around it.
 */
export const Panels = memo(function Panels() {
  const panels = useStore((s) => s.panels)

  const slots = {
    right: panels.filter((p) => p.slot === 'right' || !p.slot),
    left: panels.filter((p) => p.slot === 'left'),
    wide: panels.filter((p) => p.slot === 'wide'),
  }

  return (
    <>
      {(['right', 'left', 'wide'] as const).map((slot) => (
        <div key={slot} className={`panels panels-${slot}`}>
          <AnimatePresence>
            {slots[slot].map((p) => (
              <Card key={p.id} panel={p} />
            ))}
          </AnimatePresence>
        </div>
      ))}
    </>
  )
})



================================================
FILE: src/ui/Pointer.tsx
================================================
import { useEffect, useRef } from 'react'
import { BONES, INDEX_TIP, THUMB_TIP, TIPS, WRIST, diag, hands } from '../lib/hands'

/**
 * Your hands, drawn on the glass.
 *
 * A touchless interface without a visible cursor is a guessing game — you
 * cannot see your own hand against the screen, so you are aiming at a button
 * whose position relative to your finger you can only infer. A dot fixes that
 * much. Drawing the whole skeleton fixes the rest: you can watch the pinch
 * closing before it fires, see which finger the cursor is riding, and tell
 * instantly when tracking has lost you rather than wondering why nothing
 * responds.
 *
 * Canvas rather than DOM. Two hands is 42 joints and 42 bones redrawn every
 * frame; as elements that is ~90 nodes with their transforms rewritten sixty
 * times a second, which is exactly the workload a canvas exists for. It also
 * gets us glow for free — shadowBlur on a stroke is what makes this read as
 * projected light rather than as a wireframe.
 */

/** Bones are drawn twice: a wide soft pass for the glow, a tight bright one
 *  on top for the line itself. One pass with a big shadow reads as fog. */
const GLOW_WIDTH = 7
const LINE_WIDTH = 2

export function Pointer() {
  const canvas = useRef<HTMLCanvasElement>(null)
  const raf = useRef(0)

  useEffect(() => {
    const el = canvas.current
    if (!el) return
    const ctx = el.getContext('2d')
    if (!ctx) return

    let w = 0
    let h = 0
    let dpr = 1

    /**
     * Reconciled every frame rather than only on the resize event.
     *
     * Mounting is not a reliable moment to measure: a tab that is not yet
     * visible reports an inner width of zero, the canvas is sized 0x0, and
     * because no resize event ever follows it stays that way — the overlay is
     * present, the loop runs, and nothing is ever drawn. That failure is
     * completely silent, which is what makes it worth a comparison per frame.
     * It also covers the cases a listener handles badly: a window dragged to a
     * monitor with a different pixel ratio, and a tab restored from the
     * background.
     */
    const fit = () => {
      const nw = window.innerWidth
      const nh = window.innerHeight
      const ndpr = Math.min(window.devicePixelRatio || 1, 2)
      if (!nw || !nh) return false
      if (nw === w && nh === h && ndpr === dpr) return true
      w = nw
      h = nh
      dpr = ndpr
      el.width = Math.round(w * dpr)
      el.height = Math.round(h * dpr)
      el.style.width = `${w}px`
      el.style.height = `${h}px`
      // Resizing the backing store resets the context, so the scale has to be
      // reapplied here rather than once at setup.
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      return true
    }

    /** The interface's current colour, so hands are lit like everything else. */
    const accentOf = () => {
      const hud = document.querySelector('.hud') as HTMLElement | null
      const c = hud && getComputedStyle(hud).getPropertyValue('--accent').trim()
      return c || '#19c4c4'
    }

    const draw = () => {
      raf.current = requestAnimationFrame(draw)
      if (!fit()) return
      ctx.clearRect(0, 0, w, h)
      if (!diag.enabled || !hands.length) return

      const accent = accentOf()

      for (const hand of hands) {
        const p = hand.points
        if (!p || p.length < 21) continue

        // Line weight tracks how large the hand is on screen, so a hand held
        // close does not become a bundle of hairlines.
        const scale = Math.max(0.6, Math.min(2.2, hand.span / 90))
        const lit = hand.pinched ? 1 : 0.82 + hand.closeness * 0.18

        ctx.lineCap = 'round'
        ctx.lineJoin = 'round'

        // -- bones: soft pass, then the bright line ------------------------
        ctx.globalAlpha = 0.4 * lit
        ctx.strokeStyle = accent
        ctx.shadowColor = accent
        ctx.shadowBlur = 22 * scale
        ctx.lineWidth = GLOW_WIDTH * scale
        ctx.beginPath()
        for (const [a, b] of BONES) {
          ctx.moveTo(p[a].x, p[a].y)
          ctx.lineTo(p[b].x, p[b].y)
        }
        ctx.stroke()

        ctx.globalAlpha = 1 * lit
        ctx.shadowBlur = 6 * scale
        ctx.lineWidth = LINE_WIDTH * scale
        ctx.beginPath()
        for (const [a, b] of BONES) {
          ctx.moveTo(p[a].x, p[a].y)
          ctx.lineTo(p[b].x, p[b].y)
        }
        ctx.stroke()

        // -- joints ---------------------------------------------------------
        ctx.globalAlpha = 0.95 * lit
        ctx.fillStyle = accent
        ctx.shadowBlur = 4 * scale
        for (let i = 0; i < p.length; i++) {
          if (i === INDEX_TIP) continue // the cursor draws its own
          const r = (TIPS.includes(i) ? 3.6 : i === WRIST ? 4 : 2.2) * scale
          ctx.beginPath()
          ctx.arc(p[i].x, p[i].y, r, 0, Math.PI * 2)
          ctx.fill()
        }

        // -- the pinch, as a closing gap ------------------------------------
        // A line between thumb and finger that brightens and shortens as they
        // meet. This is the single most useful thing on screen: it is the
        // press, visible before it happens.
        const t = p[THUMB_TIP]
        const x = p[INDEX_TIP]
        ctx.globalAlpha = 0.45 + hand.closeness * 0.55
        ctx.strokeStyle = hand.pinched ? '#ffffff' : accent
        ctx.shadowColor = hand.pinched ? '#ffffff' : accent
        ctx.shadowBlur = (6 + hand.closeness * 16) * scale
        ctx.lineWidth = (0.8 + hand.closeness * 1.6) * scale
        ctx.setLineDash(hand.pinched ? [] : [4 * scale, 4 * scale])
        ctx.beginPath()
        ctx.moveTo(t.x, t.y)
        ctx.lineTo(x.x, x.y)
        ctx.stroke()
        ctx.setLineDash([])

        // -- the cursor -----------------------------------------------------
        // Drawn at the hand's aimed point rather than at the raw fingertip:
        // that point drifts to the middle of the pinch as the fingers close,
        // which is where a press actually lands.
        const cx = hand.x
        const cy = hand.y
        const ring = (17 - hand.closeness * 8) * scale

        ctx.globalAlpha = 0.75 + hand.closeness * 0.25
        ctx.strokeStyle = hand.pinched ? '#ffffff' : accent
        ctx.shadowColor = hand.pinched ? '#ffffff' : accent
        ctx.shadowBlur = 14 * scale
        ctx.lineWidth = 1.5 * scale
        ctx.beginPath()
        ctx.arc(cx, cy, ring, 0, Math.PI * 2)
        ctx.stroke()

        if (hand.pinched) {
          // A filled core on contact. This is the only feedback that the press
          // actually fired, so it is deliberately unmistakable.
          ctx.globalAlpha = 0.28
          ctx.fillStyle = '#ffffff'
          ctx.beginPath()
          ctx.arc(cx, cy, ring, 0, Math.PI * 2)
          ctx.fill()
        }

        ctx.globalAlpha = 1
        ctx.fillStyle = hand.pinched ? '#ffffff' : accent
        ctx.shadowBlur = 10 * scale
        ctx.beginPath()
        ctx.arc(cx, cy, (hand.pinched ? 4.2 : 3) * scale, 0, Math.PI * 2)
        ctx.fill()

        // -- what it thinks you are doing -----------------------------------
        // Below the wrist, quiet. Worth showing because when a gesture is
        // misread this is the only way to see that it was read at all.
        if (hand.gesture !== 'none') {
          ctx.globalAlpha = 0.72
          ctx.shadowBlur = 0
          ctx.fillStyle = accent
          ctx.font = `500 ${Math.round(9 * Math.min(scale, 1.4))}px ui-monospace, monospace`
          ctx.textAlign = 'center'
          // Which hand, and what it is doing. Naming the hand matters once
          // there are two of them: it is the only way to tell at a glance
          // which cursor is yours to move.
          const tag = `${hand.handedness === 'right' ? 'RIGHT' : 'LEFT'} · ${hand.gesture.toUpperCase()}`
          ctx.fillText(tag, p[WRIST].x, p[WRIST].y + 22 * scale)
        }
      }

      ctx.globalAlpha = 1
      ctx.shadowBlur = 0
    }

    draw()
    return () => cancelAnimationFrame(raf.current)
  }, [])

  return <canvas ref={canvas} className="hands-canvas" aria-hidden="true" />
}



================================================
FILE: src/ui/sanitise.ts
================================================
import DOMPurify from 'dompurify'
import { BRIDGE_HTTP_URL } from '../config'

/**
 * The safety boundary for model-authored markup.
 *
 * Everything JARVIS composes for the screen passes through here — panel bodies
 * and blade markup alike. It lives in its own file so there is exactly one
 * implementation of these rules: a second surface that rendered model HTML with
 * its own slightly different allowlist would be a hole with a changelog.
 *
 * The markup is treated as untrusted, and it genuinely is: it is written by a
 * model that has, moments earlier, been reading pages off the open web.
 */

/**
 * Paths that are genuinely on this machine's disk, as opposed to app-relative
 * URLs that happen to start with a slash. `/vite.svg` is one of our own static
 * assets; `/Users/you/shot.png` is a screenshot JARVIS just took.
 */
const DISK_PATH =
  /^\/(Users|home|root|Volumes|Applications|System|Library|private|tmp|var|opt|mnt|media|srv|data)\//

/**
 * Every media URL is rewritten to point at the bridge. Two destinations, for
 * different reasons.
 *
 * `/file` — a page served over http can't load `file:///…`, and the interesting
 * images (phone screenshots, generated art) land on disk as absolute paths.
 *
 * Only real disk paths qualify. Rewriting every src beginning with a slash also
 * caught the app's own assets, so `<img src="/vite.svg">` turned into a read of
 * `/vite.svg` on the host, 404'd, and rendered as 'image unavailable'.
 *
 * `/img` and `/media` — remote http(s) sources, proxied rather than refused. The
 * browser still only ever talks to localhost, which is what lets the page CSP
 * stay closed and stops markup that summarises an untrusted web page from
 * beaconing this machine's address to a host the model was told to use. It also
 * gets the bytes at all: news sites and image CDNs routinely block hotlinking.
 *
 * data:, blob: and app-relative URLs are left exactly as they are — nothing
 * leaves the page for those, so there is nothing to proxy.
 */
function rewriteSrc(el: Element, attr: 'src' | 'poster', route: 'img' | 'media') {
  const raw = el.getAttribute(attr) ?? ''
  if (!raw) return

  const path = raw.replace(/^file:\/\//, '')
  if (DISK_PATH.test(path)) {
    el.setAttribute(attr, `${BRIDGE_HTTP_URL}/file?path=${encodeURIComponent(path)}`)
    return
  }

  if (!/^https?:\/\//i.test(raw)) return
  // Already ours. Proxying the proxy would ask the bridge to fetch itself.
  if (raw.startsWith(`${BRIDGE_HTTP_URL}/`)) return
  el.setAttribute(attr, `${BRIDGE_HTTP_URL}/${route}?url=${encodeURIComponent(raw)}`)
}

function rewriteMedia(root: Element) {
  root.querySelectorAll('img').forEach((img) => rewriteSrc(img, 'src', 'img'))
  root.querySelectorAll('video').forEach((video) => {
    rewriteSrc(video, 'src', 'media')
    // The poster is a still, so it goes down the image route and gets that
    // route's tighter size cap and content-type check.
    rewriteSrc(video, 'poster', 'img')
  })
  // A <source> is only reachable inside <video> here, but its `type` is the
  // model's own declaration of what it is — honour it, so an image-typed source
  // isn't sent to an endpoint that will refuse it for the wrong content-type.
  root.querySelectorAll('source').forEach((source) => {
    const type = source.getAttribute('type') ?? ''
    rewriteSrc(source, 'src', /^image\//i.test(type) ? 'img' : 'media')
  })
}

/**
 * The only iframe destinations that exist. An iframe is the one way to play a
 * YouTube or Vimeo result inline — they will not hand over the media file — so
 * these three load direct rather than through the proxy, and the trade is that
 * the host list is closed and the paths are pinned. Everything else is removed
 * outright; there is no proxying an embed and no unknown host worth framing.
 */
const EMBED_HOSTS: Record<string, RegExp> = {
  'www.youtube-nocookie.com': /^\/embed\/[\w-]+/,
  'www.youtube.com': /^\/embed\/[\w-]+/,
  'player.vimeo.com': /^\/video\/\d+/,
}

/** Eleven characters in practice; bounded rather than exact, in case that moves. */
const YT_ID = /^[\w-]{6,20}$/

/**
 * Search results hand back `youtube.com/watch?v=ID` and `youtu.be/ID`, so that
 * is what the model writes. Rejecting those would mean showing nothing — rewrite
 * them into the cookieless embed form instead.
 */
function toEmbedUrl(url: URL): URL | null {
  const host = url.hostname.toLowerCase().replace(/^(?:www|m|music)\./, '')
  let id = ''
  if (host === 'youtube.com' && url.pathname === '/watch') id = url.searchParams.get('v') ?? ''
  else if (host === 'youtu.be') id = url.pathname.slice(1)
  if (!YT_ID.test(id)) return null
  return new URL(`https://www.youtube-nocookie.com/embed/${id}`)
}

function rewriteEmbeds(root: Element) {
  root.querySelectorAll('iframe').forEach((frame) => {
    let url: URL
    try {
      // Resolved against the page so a relative or protocol-relative src can't
      // slip past the host test by never being parsed at all.
      url = new URL(frame.getAttribute('src') ?? '', document.baseURI)
    } catch {
      frame.remove()
      return
    }
    const embed = toEmbedUrl(url) ?? url
    const path = EMBED_HOSTS[embed.hostname.toLowerCase()]
    if (!path || !path.test(embed.pathname)) {
      frame.remove()
      return
    }
    // Pinned rather than merely permitted: the host is known-good, so an http
    // embed is upgraded instead of dropped.
    embed.protocol = 'https:'
    frame.setAttribute('src', embed.toString())
  })
}

/**
 * Powerful features an embed may ask for. Everything a video player needs and
 * nothing that reaches the room the user is sitting in: `camera`, `microphone`,
 * `geolocation` and `display-capture` are the interesting omissions. The host is
 * allowlisted, but the `allow` attribute is written by the model, and a panel
 * summarising a hostile page should not be able to hand a frame the webcam —
 * even one YouTube would never use, because the prompt alone is the attack.
 */
const EMBED_FEATURES = new Set([
  'accelerometer', 'autoplay', 'clipboard-write', 'encrypted-media',
  'fullscreen', 'gyroscope', 'picture-in-picture', 'web-share',
])

/**
 * Attributes the model is not required to remember, and one it is not trusted
 * to choose.
 *
 * `referrerpolicy` because a proxied fetch already hides the user from the
 * origin server, and the embed hosts have no business being told which page
 * framed them either.
 *
 * The three video attributes because a <video> without `controls` is a still
 * frame the user cannot start, and on iOS one without `playsinline` hijacks the
 * whole screen the moment it plays. `preload="metadata"` keeps a panel with
 * several clips on it from pulling megabytes nobody asked for.
 */
function hardenMedia(root: Element) {
  root.querySelectorAll('img, video, iframe').forEach((el) => {
    el.setAttribute('referrerpolicy', 'no-referrer')
  })

  root.querySelectorAll('video').forEach((video) => {
    video.setAttribute('controls', '')
    video.setAttribute('preload', 'metadata')
    video.setAttribute('playsinline', '')
  })

  root.querySelectorAll('iframe[allow]').forEach((frame) => {
    // Each entry is a feature name optionally followed by an origin list. The
    // name is kept and the origin list dropped, which leaves the feature scoped
    // to the frame's own origin — the default, and the only one wanted here.
    const kept = (frame.getAttribute('allow') ?? '')
      .split(';')
      .map((part) => part.trim().split(/\s+/)[0].toLowerCase())
      .filter((feature) => EMBED_FEATURES.has(feature))
    if (kept.length) frame.setAttribute('allow', kept.join('; '))
    else frame.removeAttribute('allow')
  })
}

/**
 * The whole design-system vocabulary, and the only class names allowed to
 * survive. This has to be an allowlist rather than a `hud-` prefix test, and it
 * has to exist at all: `class` carries no URI, so DOMPurify never looks at its
 * value, and this stylesheet contains full-screen classes — `.ignition` and
 * `.boot` are both position:fixed, inset:0, opaque, above everything — so one
 * stray class token in model output blacks out the entire interface. `.hud-top`
 * and `.hud-bottom` are the same trap with a matching prefix, which is the
 * second reason a prefix test would not do.
 *
 * Kept in step with the list in the `display` tool description
 * (bridge/panels.mjs). A name there that is missing here is silently stripped,
 * which is the failure mode we want but not one the model can diagnose.
 */
const ALLOWED_CLASSES = new Set([
  'hud-rows', 'hud-row', 'hud-idx', 'hud-main', 'hud-label', 'hud-sub',
  'hud-tag', 'hud-metric', 'hud-unit', 'hud-note', 'hud-img', 'hud-caption',
  'hud-grid', 'hud-bar', 'hud-dim', 'hud-hot',
  'hud-gallery', 'hud-thumb', 'hud-video', 'hud-embed', 'hud-figure',
])

function narrowClasses(root: Element) {
  root.querySelectorAll('[class]').forEach((el) => {
    const kept = (el.getAttribute('class') ?? '')
      .split(/\s+/)
      .filter((c) => ALLOWED_CLASSES.has(c))
    if (kept.length) el.setAttribute('class', kept.join(' '))
    else el.removeAttribute('class')
  })
}

/**
 * Scripts, event handlers and styles are stripped; what survives is layout,
 * text and media, with every remote source pointed back at the bridge.
 */
export function sanitisePanelHtml(html: string): string {
  const doc = new DOMParser().parseFromString(
    DOMPurify.sanitize(html, {
      ALLOWED_TAGS: [
        'div', 'span', 'p', 'ul', 'ol', 'li', 'img', 'b', 'strong', 'em', 'i',
        'br', 'small', 'table', 'thead', 'tbody', 'tr', 'td', 'th', 'code', 'pre',
        // Showing a video result as a line of text was the polite version of
        // refusing to answer.
        'video', 'source', 'iframe',
      ],
      // No href — a HUD panel isn't clickable, and it keeps navigation off the
      // table entirely.
      ALLOWED_ATTR: [
        'class', 'src', 'alt', 'style',
        'controls', 'poster', 'loop', 'muted', 'playsinline', 'preload',
        'width', 'height', 'allow', 'allowfullscreen', 'referrerpolicy',
        'type', 'title',
      ],
      // Attributes that are not URLs and must not be judged as if they were.
      //
      // DOMPurify tests ALLOWED_URI_REGEXP against the value of *every*
      // attribute, not only the ones that carry a URI — anything not on its
      // inert list has to look like a permitted URL or it is dropped. Its own
      // default regexp ends in a catch-all for values that aren't scheme-shaped,
      // so this never shows up until you tighten the regexp, and then it bites:
      // with the list below removed, `type="video/mp4"` disappears off every
      // <source>, `width` and `height` off every embed. `src` and `poster` are
      // deliberately absent — those are real URLs and stay under the regexp.
      ADD_URI_SAFE_ATTR: [
        'controls', 'loop', 'muted', 'playsinline', 'preload', 'width',
        'height', 'allow', 'allowfullscreen', 'referrerpolicy', 'type',
      ],
      // http(s) is permitted here and then immediately taken away again:
      // rewriteMedia below turns every remote src into a bridge URL, so nothing
      // that survives this function actually points off the machine except an
      // allowlisted embed. Supplying ALLOWED_TAGS/ALLOWED_ATTR replaces
      // DOMPurify's defaults wholesale, so there is deliberately no FORBID_*
      // list here — one would read as defence in depth while doing nothing.
      ALLOWED_URI_REGEXP: /^(?:data:(?:image|video|audio)\/|file:\/\/|https?:\/\/|\/)/i,
    }),
    'text/html',
  )
  /**
   * `style` survives only for the --v custom property the progress bar uses.
   *
   * This narrowing is load-bearing security, not tidying up. DOMPurify performs
   * no CSS parsing whatsoever: `style` is one of its DEFAULT_URI_SAFE_ATTRIBUTES,
   * so it short-circuits before ALLOWED_URI_REGEXP is ever consulted and the
   * declaration block passes through verbatim. Delete this and
   * `style="position:fixed;inset:0;z-index:9999"` renders exactly as written.
   */
  doc.body.querySelectorAll('[style]').forEach((el) => {
    const style = el.getAttribute('style') ?? ''
    const v = /--v:\s*([\d.]+)/.exec(style)
    if (v) el.setAttribute('style', `--v:${v[1]}`)
    else el.removeAttribute('style')
  })
  narrowClasses(doc.body)
  // Order matters: rewriteEmbeds runs before hardenMedia so an iframe that is
  // about to be removed is never dressed up first, and both run after
  // narrowClasses so a dropped element takes its classes with it.
  rewriteMedia(doc.body)
  rewriteEmbeds(doc.body)
  hardenMedia(doc.body)
  return doc.body.innerHTML
}



================================================
FILE: src/ui/Suggestions.tsx
================================================
import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { useStore } from '../store'

/**
 * Rotating example commands, shown only while idle.
 *
 * A voice interface has no menus — nothing tells you what it can do. This is
 * the affordance. It disappears the moment JARVIS is doing anything, so it
 * never competes with the answer.
 *
 * Each line is phrased the way you'd actually say it, not as a feature name.
 */
const EXAMPLES = [
  'what happened in AI this week',
  'generate an image of the Mark Seven suit',
  'take a screenshot of my phone',
  "what's on my calendar tomorrow",
  'search for the best coffee near me',
  'read me the top story on Hacker News',
  'open my GitHub notifications',
  "summarise what's in my inbox",
  'find me a loading animation',
  "what's the weather looking like",
]

const ROTATE_MS = 4200

export function Suggestions() {
  const phase = useStore((s) => s.phase)
  const turns = useStore((s) => s.turns)
  const [i, setI] = useState(0)

  useEffect(() => {
    const id = setInterval(() => setI((n) => (n + 1) % EXAMPLES.length), ROTATE_MS)
    return () => clearInterval(id)
  }, [])

  // Only while genuinely idle, and only until the first exchange — once the
  // user knows how it works, the prompt is just clutter.
  if (phase !== 'dormant' || turns.length > 0) return null

  return (
    <div className="suggest">
      <span className="suggest-lead">try</span>
      <AnimatePresence mode="wait">
        <motion.span
          key={i}
          className="suggest-text"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.35 }}
        >
          “hey jarvis, {EXAMPLES[i]}”
        </motion.span>
      </AnimatePresence>
    </div>
  )
}



================================================
FILE: .claude/launch.json
================================================
{
  "version": "0.0.1",
  "configurations": [
    {
      "//": "autoPort is off on purpose. The bridge only accepts WebSocket origins on localhost:5173-5199 and 4173-4199, so a port picked outside that range starts a face that looks perfectly alive and can never reach the brain.",
      "name": "jarvis",
      "runtimeExecutable": "npm",
      "//writes": "Append \"--\", \"--writes\" here to let JARVIS act — click and type in Chrome, drive the phone, run shell. Left off by default so a fresh clone starts read-only, as the README promises.",
      "runtimeArgs": ["start"],
      "port": 5180,
      "autoPort": false
    }
  ]
}


