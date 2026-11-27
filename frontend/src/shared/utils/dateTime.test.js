import { describe, expect, test } from 'vitest'

import { formatTime, relativeTime, shiftLocalDate, toLocalDate } from './dateTime'

describe('dateTime', () => {
  test('serializes and shifts local calendar dates without UTC drift', () => {
    expect(toLocalDate(new Date(2026, 4, 20, 23, 30))).toBe('2026-05-20')
    expect(shiftLocalDate('2026-05-20', 1)).toBe('2026-05-21')
  })

  test('describes the time remaining in minutes and hours', () => {
    const now = new Date('2026-05-20T10:00:00Z').getTime()
    expect(relativeTime('2026-05-20T10:45:00Z', now)).toBe('En 45 min')
    expect(relativeTime('2026-05-20T12:15:00Z', now)).toBe('En 2 h 15 min')
  })

  test('uses the account timezone around midnight instead of the device timezone', () => {
    const date = new Date('2026-10-15T22:30:00Z')
    expect(toLocalDate(date, 'Europe/Madrid')).toBe('2026-10-16')
    expect(toLocalDate(date, 'Atlantic/Canary')).toBe('2026-10-15')
    expect(formatTime(date, 'Europe/Madrid')).toBe('00:30')
    expect(formatTime(date, 'Atlantic/Canary')).toBe('23:30')
  })

  test('formats fixed instants across both DST transitions', () => {
    expect(formatTime('2026-03-29T00:30:00Z', 'Europe/Madrid')).toBe('01:30')
    expect(formatTime('2026-03-29T01:30:00Z', 'Europe/Madrid')).toBe('03:30')
    expect(formatTime('2026-10-25T00:30:00Z', 'Europe/Madrid')).toBe('02:30')
    expect(formatTime('2026-10-25T01:30:00Z', 'Europe/Madrid')).toBe('02:30')
  })
})
