import { DoseCard } from './DailyDoseCalendar'

export function UpcomingDoses({ doses, onTaken, onSkipped, onPending, onTestNotification }) {
  return (
    <section className="calendar-panel">
      <div className="results-header">
        <h2>Próximas tomas</h2>
        <button type="button" className="secondary-action" onClick={onTestNotification}>
          Probar notificación
        </button>
      </div>
      {!doses.length && (
        <div className="state-panel">
          <h3>Sin próximas dosis</h3>
          <p>No hay tomas pendientes en la lista de próximas dosis.</p>
        </div>
      )}
      <div className="dose-list">
        {doses.map((dose) => (
          <DoseCard
            key={dose.id}
            dose={dose}
            onTaken={onTaken}
            onSkipped={onSkipped}
            onPending={onPending}
          />
        ))}
      </div>
    </section>
  )
}
