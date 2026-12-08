import api from './api'

/**
 * Reminders & Notifications endpoints:
 * - GET /reminders
 * - POST /reminders
 * - POST /reminders/sync-meeting/{id}
 * - POST /reminders/process-due
 * - PATCH /reminders/{id}
 * - POST /reminders/{id}/complete
 * - DELETE /reminders/{id}
 * - GET /notifications
 * - GET /notifications/unread-count
 * - PATCH /notifications/{id}/read
 * - PATCH /notifications/{id}/unread
 */
export const notificationService = {
  async listReminders(params = {}) {
    const { data } = await api.get('/reminders', { params })
    return data
  },

  async getReminder(reminderId) {
    const { data } = await api.get(`/reminders/${reminderId}`)
    return data
  },

  async createReminder(payload) {
    const { data } = await api.post('/reminders', payload)
    return data
  },

  async syncMeetingReminders(meetingId, timezone) {
    const { data } = await api.post(`/reminders/sync-meeting/${meetingId}`, null, {
      params: timezone ? { timezone } : undefined,
    })
    return data
  },

  async processDueReminders(translateNotifications = true) {
    const { data } = await api.post('/reminders/process-due', null, {
      params: { translate_notifications: translateNotifications },
    })
    return data
  },

  async updateReminder(reminderId, payload) {
    const { data } = await api.patch(`/reminders/${reminderId}`, payload)
    return data
  },

  async completeReminder(reminderId) {
    const { data } = await api.post(`/reminders/${reminderId}/complete`)
    return data
  },

  async deleteReminder(reminderId) {
    const { data } = await api.delete(`/reminders/${reminderId}`)
    return data
  },

  async listNotifications(params = {}) {
    const { data } = await api.get('/notifications', { params })
    return data
  },

  async getUnreadCount() {
    const { data } = await api.get('/notifications/unread-count')
    return data
  },

  async markAsRead(notificationId) {
    const { data } = await api.patch(`/notifications/${notificationId}/read`)
    return data
  },

  async markAllAsRead() {
    const { data } = await api.patch('/notifications/read-all')
    return data
  },

  async markAsUnread(notificationId) {
    const { data } = await api.patch(`/notifications/${notificationId}/unread`)
    return data
  },
}
