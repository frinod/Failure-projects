/**
 * File upload — validates type and size client-side, then POSTs to /upload.
 * Returns the extracted text which the caller sends as a chat message.
 */

const BACKEND_URL = 'http://127.0.0.1:8787'
const MAX_BYTES = 20 * 1024 * 1024  // 20MB — matches server-side cap

const ALLOWED_EXTENSIONS = new Set([
  '.pdf', '.docx', '.xlsx', '.csv', '.txt',
  '.jpg', '.jpeg', '.png', '.webp',
])

export type UploadResult = {
  turnId: string
  text: string
  source: string
  filename: string
}

export class UploadError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'UploadError'
  }
}

function getExtension(filename: string): string {
  const i = filename.lastIndexOf('.')
  return i >= 0 ? filename.slice(i).toLowerCase() : ''
}

export async function uploadFile(file: File, turnId?: string): Promise<UploadResult> {
  const ext = getExtension(file.name)
  if (!ALLOWED_EXTENSIONS.has(ext)) {
    throw new UploadError(
      `Unsupported file type: ${ext}. Allowed: ${[...ALLOWED_EXTENSIONS].join(', ')}`
    )
  }
  if (file.size > MAX_BYTES) {
    throw new UploadError(`File too large: ${(file.size / 1024 / 1024).toFixed(1)}MB (max 20MB)`)
  }
  if (file.size === 0) {
    throw new UploadError('File is empty')
  }

  const form = new FormData()
  form.append('file', file)

  const url = new URL(`${BACKEND_URL}/upload`)
  if (turnId) url.searchParams.set('turn_id', turnId)

  const resp = await fetch(url.toString(), { method: 'POST', body: form })

  if (!resp.ok) {
    const detail = await resp.json().catch(() => ({ detail: resp.statusText }))
    throw new UploadError(detail.detail ?? `Upload failed: ${resp.status}`)
  }

  const data = await resp.json()
  return {
    turnId: data.turn_id,
    text: data.text,
    source: data.source,
    filename: file.name,
  }
}
