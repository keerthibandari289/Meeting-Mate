import api from './api'

/**
 * Auth endpoints:
 * - POST /auth/register
 * - POST /auth/login
 * - POST /auth/password/update
 * - POST /auth/password/set
 * - GET /auth/me
 * - GET /health
 */
export const authService = {
  async register({
    name,
    email,
    password,
    confirm_password,
    preferred_language = 'en',
    timezone = 'UTC',
    mobile_number = '',
  }) {
    const payload = {
      name,
      email,
      password,
      confirm_password,
      preferred_language,
      timezone,
    }
    const cleanedMobile = typeof mobile_number === 'string' ? mobile_number.trim() : ''
    if (cleanedMobile) {
      payload.mobile_number = cleanedMobile
    }
    const { data } = await api.post('/auth/register', payload)
    return data
  },

  async login({ email, password, remember_me = false }) {
    const { data } = await api.post('/auth/login', {
      email,
      password,
      remember_me,
    })
    return data
  },

  async updatePassword({ email, current_password, new_password, confirm_password }) {
    const { data } = await api.post('/auth/password/update', {
      email,
      current_password,
      new_password,
      confirm_password,
    })
    return data
  },

  async setAccountPassword({ new_password, confirm_password, current_password }) {
    const { data } = await api.post('/auth/password/set', {
      new_password,
      confirm_password: confirm_password || null,
      current_password: current_password || null,
    })
    return data
  },

  async getCurrentUser() {
    const { data } = await api.get('/auth/me')
    return data
  },

  async getHealth() {
    const { data } = await api.get('/health')
    return data
  },
}
