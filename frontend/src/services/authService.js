import api from './api'

/**
 * Auth endpoints:
 * - POST /auth/register
 * - POST /auth/login
 * - POST /auth/forgot-password
 * - GET /auth/reset-password/validate
 * - POST /auth/reset-password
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
  }) {
    const { data } = await api.post('/auth/register', {
      name,
      email,
      password,
      confirm_password,
      preferred_language,
      timezone,
    })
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

  async forgotPassword({ email }) {
    const { data } = await api.post('/auth/forgot-password', { email })
    return data
  },

  async validateResetToken({ token }) {
    const { data } = await api.get('/auth/reset-password/validate', {
      params: { token },
    })
    return data
  },

  async resetPassword({ token, new_password, confirm_password }) {
    const { data } = await api.post('/auth/reset-password', {
      token,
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
