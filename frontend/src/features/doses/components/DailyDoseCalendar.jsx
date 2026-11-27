import { BellRing, CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'

import { formatLongDate, shiftLocalDate, toLocalDate } from '../../../shared/utils/dateTime'
import { DoseCard } from './DoseCard'

export function DailyDoseCalendar({ selectedDate, doses, onDateChange, onTaken, onSkipped, onPending, timeZone, busy }) {
  function shiftDate(days) {
    onDateChange(shiftLocalDate(selectedDate, days))
  }

  return (
    <section className="section-panel calendar-workspace">
      <div className="calendar-header">
        <button type="button" className="icon-button" onClick={() => shiftDate(-1)} aria-label="Día anterior"><ChevronLeft /></button>
        <div><h2>{formatLongDate(selectedDate)}</h2></div>
        <button type="button" className="icon-button" onClick={() => shiftDate(1)} aria-label="Día siguiente"><ChevronRight /></button>
        <button type="button" className="button button-quiet calendar-today" onClick={() => onDateChange(toLocalDate(new Date(), timeZone))}><CalendarDays aria-hidden="true" />Hoy</button>
      </div>
      <WeekStrip selectedDate={selectedDate} onDateChange={onDateChange} />

      {!doses.length && <div className="empty-inline calendar-empty"><BellRing /><div><strong>Sin dosis este día</strong><p>No hay tomas programadas para la fecha seleccionada.</p></div></div>}
      <div className="dose-timeline">
        {doses.map((dose) => <DoseCard key={dose.id} dose={dose} timeZone={timeZone} busy={busy} onTaken={onTaken} onSkipped={onSkipped} onPending={onPending} />)}
      </div>
    </section>
  )
}

function WeekStrip({ selectedDate, onDateChange }) {
  const selected = new Date(`${selectedDate}T12:00:00`)
  const monday = new Date(selected)
  const weekday = (selected.getDay() + 6) % 7
  monday.setDate(selected.getDate() - weekday)
  return <div className="week-strip">{Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday)
    date.setDate(monday.getDate() + index)
    const value = toLocalDate(date)
    return <button key={value} className={value === selectedDate ? 'week-day week-day-active' : 'week-day'} type="button" aria-label={formatLongDate(value)} aria-pressed={value === selectedDate} onClick={() => onDateChange(value)}><small>{new Intl.DateTimeFormat('es-ES', { weekday: 'short' }).format(date)}</small><strong>{date.getDate()}</strong></button>
  })}</div>
}
