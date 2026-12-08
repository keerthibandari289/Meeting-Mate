import api from './api'

/**
 * Multilingual & User Language/Timezone endpoints:
 * - GET /languages
 * - GET /users/{user_id}/language
 * - PATCH /users/{user_id}/language
 * - PATCH /users/{user_id}/timezone
 */
export const languageService = {
  async listLanguages() {
    const { data } = await api.get('/languages')
    return data
  },

  async getUserLanguage(userId) {
    const { data } = await api.get(`/users/${userId}/language`)
    return data
  },

  async updateUserLanguage(userId, preferredLanguage) {
    const { data } = await api.patch(`/users/${userId}/language`, {
      preferred_language: preferredLanguage,
    })
    return data
  },

  async updateUserTimezone(userId, timezone) {
    const { data } = await api.patch(`/users/${userId}/timezone`, {
      timezone,
    })
    return data
  },
}
