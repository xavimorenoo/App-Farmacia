import { apiFetch, apiJson, responseMessage } from '../../../shared/api/client'

export async function uploadPrescriptionForOcr(file, sourceType, options = {}) {
  const { rotationDegrees = 0, ...fetchOptions } = options
  const formData = new FormData()
  formData.append('file', file)
  if (sourceType) formData.append('source_type', sourceType)
  if (rotationDegrees) formData.append('rotation_degrees', String(rotationDegrees))
  const response = await apiFetch('/api/recetas/ocr', { ...fetchOptions, method: 'POST', body: formData })
  if (!response.ok) throw new Error(await responseMessage(response, 'No se pudo procesar la receta.'))
  return response.json()
}

export const createManualPrescriptionDraft = (items, options = {}) => apiJson('/api/recetas/manual', {
  ...options,
  method: 'POST',
  body: JSON.stringify({ items }),
})

export const confirmPrescriptionDraft = (draftId, items) => apiJson(
  `/api/recetas/${encodeURIComponent(draftId)}/confirmar`,
  { method: 'POST', body: JSON.stringify({ items, review_confirmed: true }) },
)
