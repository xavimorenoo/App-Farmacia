import { RefreshCw, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { toLocalDate } from '../../shared/utils/dateTime'

export function SyncStatus({ sync, online }) {
  if (!sync.message && !sync.pendingCount && !sync.conflicts.length) return null
  return <section className="sync-warning" aria-label="Sincronizacion de tomas">
    <div className="sync-status-heading">
      <p role="status">{sync.message || (sync.conflicts.length ? 'Hay cambios locales que requieren revision.' : `${sync.pendingCount} cambios guardados en este dispositivo, pendientes de sincronizar.`)}</p>
      <button className="button button-quiet" type="button" onClick={sync.retry} disabled={!online}><RefreshCw size={18} />Reintentar</button>
    </div>
    {sync.conflicts.length > 0 && <details className="sync-conflicts">
      <summary>Revisar {sync.conflicts.length} cambios</summary>
      <ul>{sync.conflicts.map((change) => <li key={change.idempotencyKey}>
        <div><strong>{change.medicineName || 'Toma guardada'}</strong><p>{change.conflictReason}</p></div>
        <div className="sync-conflict-actions">
          <Link className="button" to={change.scheduledAt ? `/calendario?date=${toLocalDate(new Date(change.scheduledAt))}` : '/calendario'}>Ver en calendario</Link>
          <button className="button button-quiet" type="button" onClick={() => sync.discard(change)}><Trash2 size={18} />Descartar cambio local</button>
        </div>
      </li>)}</ul>
    </details>}
  </section>
}
