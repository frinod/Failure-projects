/**
 * Screen capture — one-shot only, explicit user permission each time.
 * Never continuous. Captured image is discarded after sending.
 */

export type ScreenCaptureResult = {
  base64: string
  mimeType: string
  width: number
  height: number
}

export class ScreenCaptureError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ScreenCaptureError'
  }
}

export async function captureScreen(): Promise<ScreenCaptureResult> {
  if (!navigator.mediaDevices?.getDisplayMedia) {
    throw new ScreenCaptureError('Screen capture is not supported in this browser.')
  }

  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: 1 },  // single frame is enough
      audio: false,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'NotAllowedError') {
      throw new ScreenCaptureError('Screen capture permission denied.')
    }
    throw new ScreenCaptureError('Could not capture screen.')
  }

  try {
    const track = stream.getVideoTracks()[0]
    const settings = track.getSettings()

    // Draw one frame to a canvas
    const video = document.createElement('video')
    video.srcObject = stream
    await new Promise<void>((resolve) => { video.onloadedmetadata = () => resolve() })
    await video.play()

    const canvas = document.createElement('canvas')
    canvas.width = settings.width ?? video.videoWidth
    canvas.height = settings.height ?? video.videoHeight
    const ctx = canvas.getContext('2d')!
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)

    // Stop the stream immediately — do not retain screen data
    stream.getTracks().forEach(t => t.stop())
    video.srcObject = null

    const dataUrl = canvas.toDataURL('image/jpeg', 0.85)
    const base64 = dataUrl.split(',')[1]

    return {
      base64,
      mimeType: 'image/jpeg',
      width: canvas.width,
      height: canvas.height,
    }
  } catch (err) {
    stream.getTracks().forEach(t => t.stop())
    throw new ScreenCaptureError(`Screen capture failed: ${err}`)
  }
}
