import { BellRing, Check, CircleOff, RotateCcw } from 'lucide-react'

import { formatTime } from '../../../shared/utils/dateTime'
import { DoseStatus, DoseStatusIcon } from './DoseStatus'

export function DoseCard({ dose, onTaken, onSkipped, onPending, showDate = false, timeZone, busy = false }) {
  function skip() {
    const notes = window.prompt('Nota opcional')
    if (notes !== null) onSkipped(dose, notes)
  }
  return (
    <article className={`dose-row dose-${dose.status}`}>
      <time dateTime={dose.scheduled_at}>{showDate && <small>{new Intl.DateTimeFormat('es-ES', { day: 'numeric', month: 'short', timeZone }).format(new Date(dose.scheduled_at))}</small>}{formatTime(dose.scheduled_at, timeZone)}</time>
      <DoseStatusIcon className="dose-state-icon" status={dose.status} />
      <div className="dose-copy"><h3>{dose.medicine_name}</h3><p>{dose.dosage_text}</p>{dose.instructions && <small>{dose.instructions}</small>}</div>
      {dose.notification_scheduled && <BellRing className="dose-reminder-icon" size={17} aria-label="Recordatorio activado" />}
      <DoseStatus status={dose.status} />
      <div className="dose-actions">
        {dose.status !== 'taken' && <button className="button button-success" type="button" disabled={busy} onClick={() => onTaken(dose)}><Check />Tomada</button>}
        {dose.status !== 'skipped' && <button className="button button-warning" type="button" disabled={busy} onClick={skip}><CircleOff />Omitir</button>}
        {dose.status !== 'pending' && dose.status !== 'missed' && <button className="button button-outline" type="button" disabled={busy} onClick={() => onPending(dose)}><RotateCcw />Pendiente</button>}
      </div>
    </article>
  )
}
