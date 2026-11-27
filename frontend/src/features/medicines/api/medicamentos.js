import { apiJson } from '../../../shared/api/client'

export function searchMedicines(nombre, filters = {}, options = {}) {
  const { refresh = false, ...fetchOptions } = options
  const params = new URLSearchParams({ nombre })
  if (filters.commercialized) params.set('comercializado', filters.commercialized)
  if (filters.prescription) params.set('receta', filters.prescription)
  if (filters.laboratory?.trim()) params.set('laboratorio', filters.laboratory.trim())
  if (refresh) params.set('actualizar', 'true')
  return apiJson(`/api/medicamentos/buscar?${params}`, fetchOptions)
}

export function getMedicineByRegistration(nregistro, { refresh = false, ...options } = {}) {
  return apiJson(`/api/medicamentos/${encodeURIComponent(nregistro)}${refresh ? '?actualizar=true' : ''}`, options)
}
