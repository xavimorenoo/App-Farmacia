import { Minus, Plus, Trash2 } from 'lucide-react'

import { frequencyOptions } from '../model/treatmentForm'

export function TreatmentScheduleFields({ form, onFrequencyChange, onTimesPerDayChange, onFieldChange, onTimeChange, onAddTime, onRemoveTime }) {
  return (
    <fieldset className="schedule-builder">
      <legend>Pauta</legend>
      <div className="form-grid treatment-dates">
        <label>Fecha de inicio<input type="date" value={form.start_date} max={form.end_date} onChange={(event) => onFieldChange('start_date', event.target.value)} required /></label>
        <label>Fecha de fin<input type="date" value={form.end_date} min={form.start_date} onChange={(event) => onFieldChange('end_date', event.target.value)} required /></label>
        <label>Zona horaria de la pauta<select value={form.timezone} onChange={(event) => onFieldChange('timezone', event.target.value)}>{timezoneOptions(form.timezone).map((zone) => <option key={zone} value={zone}>{zone}</option>)}</select></label>
      </div>
      <div className="frequency-mode-control" role="group" aria-label="Tipo de frecuencia">
        {frequencyOptions.map((option) => (
          <button className={form.frequency_type === option.value ? 'frequency-mode frequency-mode-active' : 'frequency-mode'} key={option.value} type="button" aria-pressed={form.frequency_type === option.value} onClick={() => onFrequencyChange(option.value)}>
            <span>{option.label}</span>
          </button>
        ))}
      </div>

      {form.frequency_type === 'specific_times' && <TimeEditor times={form.specific_times} onChange={onTimeChange} onAdd={onAddTime} onRemove={onRemoveTime} allowAdd />}
      {form.frequency_type === 'times_per_day' && (
        <div className="schedule-fields">
          <div className="schedule-count-field">
            <span>Número de tomas al día</span>
            <div className="number-stepper">
              <button type="button" aria-label="Reducir tomas al día" onClick={() => onTimesPerDayChange(form.times_per_day - 1)} disabled={form.times_per_day <= 1}><Minus /></button>
              <output aria-live="polite">{form.times_per_day}</output>
              <button type="button" aria-label="Aumentar tomas al día" onClick={() => onTimesPerDayChange(form.times_per_day + 1)} disabled={form.times_per_day >= 12}><Plus /></button>
            </div>
          </div>
          <TimeEditor times={form.specific_times} onChange={onTimeChange} />
        </div>
      )}
      {form.frequency_type === 'every_hours' && (
        <div className="schedule-fields interval-fields">
          <label>Repetir cada<span className="input-with-suffix"><input type="number" min="1" max="168" value={form.frequency_value} onChange={(event) => onFieldChange('frequency_value', event.target.value)} required /><span>horas</span></span></label>
          <label>Hora de la primera toma<input type="time" value={form.specific_times[0] || '08:00'} onChange={(event) => onTimeChange(0, event.target.value)} required /></label>
        </div>
      )}
      <p className="muted">{form.frequency_type === 'every_hours' ? 'El intervalo cuenta horas transcurridas, incluso al cambiar la hora de verano.' : 'Las horas se mantienen en la zona de la pauta. Si una hora no existe o se repite, deberás revisar la pauta antes de guardarla.'}</p>
    </fieldset>
  )
}

function timezoneOptions(current) {
  const supported = typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : ['Europe/Madrid', 'Atlantic/Canary']
  return [...new Set([current, 'UTC', ...supported].filter(Boolean))].sort()
}

function TimeEditor({ times, onChange, onAdd, onRemove, allowAdd = false }) {
  return (
    <div className="time-editor">
      <div className="time-input-list">
        {times.map((time, index) => (
          <label key={`${index}-${times.length}`}><span>Toma {index + 1}</span><span className="time-input-row"><input type="time" value={time} onChange={(event) => onChange(index, event.target.value)} required />{allowAdd && times.length > 1 && <button className="icon-button" type="button" aria-label={`Eliminar hora ${index + 1}`} title={`Eliminar hora ${index + 1}`} onClick={() => onRemove(index)}><Trash2 /></button>}</span></label>
        ))}
      </div>
      {allowAdd && times.length < 12 && <button className="button button-outline add-time-button" type="button" onClick={onAdd}><Plus />Añadir hora</button>}
    </div>
  )
}
