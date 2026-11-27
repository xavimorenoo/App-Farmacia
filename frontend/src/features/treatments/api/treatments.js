import { apiJson } from '../../../shared/api/client'

export const listTreatments = () => apiJson('/api/treatments')
export const createTreatment = (payload) => apiJson('/api/treatments', { method: 'POST', body: JSON.stringify(payload) })
export const updateTreatment = (id, payload) => apiJson(`/api/treatments/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
export const deleteTreatment = ({ id, version }) => apiJson(`/api/treatments/${id}?expected_version=${version}`, { method: 'DELETE' })
