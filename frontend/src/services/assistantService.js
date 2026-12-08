import api from './api'

/**
 * AI Meeting Assistant endpoints:
 * - POST /assistant/chat
 * - DELETE /assistant/conversations/:conversationId
 */
export const assistantService = {
  async sendMessage({ message, conversation_id = null, language = null }) {
    const payload = {
      message,
      conversation_id,
    }
    if (language) {
      payload.language = language
    }
    const { data } = await api.post('/assistant/chat', payload, {
      timeout: 60000,
    })
    return data
  },

  async clearConversation(conversationId) {
    if (!conversationId) return null
    const { data } = await api.delete(
      `/assistant/conversations/${encodeURIComponent(conversationId)}`,
    )
    return data
  },
}
