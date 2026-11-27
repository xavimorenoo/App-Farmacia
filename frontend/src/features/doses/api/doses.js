import { apiJson } from '../../../shared/api/client'
import { captureOfflineSession, enqueueDoseMutation, isOfflineSessionCurrent, pendingDoseMutations, removeDoseMutation, setDoseMutationState } from '../../../shared/offline/store'

export const listDosesByDate = (date) => apiJson(`/api/doses?date=${encodeURIComponent(date)}`)
export const listUpcomingDoses = (limit = 12) => apiJson(`/api/doses/upcoming?limit=${limit}`)

async function mutateDose(action, doseId, notes, expectedVersion, idempotencyKey, occurredAt) {
  return apiJson(`/api/doses/${doseId}/${action}`, {
    method: 'PATCH',
    headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {},
    body: JSON.stringify({ notes: notes || null, expected_version: expectedVersion || null, ...(occurredAt ? { occurred_at: occurredAt } : {}) }),
  })
}

export const markDoseTaken = (doseId, notes, version, key) => mutateDose('taken', doseId, notes, version, key)
export const markDoseSkipped = (doseId, notes, version, key) => mutateDose('skipped', doseId, notes, version, key)
export const markDosePending = (doseId, notes, version, key) => mutateDose('pending', doseId, notes, version, key)

export async function mutateDoseOfflineAware(userId, action, dose, notes = null) {
  const session = await captureOfflineSession(userId).catch(() => null)
  const queued = await pendingDoseMutations(userId).catch(() => [])
  const existing = queued.find((item) => item.doseId === dose.id)
  if (existing?.attempted || existing?.state === 'conflict') throw new Error('Revisa o sincroniza el cambio pendiente de esta toma antes de cambiarla.')
  const idempotencyKey = crypto.randomUUID()
  const occurredAt = new Date().toISOString()
  let attempted = false
  try {
    if (!navigator.onLine || existing) throw new TypeError('offline')
    attempted = true
    return await mutateDose(action, dose.id, notes, dose.version, idempotencyKey, occurredAt)
  } catch (error) {
    if (!(error instanceof TypeError) && navigator.onLine) throw error
    await enqueueDoseMutation(userId, {
      action,
      doseId: dose.id,
      expectedVersion: dose.version,
      notes,
      idempotencyKey,
      occurredAt,
      scheduledAt: dose.scheduled_at,
      medicineName: dose.medicine_name,
      attempted,
    }, session)
    return { ...dose, status: action, taken_at: action === 'taken' ? occurredAt : null, queued: true }
  }
}

const running = new Map()

export function flushDoseQueue(userId) {
  if (!running.has(userId)) {
    const run = () => flush(userId)
    const promise = navigator.locks ? navigator.locks.request(`app-medica-sync:${userId}`, run) : run()
    running.set(userId, promise.finally(() => running.delete(userId)))
  }
  return running.get(userId)
}

async function flush(userId) {
  const mutations = await pendingDoseMutations(userId)
  const conflicts = []
  let sent = 0
  for (const mutation of mutations) {
    if (mutation.state === 'conflict') { conflicts.push(mutation); continue }
    if (!await isOfflineSessionCurrent(mutation.session)) break
    try {
      if (!await setDoseMutationState(userId, mutation.idempotencyKey, { attempted: true }, mutation.session)) break
      await mutateDose(
        mutation.action,
        mutation.doseId,
        mutation.notes,
        mutation.expectedVersion,
        mutation.idempotencyKey,
        mutation.occurredAt,
      )
      await removeDoseMutation(mutation.idempotencyKey, userId, mutation.session)
      sent += 1
    } catch (error) {
      if ([409, 404, 422].includes(error.status)) {
        const reason = error.status === 409 ? 'La toma ha cambiado en el servidor. Revisa el calendario.' : 'La toma ya no esta disponible o el cambio no es valido.'
        await setDoseMutationState(userId, mutation.idempotencyKey, { conflict: reason }, mutation.session)
        conflicts.push({ ...mutation, state: 'conflict', conflictReason: reason })
      }
      else throw error
    }
  }
  return { conflicts, sent }
}
