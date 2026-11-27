import { toLocalDate } from '../../../shared/utils/dateTime'

export const frequencyOptions = [
  {
    value: 'specific_times',
    label: 'Horas concretas',
    help: 'Elige cada hora exacta indicada en la pauta.',
  },
  {
    value: 'times_per_day',
    label: 'Veces al día',
    help: 'Indica cuántas tomas hay y la hora de cada una.',
  },
  {
    value: 'every_hours',
    label: 'Cada X horas',
    help: 'Parte de una primera hora y repite el intervalo.',
  },
]

export function hydrateTreatmentForm(values = {}, defaultTimezone) {
  values = values ?? {}
  const emptyForm = createEmptyTreatmentForm(defaultTimezone)
  const merged = { ...emptyForm, ...values }
  const parsedTimes = Array.isArray(values.specific_times)
    ? values.specific_times
    : typeof values.specific_times === 'string'
      ? values.specific_times.split(',').map((item) => item.trim()).filter(Boolean)
      : []

  if (merged.frequency_type === 'times_per_day') {
    const count = clamp(Number(merged.times_per_day) || 3, 1, 12)
    return { ...merged, times_per_day: count, specific_times: resizeTimes(parsedTimes, count) }
  }
  if (merged.frequency_type === 'every_hours') {
    return { ...merged, specific_times: [parsedTimes[0] || '00:00'] }
  }
  return { ...merged, specific_times: parsedTimes.length ? parsedTimes : emptyForm.specific_times }
}

export function buildTreatmentPayload(form) {
  const times = form.specific_times.filter(Boolean).sort()
  return {
    medicine_name: form.medicine_name.trim(),
    nregistro: form.nregistro?.trim() || null,
    dosage_text: form.dosage_text.trim(),
    instructions: form.instructions?.trim() || null,
    start_date: form.start_date,
    end_date: form.end_date,
    frequency_type: form.frequency_type,
    frequency_value: form.frequency_type === 'every_hours' ? Number(form.frequency_value) : null,
    times_per_day: form.frequency_type === 'times_per_day' ? Number(form.times_per_day) : null,
    specific_times: form.frequency_type === 'every_hours' ? times.slice(0, 1) : times,
    status: form.status,
    source: form.source || 'manual',
    reminder_enabled: Boolean(form.reminder_enabled),
    reminder_minutes_before: Number(form.reminder_minutes_before ?? 10),
    timezone: form.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Madrid',
    ...(form.prescription_draft_id ? { prescription_draft_id: form.prescription_draft_id } : {}),
    ...(form.version ? { expected_version: form.version } : {}),
  }
}

export function formForFrequency(form, frequencyType) {
  if (frequencyType === 'times_per_day') {
    const count = clamp(Number(form.times_per_day) || 3, 1, 12)
    return { ...form, frequency_type: frequencyType, times_per_day: count, specific_times: resizeTimes(form.specific_times, count) }
  }
  if (frequencyType === 'every_hours') {
    return { ...form, frequency_type: frequencyType, frequency_value: Number(form.frequency_value) || 8, specific_times: [form.specific_times[0] || '08:00'] }
  }
  return { ...form, frequency_type: frequencyType, specific_times: form.specific_times.length ? form.specific_times : defaultTimes(3) }
}

export function resizeTimes(currentTimes = [], count) {
  const defaults = defaultTimes(count)
  const used = new Set(currentTimes.slice(0, count).filter(Boolean))
  return Array.from({ length: count }, (_, index) => {
    if (currentTimes[index]) return currentTimes[index]
    const next = [defaults[index], ...defaults].find((time) => !used.has(time)) || ''
    used.add(next)
    return next
  })
}

export function nextAvailableTime(times) {
  const last = times.at(-1) || '08:00'
  const [hour, minute] = last.split(':').map(Number)
  for (let offset = 6; offset < 30; offset += 1) {
    const nextMinutes = (hour * 60 + minute + offset * 60) % (24 * 60)
    const next = `${String(Math.floor(nextMinutes / 60)).padStart(2, '0')}:${String(nextMinutes % 60).padStart(2, '0')}`
    if (!times.includes(next)) return next
  }
  return ''
}

export function normalizeTimesPerDay(value) {
  return clamp(Number(value) || 1, 1, 12)
}

function createEmptyTreatmentForm(defaultTimezone) {
  const timezone = defaultTimezone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Madrid'
  const today = toLocalDate(new Date(), timezone)
  return {
    medicine_name: '',
    nregistro: '',
    dosage_text: '',
    instructions: '',
    start_date: today,
    end_date: today,
    frequency_type: 'specific_times',
    frequency_value: 8,
    times_per_day: 3,
    specific_times: ['08:00', '14:00', '22:00'],
    status: 'active',
    source: 'manual',
    reminder_enabled: true,
    reminder_minutes_before: 10,
    timezone,
  }
}

function defaultTimes(count) {
  const defaults = {
    1: ['09:00'],
    2: ['09:00', '21:00'],
    3: ['08:00', '14:00', '22:00'],
    4: ['08:00', '12:00', '16:00', '22:00'],
  }
  if (defaults[count]) return defaults[count]
  const step = (22 - 8) / (count - 1)
  return Array.from({ length: count }, (_, index) => `${String(Math.round(8 + step * index)).padStart(2, '0')}:00`)
}

function clamp(value, minimum, maximum) {
  return Math.min(maximum, Math.max(minimum, value))
}
