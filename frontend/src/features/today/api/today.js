import { apiJson } from '../../../shared/api/client'

export const getToday = (date) => apiJson(`/api/today?date=${encodeURIComponent(date)}`)
