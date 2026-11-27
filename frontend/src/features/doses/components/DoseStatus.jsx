import { Check, CircleAlert, CircleOff, Clock3 } from 'lucide-react'

import { doseStatusLabel } from '../model/doseStatus'

export function DoseStatusIcon({ status, ...props }) {
  const Icon = { taken: Check, missed: CircleAlert, skipped: CircleOff }[status] || Clock3
  return <Icon size={20} aria-hidden="true" {...props} />
}

export function DoseStatus({ status }) {
  return <span className={`status-badge status-${status}`}><DoseStatusIcon status={status} />{doseStatusLabel(status)}</span>
}
