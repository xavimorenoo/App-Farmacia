import { useState } from 'react'
import { Check, X } from 'lucide-react'

import {
  buildTreatmentPayload,
  formForFrequency,
  hydrateTreatmentForm,
  nextAvailableTime,
  normalizeTimesPerDay,
  resizeTimes,
} from '../model/treatmentForm'
import { CimaMedicineConfirmation } from './CimaMedicineConfirmation'
import { TreatmentScheduleFields } from './TreatmentScheduleFields'

export function TreatmentForm({ initialValues, editingTreatment, defaultTimezone, onSubmit, onCancel, isSubmitting = false }) {
  const [form, setForm] = useState(() => hydrateTreatmentForm(editingTreatment || initialValues, defaultTimezone))
  const [reviewed, setReviewed] = useState(false)
  const [cimaAttempted, setCimaAttempted] = useState(false)
  const [unlinkedAccepted, setUnlinkedAccepted] = useState(false)
  const fromPrescription = Boolean(initialValues?.prescription_draft_id && !editingTreatment)

  function loadCurrentVersion() {
    if (!window.confirm('Se descartarán los cambios de este formulario. ¿Cargar la versión actual?')) return
    setForm(hydrateTreatmentForm(editingTreatment, defaultTimezone))
    setReviewed(false)
    setCimaAttempted(false)
    setUnlinkedAccepted(false)
  }

  function updateField(field, value) {
    setReviewed(false)
    if (field === 'medicine_name') { setCimaAttempted(false); setUnlinkedAccepted(false) }
    setForm((current) => {
      if (field === 'medicine_name' && value !== current.medicine_name) {
        return { ...current, medicine_name: value, nregistro: '', source: current.source === 'cima' ? 'manual' : current.source }
      }
      return { ...current, [field]: value }
    })
  }

  function updateTimesPerDay(value) {
    setReviewed(false)
    const count = normalizeTimesPerDay(value)
    setForm((current) => ({ ...current, times_per_day: count, specific_times: resizeTimes(current.specific_times, count) }))
  }

  function updateTime(index, value) {
    setReviewed(false)
    setForm((current) => ({ ...current, specific_times: current.specific_times.map((time, position) => position === index ? value : time) }))
  }

  function confirmCimaMedicine(medicine) {
    setReviewed(false)
    setForm((current) => ({
      ...current,
      medicine_name: medicine.nombre || current.medicine_name,
      nregistro: medicine.nregistro,
      source: current.source === 'ocr' ? 'ocr' : 'cima',
    }))
  }

  return (
    <form className="treatment-form" onSubmit={(event) => { event.preventDefault(); if (fromPrescription && (!reviewed || (!form.nregistro && !unlinkedAccepted))) return; onSubmit(buildTreatmentPayload(form)) }}>
      {editingTreatment?.version !== undefined && form.version !== editingTreatment.version && <div className="inline-alert" role="alert"><p>Este tratamiento cambió en otro dispositivo. Tus cambios no se han descartado ni guardado.</p><button className="button button-outline" type="button" onClick={loadCurrentVersion}>Cargar versión actual</button></div>}
      <fieldset className="form-section"><legend>Datos introducidos para tu pauta</legend><div className="form-grid treatment-basics">
        <label>Nombre del medicamento<input value={form.medicine_name} onChange={(event) => updateField('medicine_name', event.target.value)} required /></label>
        <label>Número de registro CIMA<input value={form.nregistro || ''} placeholder="Se completa al elegir en CIMA" readOnly /></label>
        <label>Dosis indicada<input value={form.dosage_text} placeholder="Ej. 1 comprimido" onChange={(event) => updateField('dosage_text', event.target.value)} required /><small>Escribe la dosis de tu receta o la indicada por el profesional.</small></label>
        <label>Instrucciones<input value={form.instructions || ''} placeholder="Ej. después de comer" onChange={(event) => updateField('instructions', event.target.value)} /></label>
      </div>
      <CimaMedicineConfirmation medicineName={form.medicine_name} registrationNumber={form.nregistro} onConfirm={confirmCimaMedicine} onSearchCompleted={() => setCimaAttempted(true)} />
      {fromPrescription && !form.nregistro && <label className="checkbox-row review-consent"><input type="checkbox" checked={unlinkedAccepted} disabled={!cimaAttempted} onChange={(event) => { setUnlinkedAccepted(event.target.checked); setReviewed(false) }} />He revisado las coincidencias y continuaré sin vincular el medicamento a CIMA. La pauta sigue siendo la de mi receta.</label>}
      </fieldset>

      <TreatmentScheduleFields
        form={form}
        onFrequencyChange={(frequencyType) => { setReviewed(false); setForm((current) => formForFrequency(current, frequencyType)) }}
        onTimesPerDayChange={updateTimesPerDay}
        onFieldChange={updateField}
        onTimeChange={updateTime}
        onAddTime={() => { setReviewed(false); setForm((current) => current.specific_times.length >= 12 ? current : { ...current, specific_times: [...current.specific_times, nextAvailableTime(current.specific_times)] }) }}
        onRemoveTime={(index) => { setReviewed(false); setForm((current) => ({ ...current, specific_times: current.specific_times.filter((_, position) => position !== index) })) }}
      />

      <fieldset className="form-section"><legend>Recordatorios</legend><div className="form-grid treatment-settings">
        <label className="checkbox-row reminder-toggle"><input type="checkbox" checked={Boolean(form.reminder_enabled)} onChange={(event) => updateField('reminder_enabled', event.target.checked)} />Activar recordatorios</label>
        {form.reminder_enabled && <label>Avisar con antelación<select value={form.reminder_minutes_before} onChange={(event) => updateField('reminder_minutes_before', event.target.value)}><option value="0">Al momento</option><option value="5">5 minutos antes</option><option value="10">10 minutos antes</option><option value="15">15 minutos antes</option><option value="30">30 minutos antes</option></select></label>}
        <label>Estado<select value={form.status} onChange={(event) => updateField('status', event.target.value)}><option value="active">Activo</option><option value="paused">Pausado</option><option value="completed">Completado</option><option value="cancelled">Cancelado</option></select></label>
      </div>
      </fieldset>

      {fromPrescription && <label className="checkbox-row review-consent"><input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />Confirmo el medicamento, la dosis, las instrucciones, las fechas y las horas de esta pauta revisada.</label>}
      <div className="form-footer">
        {onCancel && <button type="button" className="secondary-action" onClick={onCancel} disabled={isSubmitting}><X aria-hidden="true" />Cancelar</button>}
        <button type="submit" className="primary-action" disabled={isSubmitting || (fromPrescription && (!reviewed || (!form.nregistro && !unlinkedAccepted)))} aria-busy={isSubmitting}><Check aria-hidden="true" />{editingTreatment ? 'Guardar cambios' : 'Crear tratamiento'}</button>
      </div>
    </form>
  )
}
