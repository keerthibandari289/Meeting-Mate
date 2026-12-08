import api from './api'

/**
 * Protected Meeting Analytics service:
 * - GET /analytics/overview
 */
export const analyticsService = {
  async getOverview({
    startDate = '',
    endDate = '',
    status = '',
    search = '',
    granularity = 'daily',
  } = {}) {
    const params = {}
    if (startDate) params.start_date = startDate
    if (endDate) params.end_date = endDate
    if (status) params.status = status
    if (search && search.trim()) params.search = search.trim()
    if (granularity) params.granularity = granularity

    const { data } = await api.get('/analytics/overview', { params })
    return data
  },
}
