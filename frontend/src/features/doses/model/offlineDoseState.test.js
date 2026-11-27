import { expect, test } from 'vitest'
import { ApiError } from '../../../shared/api/client'
import { cacheOfflineUser, clearOfflineData, cacheForOffline, enqueueDoseMutation } from '../../../shared/offline/store'
import { offlineQuery } from '../../../shared/offline/query'
import { withOfflineDoseChanges } from './offlineDoseState'

test('projects queued actions over server snapshots across pages and reloads', async () => {
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice' })
  const doses = [{ id: 'one', medicine_name: 'Prueba', scheduled_at: new Date().toISOString(), status: 'pending', version: 1 }]
  await cacheForOffline('alice', 'upcoming', doses)
  await enqueueDoseMutation('alice', { doseId: 'one', action: 'skipped', expectedVersion: 1 })
  const project = (data) => withOfflineDoseChanges('alice', data, 'upcoming')
  expect((await offlineQuery('alice', 'upcoming', async () => { throw new TypeError('offline') }, project)).data).toEqual([])
  expect((await offlineQuery('alice', 'upcoming', async () => doses, project)).data).toEqual([])
  expect(await withOfflineDoseChanges('alice', doses)).toEqual([expect.objectContaining({ status: 'skipped', queued: true })])
  await expect(offlineQuery('alice', 'upcoming', async () => { throw new ApiError('denied', 401) })).rejects.toThrow('denied')
})

test('does not replace a fresh server next dose with an older cached upcoming dose', async () => {
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice' })
  const first = { id: 'first', scheduled_at: '2099-01-01T08:00:00Z', status: 'pending' }
  const second = { id: 'second', scheduled_at: '2099-01-01T20:00:00Z', status: 'pending' }
  await cacheForOffline('alice', 'upcoming', [first, second])
  expect((await withOfflineDoseChanges('alice', { next_dose: second, doses: [] }, 'today')).next_dose.id).toBe('second')
  expect((await withOfflineDoseChanges('alice', { next_dose: null, doses: [] }, 'today')).next_dose).toBeNull()
})

test('projects overdue snapshots without mutating them or selecting an overdue next dose', async () => {
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice' })
  const old = { id: 'past', scheduled_at: '2000-01-01T23:59:00Z', status: 'pending' }
  const future = { id: 'future', scheduled_at: '2099-01-02T00:00:00Z', status: 'pending' }
  const value = { next_dose: old, doses: [old, future] }
  const result = await withOfflineDoseChanges('alice', value, 'today')
  expect(result.doses[0].status).toBe('missed')
  expect(result.next_dose.id).toBe('future')
  expect(old.status).toBe('pending')
  expect(await withOfflineDoseChanges('alice', [old, future], 'upcoming')).toEqual([future])
})
