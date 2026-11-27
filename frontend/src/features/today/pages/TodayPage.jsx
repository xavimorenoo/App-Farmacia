import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Bot,
  CalendarCheck,
  Check,
  CircleOff,
  Clock3,
  Pill,
  Plus,
  ScanLine,
  Search,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { getToday } from '../api/today'
import { useAuth } from '../../auth/model/AuthContext'
import { nextPendingDose } from '../../doses/model/doseStatus'
import { DoseStatus, DoseStatusIcon } from '../../doses/components/DoseStatus'
import { useDoseMutation } from '../../doses/hooks/useDoseMutation'
import { offlineQuery } from '../../../shared/offline/query'
import { withOfflineDoseChanges } from '../../doses/model/offlineDoseState'
import { queryKeys } from '../../../shared/api/queryKeys'
import { formatLongDate, formatTime, relativeTime, toLocalDate } from '../../../shared/utils/dateTime'
import { useClock } from '../../../shared/hooks/useClock'

export function TodayPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const now = useClock()
  const today = toLocalDate(new Date(now), user.timezone)
  const query = useQuery({
    queryKey: queryKeys.today(user.id, today),
    networkMode: 'always',
    refetchInterval: 30000,
    queryFn: async () => {
      const result = await offlineQuery(user.id, `today:${today}`, () => getToday(today), (data) => withOfflineDoseChanges(user.id, data, 'today'))
      return { ...result.data, offline: result.offline }
    },
  })

  const doseMutation = useDoseMutation({
    userId: user.id,
    onUpdated: (updated) => {
      queryClient.setQueryData(queryKeys.today(user.id, today), (current) => {
        if (!current) return current
        const doses = current.doses.map((dose) => dose.id === updated.id ? { ...dose, ...updated } : dose)
        const nextDose = nextPendingDose(doses)
        const next = {
          ...current,
          next_dose: current.next_dose?.id === updated.id ? nextDose : current.next_dose,
          doses,
        }
        return next
      })
    },
  })

  if (query.isLoading) return <PageState title="Preparando tu día" text="Consultando tomas y tratamientos confirmados." loading />
  if (query.isError) return <PageState title="No se pudo cargar tu agenda" text={query.error.message} error />

  const data = query.data
  const nextDose = data.next_dose
  return (
    <div className="page-stack">
      <header className="page-title-row">
        <div><h1>Hoy</h1><p>{formatLongDate(today)} · {user.timezone || 'Zona del dispositivo'}</p></div>
        {data.offline && <span className="sync-pill sync-pill-offline" role="status">Datos guardados sin conexión</span>}
      </header>
      {doseMutation.isError && <div className="inline-alert inline-alert-error" role="alert">{doseMutation.error.message}</div>}

      <section className="today-grid">
        <div className="today-primary-column">
          <section className="next-dose-panel" aria-labelledby="next-dose-title">
            <div className="panel-label"><Clock3 size={18} /><h2 id="next-dose-title">Próxima toma</h2>{nextDose && <small>{toLocalDate(new Date(nextDose.scheduled_at), user.timezone) === today ? 'Hoy' : formatLongDate(toLocalDate(new Date(nextDose.scheduled_at), user.timezone))}</small>}</div>
            {nextDose ? (
              <>
                <div className="next-dose-main">
                  <div><h3>{nextDose.medicine_name}</h3><p>{nextDose.dosage_text}</p>{nextDose.instructions && <small>{nextDose.instructions}</small>}</div>
                  <div className="next-dose-time" title={relativeTime(nextDose.scheduled_at, now)}><strong>{formatTime(nextDose.scheduled_at, user.timezone)}</strong><DoseStatus status={nextDose.status} /></div>
                </div>
                <div className="next-dose-actions">
                  <button className="button button-success" type="button" disabled={doseMutation.isPending} onClick={() => doseMutation.mutate({ action: 'taken', dose: nextDose })}><Check />Marcar tomada</button>
                  <button className="button button-outline" type="button" disabled={doseMutation.isPending} onClick={() => doseMutation.mutate({ action: 'skipped', dose: nextDose })}><CircleOff />Omitir</button>
                </div>
              </>
            ) : <EmptyInline icon={CalendarCheck} title={data.offline ? 'No hay más tomas en la agenda guardada' : 'No hay más tomas programadas'} text="Consulta el calendario o crea un nuevo tratamiento." />}
          </section>

          <section className="section-panel daily-agenda">
            <div className="panel-heading"><h2>Tu día</h2><Link to="/calendario">Ver calendario <ArrowRight size={16} /></Link></div>
            {data.doses.length ? data.doses.map((dose) => (
              <article className="agenda-row" key={dose.id}>
                <time>{formatTime(dose.scheduled_at, user.timezone)}</time>
                <span className={`status-marker status-marker-${dose.status}`}><DoseStatusIcon status={dose.status} /></span>
                <div><strong>{dose.medicine_name}</strong><small>{dose.dosage_text}</small></div>
                <DoseStatus status={dose.status} />
              </article>
            )) : <EmptyInline icon={CalendarCheck} title="Sin tomas para hoy" text="Las dosis aparecerán aquí cuando crees un tratamiento." />}
          </section>
        </div>

        <aside className="today-side-column">
          <section className="section-panel">
            <div className="panel-heading"><h2>Tratamientos activos</h2><Link to="/tratamientos">Ver todos</Link></div>
            <div className="treatment-summary-number"><strong>{data.treatment_summary.active}</strong><span>activos</span></div>
            <div className="compact-treatment-list">
              {data.active_treatments.slice(0, 4).map((treatment) => (
                <Link to="/tratamientos" key={treatment.id}><Pill size={18} /><span><strong>{treatment.medicine_name}</strong><small>{treatment.dosage_text}</small></span><ArrowRight size={16} /></Link>
              ))}
              {!data.active_treatments.length && <p className="muted">No hay tratamientos activos.</p>}
            </div>
          </section>

          <section className="section-panel">
            <h2>Acciones rápidas</h2>
            <div className="quick-action-grid">
              <Link to="/recetas?mode=camera"><ScanLine /><span><strong>Escanear receta</strong><small>Cámara, imagen o PDF</small></span><ArrowRight /></Link>
              <Link to="/tratamientos?nuevo=1"><Plus /><span><strong>Añadir tratamiento</strong><small>Introducción manual</small></span><ArrowRight /></Link>
              <Link to="/medicamentos"><Search /><span><strong>Buscar medicamento</strong><small>Información oficial CIMA</small></span><ArrowRight /></Link>
            </div>
          </section>

          <section className="assistant-preview">
            <Link to="/asistente"><Bot /><span><strong>Abrir asistente</strong><small>Calendario e información oficial</small></span><ArrowRight /></Link>
          </section>
        </aside>
      </section>
    </div>
  )
}

function PageState({ title, text, error, loading }) {
  return <section className={`page-state ${error ? 'page-state-error' : ''}`}>{loading && <span className="spinner" />}<h1>{title}</h1><p>{text}</p></section>
}

function EmptyInline({ icon: Icon, title, text }) {
  return <div className="empty-inline"><Icon /><div><strong>{title}</strong><p>{text}</p></div></div>
}
