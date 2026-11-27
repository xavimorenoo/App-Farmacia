export function doseStatusLabel(status) {
  return {
    pending: 'Pendiente',
    taken: 'Tomada',
    skipped: 'Omitida',
    missed: 'Atrasada',
  }[status] || status
}

export function nextPendingDose(doses, now = Date.now()) {
  return doses
    .filter((dose) => dose.status === 'pending' && Date.parse(dose.scheduled_at) >= now)
    .sort((left, right) => new Date(left.scheduled_at) - new Date(right.scheduled_at))[0] || null
}
