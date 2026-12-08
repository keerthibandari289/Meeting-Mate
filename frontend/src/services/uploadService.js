import api from './api'

// Generous timeout (10 minutes) for large audio uploads up to 1 GB while still detecting stalled connections.
const DEFAULT_UPLOAD_TIMEOUT_MS = 600000

/**
 * Audio Upload & Duration endpoints:
 * - POST /audio/upload (multipart/form-data)
 * - POST /audio/duration (audio/wav binary stream)
 */
export const uploadService = {
  async uploadAudio(file, options = {}) {
    const configOrCallback =
      typeof options === 'function' ? { onUploadProgress: options } : options || {}
    const {
      onUploadProgress,
      signal,
      timeout = DEFAULT_UPLOAD_TIMEOUT_MS,
    } = configOrCallback

    const formData = new FormData()
    formData.append('file', file)

    const { data } = await api.post('/audio/upload', formData, {
      onUploadProgress,
      signal,
      timeout,
    })
    return data
  },

  async measureWavDuration(file, { signal } = {}) {
    const { data } = await api.post('/audio/duration', file, {
      headers: {
        'Content-Type': 'audio/wav',
      },
      signal,
    })
    return data
  },
}
