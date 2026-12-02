/**
 * Clipboard — notify-first, never auto-inject.
 *
 * Flow:
 *   1. User grants clipboard permission
 *   2. Content detected → UI notified (pendingClipboard state)
 *   3. User clicks "Analyze" → content sent to Brain via CLIPBOARD_SUBMIT
 *   4. Sensitive content is flagged but still requires user approval
 *
 * Clipboard content is NEVER written to memory without explicit user action.
 */

export type ClipboardContent = {
  text: string
  length: number
  preview: string   // first 120 chars for UI display
}

export class ClipboardError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ClipboardError'
  }
}

export async function readClipboard(): Promise<ClipboardContent> {
  if (!navigator.clipboard?.readText) {
    throw new ClipboardError('Clipboard API not available in this browser.')
  }

  let text: string
  try {
    text = await navigator.clipboard.readText()
  } catch (err) {
    if (err instanceof DOMException && err.name === 'NotAllowedError') {
      throw new ClipboardError('Clipboard permission denied.')
    }
    throw new ClipboardError('Could not read clipboard.')
  }

  if (!text.trim()) {
    throw new ClipboardError('Clipboard is empty.')
  }

  return {
    text,
    length: text.length,
    preview: text.slice(0, 120) + (text.length > 120 ? '…' : ''),
  }
}
