import { act, renderHook } from '@testing-library/react'
import { vi } from 'vitest'

import { useClock } from './useClock'
import { toLocalDate } from '../utils/dateTime'

test('rolls the account day over at midnight and clears the timer on unmount', () => {
  vi.useFakeTimers()
  try {
    vi.setSystemTime(new Date('2026-10-15T21:59:45Z'))
    const { result, unmount } = renderHook(useClock)
    expect(toLocalDate(new Date(result.current), 'Europe/Madrid')).toBe('2026-10-15')
    act(() => vi.advanceTimersByTime(30000))
    expect(toLocalDate(new Date(result.current), 'Europe/Madrid')).toBe('2026-10-16')
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  } finally { vi.useRealTimers() }
})
