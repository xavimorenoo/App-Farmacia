import { pendingDoseMutations, readOfflineCache } from '../../../shared/offline/store'
import { nextPendingDose } from './doseStatus'

export async function withOfflineDoseChanges(userId, value, kind = 'doses') {
  const changes = await pendingDoseMutations(userId).catch(() => [])
  const pending = new Map(changes.filter((item) => item.state !== 'conflict').map((item) => [item.doseId, item]))
  const apply = (dose) => {
    const change = dose && pending.get(dose.id)
    const updated = change ? { ...dose, status: change.action, notes: change.notes, taken_at: change.action === 'taken' ? change.occurredAt : null, queued: true } : dose
    return updated?.status === 'pending' && Date.parse(updated.scheduled_at) < Date.now() ? { ...updated, status: 'missed' } : updated
  }
  if (kind === 'today') {
    const doses = value.doses.map(apply)
    const next = apply(value.next_dose)
    if (next && next.status === 'pending') return { ...value, doses, next_dose: next }
    const upcoming = await readOfflineCache(userId, 'upcoming').catch(() => null)
    const knownUpcoming = value.next_dose ? (upcoming || []).filter((dose) => Date.parse(dose.scheduled_at) >= Date.parse(value.next_dose.scheduled_at)).map(apply) : []
    const candidates = [...doses, ...(next ? [next] : []), ...knownUpcoming]
    return { ...value, doses, next_dose: nextPendingDose(candidates) }
  }
  const doses = value.map(apply)
  return kind === 'upcoming' ? doses.filter((dose) => dose.status === 'pending') : doses
}
