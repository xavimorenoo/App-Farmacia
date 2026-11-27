import { Check, CircleOff, ClipboardList, Clock3, MoreHorizontal, Trash2 } from 'lucide-react'

import { ActionMenu } from '../../../shared/ui/ActionMenu'
import { formatLongDate } from '../../../shared/utils/dateTime'

export function TreatmentList({ treatments, onEdit, onDelete, onStatusChange }) {
  if (!treatments.length) return <div className="page-state"><h2>No hay tratamientos</h2><p>Crea un tratamiento manualmente o desde una receta revisada.</p></div>

  return (
    <div className="treatment-list">
      {treatments.map((treatment) => (
        <article className="treatment-row" key={treatment.id}>
          <div><h2>{treatment.medicine_name}</h2><p>{treatment.dosage_text}</p><small>{formatLongDate(treatment.start_date)} - {formatLongDate(treatment.end_date)}</small></div>
          <div><span className={`status-badge status-${treatment.status}`}>{statusLabel(treatment.status)}</span><p>{treatment.frequency_type === 'every_hours' ? `Cada ${treatment.frequency_value} horas` : treatment.specific_times?.join(' · ')}</p><small>{treatment.timezone}</small></div>
          <div className="review-actions">
            <button className="secondary-action" type="button" onClick={() => onEdit(treatment)}><ClipboardList aria-hidden="true" />Editar</button>
            <ActionMenu label={`Más acciones de ${treatment.medicine_name}`} trigger={<MoreHorizontal aria-hidden="true" />}>
              {treatment.status !== 'active' && <button type="button" onClick={() => onStatusChange(treatment, 'active')}><Check />Activar</button>}
              {treatment.status !== 'paused' && <button type="button" onClick={() => onStatusChange(treatment, 'paused')}><Clock3 />Pausar</button>}
              {treatment.status !== 'completed' && <button type="button" onClick={() => onStatusChange(treatment, 'completed')}><Check />Completar</button>}
              {treatment.status !== 'cancelled' && <button type="button" onClick={() => onStatusChange(treatment, 'cancelled')}><CircleOff />Cancelar</button>}
              <button className="danger-action" type="button" onClick={() => onDelete(treatment)}><Trash2 />Eliminar</button>
            </ActionMenu>
          </div>
        </article>
      ))}
    </div>
  )
}

function statusLabel(status) {
  return { active: 'Activo', paused: 'Pausado', completed: 'Completado', cancelled: 'Cancelado' }[status] ?? status
}
