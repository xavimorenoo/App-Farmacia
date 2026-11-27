import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, apiJson } from '../../../shared/api/client'
import { cacheOfflineUser, clearOfflineData, enqueueDoseMutation, pendingDoseMutations } from '../../../shared/offline/store'
import { flushDoseQueue, mutateDoseOfflineAware } from './doses'

vi.mock('../../../shared/api/client', async (original) => ({ ...await original(), apiJson: vi.fn() }))

beforeEach(async () => {
  vi.clearAllMocks()
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice', display_name: 'Alice' })
  apiJson.mockResolvedValue({ id: 'one', status: 'taken', version: 2 })
})

test('flushes once in capture order and sends stable timestamps and keys', async () => {
  await enqueueDoseMutation('alice', { doseId: 'first', action: 'taken', idempotencyKey: 'z-key', occurredAt: '2026-10-10T08:00:00Z' })
  await enqueueDoseMutation('alice', { doseId: 'second', action: 'skipped', idempotencyKey: 'a-key' })
  await Promise.all([flushDoseQueue('alice'), flushDoseQueue('alice')])
  expect(apiJson.mock.calls.map(([path]) => path)).toEqual(['/api/doses/first/taken', '/api/doses/second/skipped'])
  expect(JSON.parse(apiJson.mock.calls[0][1].body).occurred_at).toBe('2026-10-10T08:00:00Z')
  expect(await pendingDoseMutations('alice')).toEqual([])
})

test('retains an interrupted action and retries with identical request', async () => {
  await enqueueDoseMutation('alice', { doseId: 'one', action: 'taken', idempotencyKey: 'stable', expectedVersion: 1 })
  apiJson.mockRejectedValueOnce(new TypeError('network'))
  await expect(flushDoseQueue('alice')).rejects.toThrow('network')
  await expect(mutateDoseOfflineAware('alice', 'skipped', { id: 'one', version: 1 })).rejects.toThrow('pendiente')
  await flushDoseQueue('alice')
  expect(apiJson.mock.calls[0]).toEqual(apiJson.mock.calls[1])
})

test('retains conflicts without overwriting or automatically retrying them', async () => {
  await enqueueDoseMutation('alice', { doseId: 'one', action: 'taken', expectedVersion: 1 })
  apiJson.mockRejectedValueOnce(new ApiError('private server message', 409))
  const result = await flushDoseQueue('alice')
  expect(result.conflicts).toHaveLength(1)
  expect((await pendingDoseMutations('alice'))[0].conflictReason).not.toContain('private')
  await flushDoseQueue('alice')
  expect(apiJson).toHaveBeenCalledTimes(1)
})

test('compacts only unsent offline changes, including when connectivity returns', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const dose = { id: 'one', version: 1, scheduled_at: new Date().toISOString(), medicine_name: 'Prueba' }
  await mutateDoseOfflineAware('alice', 'taken', dose)
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  await mutateDoseOfflineAware('alice', 'pending', dose)
  expect(apiJson).not.toHaveBeenCalled()
  expect(await pendingDoseMutations('alice')).toEqual([expect.objectContaining({ action: 'pending', expectedVersion: 1 })])
})

test('freezes an online request with a lost response rather than replacing its key', async () => {
  apiJson.mockRejectedValueOnce(new TypeError('response lost'))
  const dose = { id: 'one', version: 1 }
  await mutateDoseOfflineAware('alice', 'taken', dose)
  const queued = (await pendingDoseMutations('alice'))[0]
  expect(queued.attempted).toBe(true)
  await expect(mutateDoseOfflineAware('alice', 'pending', dose)).rejects.toThrow('pendiente')
  await flushDoseQueue('alice')
  expect(apiJson.mock.calls[0]).toEqual(apiJson.mock.calls[1])
})
