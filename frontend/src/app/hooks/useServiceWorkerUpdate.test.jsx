import { renderHook, act } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { announceUpdate } from '../../shared/pwa/update'
import { useServiceWorkerUpdate } from './useServiceWorkerUpdate'

test('keeps updates announced before the authenticated shell mounts', () => {
  const install = vi.fn()
  announceUpdate(install)
  const { result } = renderHook(() => useServiceWorkerUpdate())
  expect(result.current).toBe(install)
  const next = vi.fn()
  act(() => announceUpdate(next))
  expect(result.current).toBe(next)
  expect(install).not.toHaveBeenCalled()
})
