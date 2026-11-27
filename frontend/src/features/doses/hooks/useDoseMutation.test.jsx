import { QueryClient, QueryClientProvider, onlineManager } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { mutateDoseOfflineAware } from '../api/doses'
import { useDoseMutation } from './useDoseMutation'

vi.mock('../api/doses', () => ({ mutateDoseOfflineAware: vi.fn() }))
vi.mock('../../../shared/offline/store', () => ({ captureOfflineSession: vi.fn().mockResolvedValue(null), isOfflineSessionCurrent: vi.fn().mockResolvedValue(true) }))

test('runs the offline handler immediately instead of pausing it in memory', async () => {
  const client = new QueryClient()
  const wrapper = ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
  const dose = { id: 'one', version: 1 }
  mutateDoseOfflineAware.mockResolvedValue({ ...dose, status: 'taken', queued: true })
  const onUpdated = vi.fn()
  onlineManager.setOnline(false)
  try {
    const { result } = renderHook(() => useDoseMutation({ userId: 'alice', onUpdated }), { wrapper })
    act(() => result.current.mutate({ action: 'taken', dose }))
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(expect.objectContaining({ queued: true }), expect.anything()))
    expect(result.current.isPaused).toBe(false)
  } finally { onlineManager.setOnline(true); client.clear() }
})
