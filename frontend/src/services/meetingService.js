import api from './api'

/**
 * Meetings, Action Items & Meeting Translation endpoints:
 * - GET /meetings
 * - GET /meetings/search
 * - GET /meetings/filter
 * - GET /meetings/{id}
 * - GET /meetings/{id}/status
 * - POST /meetings/process
 * - POST /meetings/process-file
 * - POST /meetings/process-async
 * - PATCH /meetings/{id}
 * - DELETE /meetings/{id}
 * - POST /meetings/{id}/translate
 * - GET /meetings/{id}/translation
 * - GET /action-items
 * - PATCH /action-items/{id}
 */
export const meetingService = {
  async listMeetings(params = {}) {
    const { data } = await api.get('/meetings', { params })
    return data
  },

  async searchMeetings(q) {
    const { data } = await api.get('/meetings/search', { params: { q } })
    return data
  },

  async filterMeetings(params = {}) {
    const { data } = await api.get('/meetings/filter', { params })
    return data
  },

  async getMeeting(meetingId) {
    const { data } = await api.get(`/meetings/${meetingId}`)
    return data
  },

  async getMeetingStatus(meetingId) {
    const { data } = await api.get(`/meetings/${meetingId}/status`)
    return data
  },

  async processUploadedMeeting({ uploadId, title, targetLanguage, meetingDate }) {
    const { data } = await api.post('/meetings/process', {
      upload_id: uploadId,
      title,
      target_language: targetLanguage || undefined,
      meeting_date: meetingDate || undefined,
    })
    return data
  },

  async processUploadedMeetingAsync({ uploadId, title, targetLanguage, meetingDate }) {
    const { data } = await api.post('/meetings/process-async', {
      upload_id: uploadId,
      title,
      target_language: targetLanguage || undefined,
      meeting_date: meetingDate || undefined,
    })
    return data
  },

  async processMeetingFile({ file, title, targetLanguage, meetingDate, onUploadProgress }) {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('title', title)
    if (targetLanguage) formData.append('target_language', targetLanguage)
    if (meetingDate) formData.append('meeting_date', meetingDate)

    const { data } = await api.post('/meetings/process-file', formData, {
      onUploadProgress,
    })
    return data
  },

  async updateMeeting(meetingId, payload) {
    const { data } = await api.patch(`/meetings/${meetingId}`, payload)
    return data
  },

  async deleteMeeting(meetingId) {
    const { data } = await api.delete(`/meetings/${meetingId}`)
    return data
  },

  async translateMeeting(meetingId, { targetLanguage, forceRefresh = false, retryFailed = false } = {}) {
    const { data } = await api.post(`/meetings/${meetingId}/translate`, {
      target_language: targetLanguage || undefined,
      force_refresh: forceRefresh,
      retry_failed: retryFailed,
    })
    return data
  },

  async startMeetingTranslation(meetingId, { targetLanguage, forceRefresh = false, retryFailed = false } = {}) {
    const { data } = await api.post(`/meetings/${meetingId}/translate/start`, {
      target_language: targetLanguage || undefined,
      force_refresh: forceRefresh,
      retry_failed: retryFailed,
    })
    return data
  },

  async getTranslationProgress(meetingId, { language } = {}) {
    const { data } = await api.get(`/meetings/${meetingId}/translate/progress`, {
      params: {
        ...(language ? { language } : {}),
      },
    })
    return data
  },

  async getMeetingTranslation(meetingId, { language, autoTranslate = true } = {}) {
    const { data } = await api.get(`/meetings/${meetingId}/translation`, {
      params: {
        ...(language ? { language } : {}),
        auto_translate: autoTranslate,
      },
    })
    return data
  },

  async listActionItems(params = {}) {
    const { data } = await api.get('/action-items', { params })
    return data
  },

  async updateActionItem(actionItemId, payload) {
    const { data } = await api.patch(`/action-items/${actionItemId}`, payload)
    return data
  },

  async listFollowUps(params = {}) {
    const { data } = await api.get('/follow-ups', { params })
    return data
  },
}
