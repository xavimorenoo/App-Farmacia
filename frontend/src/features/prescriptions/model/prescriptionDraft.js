export function emptyPrescriptionItem() {
  return {
    nombre_medicamento: '',
    dosis: '',
    frecuencia: '',
    duracion: '',
    instrucciones: '',
    confidence: 0,
  }
}

export function normalizePrescriptionItems(items) {
  if (!items?.length) return [emptyPrescriptionItem()]
  return items.map((item) => ({ ...emptyPrescriptionItem(), ...item }))
}

export function sanitizePrescriptionItems(items) {
  return items.map((item) => ({
    nombre_medicamento: emptyToNull(item.nombre_medicamento),
    dosis: emptyToNull(item.dosis),
    frecuencia: emptyToNull(item.frecuencia),
    duracion: emptyToNull(item.duracion),
    instrucciones: emptyToNull(item.instrucciones),
    confidence: item.confidence ?? 1,
  }))
}

export function prescriptionReviewError(items, confirmed) {
  if (!items.length || items.length > 20) return 'Revisa entre 1 y 20 medicamentos.'
  if (items.some((item) => !item.nombre_medicamento?.trim() || !item.dosis?.trim())) return 'Completa el nombre y la dosis de cada medicamento desde la receta. No se deducen automaticamente.'
  if (!confirmed) return 'Confirma que has revisado los cinco campos, incluidos los no indicados.'
  return ''
}

function emptyToNull(value) {
  const trimmed = value?.trim()
  return trimmed || null
}
