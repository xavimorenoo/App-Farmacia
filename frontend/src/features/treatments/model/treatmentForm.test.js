import { describe, expect, test } from 'vitest'

import { buildTreatmentPayload, hydrateTreatmentForm, nextAvailableTime, resizeTimes } from './treatmentForm'

describe('treatment form model', () => {
  test('extending a schedule preserves entered times without duplicating a new hour', () => {
    const times = resizeTimes(['08:00', '14:00', '22:00'], 4)
    expect(times.slice(0, 3)).toEqual(['08:00', '14:00', '22:00'])
    expect(new Set(times).size).toBe(4)
  })

  test('adding an hour avoids a time already present after wrapping midnight', () => {
    const times = ['08:00', '14:00', '20:00', '02:00']
    expect(times).not.toContain(nextAvailableTime(times))
  })

  test.each([null, undefined])('accepts empty initial values: %s', (values) => {
    expect(hydrateTreatmentForm(values)).toMatchObject({ medicine_name: '', specific_times: ['08:00', '14:00', '22:00'] })
  })

  test('hydrates times per day and supplies missing hours', () => {
    const form = hydrateTreatmentForm({ frequency_type: 'times_per_day', times_per_day: 3, specific_times: ['07:30'] })
    expect(form.specific_times).toEqual(['07:30', '14:00', '22:00'])
    expect(resizeTimes([], 2)).toEqual(['09:00', '21:00'])
  })

  test('only submits fields used by the selected frequency', () => {
    const payload = buildTreatmentPayload(hydrateTreatmentForm({
      medicine_name: ' Ibuprofeno ',
      dosage_text: ' 1 comprimido ',
      frequency_type: 'every_hours',
      frequency_value: '8',
      specific_times: ['09:00', '17:00'],
    }))
    expect(payload).toMatchObject({ medicine_name: 'Ibuprofeno', dosage_text: '1 comprimido', frequency_value: 8, times_per_day: null, specific_times: ['09:00'] })
  })
})
