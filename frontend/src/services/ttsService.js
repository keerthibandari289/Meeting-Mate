import api from './api'

/**
 * Text-to-Speech endpoints:
 * - GET /tts/languages
 * - POST /meetings/{id}/tts
 * - POST /meetings/{id}/tts/async
 * - GET /meetings/{id}/tts
 * - GET /tts/audio/{id}
 * - GET /tts/audio/{id}/file (returns audio Blob for authenticated <audio> playback)
 * - DELETE /tts/audio/{id}
 */
export const ttsService = {
  async listTtsLanguages() {
    const { data } = await api.get('/tts/languages')
    return data
  },

  async generateMeetingTts(meetingId, payload, { signal, timeout = 180000 } = {}) {
    const { data } = await api.post(`/meetings/${meetingId}/tts`, payload, {
      signal,
      timeout,
    })
    return data
  },

  async generateMeetingTtsAsync(meetingId, payload) {
    const { data } = await api.post(`/meetings/${meetingId}/tts/async`, payload)
    return data
  },

  async listMeetingTts(meetingId, params = {}) {
    const { data } = await api.get(`/meetings/${meetingId}/tts`, { params })
    return data
  },

  async getTtsMetadata(audioId) {
    const { data } = await api.get(`/tts/audio/${audioId}`)
    return data
  },

  async fetchTtsAudioBlob(audioId) {
    const response = await api.get(`/tts/audio/${audioId}/file`, {
      responseType: 'blob',
    })
    return response.data
  },

  async deleteTtsAudio(audioId) {
    const { data } = await api.delete(`/tts/audio/${audioId}`)
    return data
  },
}
