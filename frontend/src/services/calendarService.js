import api from './api'

/**
 * Calendar Events & AI Meeting Suggestions endpoints:
 * - GET /calendar/events
 * - POST /calendar/events
 * - GET /calendar/events/{id}
 * - PATCH /calendar/events/{id}
 * - DELETE /calendar/events/{id}
 * - POST /meetings/{id}/suggestions/extract
 * - GET /meetings/{id}/suggestions
 * - GET /suggestions
 * - POST /suggestions/{id}/confirm
 * - POST /suggestions/{id}/reject
 */
export const calendarService = {
  async listEvents(params = {}) {
    const { data } = await api.get('/calendar/events', { params })
    return data
  },

  async getEvent(eventId) {
    const { data } = await api.get(`/calendar/events/${eventId}`)
    return data
  },

  async createEvent(payload) {
    const { data } = await api.post('/calendar/events', payload)
    return data
  },

  async updateEvent(eventId, payload) {
    const { data } = await api.patch(`/calendar/events/${eventId}`, payload)
    return data
  },

  async deleteEvent(eventId) {
    const { data } = await api.delete(`/calendar/events/${eventId}`)
    return data
  },

  async extractMeetingSuggestions(meetingId) {
    const { data } = await api.post(`/meetings/${meetingId}/suggestions/extract`)
    return data
  },

  async getMeetingSuggestions(meetingId) {
    const { data } = await api.get(`/meetings/${meetingId}/suggestions`)
    return data
  },

  async listSuggestions(params = {}) {
    const { data } = await api.get('/suggestions', { params })
    return data
  },

  async confirmSuggestion(suggestionId, payload) {
    const { data } = await api.post(`/suggestions/${suggestionId}/confirm`, payload)
    return data
  },

  async rejectSuggestion(suggestionId) {
    const { data } = await api.post(`/suggestions/${suggestionId}/reject`)
    return data
  },
}
