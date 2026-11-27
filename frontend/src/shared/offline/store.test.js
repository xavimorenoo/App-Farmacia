import { openDB } from 'idb'
import { vi } from 'vitest'

import {
  cacheForOffline,
  cacheOfflineUser,
  clearOfflineData,
  enqueueDoseMutation,
  pendingDoseMutations,
  readOfflineCache,
  readOfflineUser,
  captureOfflineSession,
  removeDoseMutation,
  setDoseMutationState,
} from './store'

beforeEach(async () => {
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice', email: 'alice@example.com', display_name: 'Alice' })
})

test('encrypts cached medical summaries and separates offline queues by user', async () => {
  const summary = { next_dose: { medicine_name: 'Dato sensible', dosage_text: '1 comprimido' } }
  const key = `today:${new Date().toISOString().slice(0, 10)}`
  await cacheForOffline('alice', key, summary)

  const db = await openDB('app-medica-offline', 2)
  const stored = await db.get('cache', `alice:${key}`)
  expect(JSON.stringify(stored)).not.toContain('Dato sensible')
  await expect(readOfflineCache('alice', key)).resolves.toEqual(expect.objectContaining(summary))

  await enqueueDoseMutation('alice', { action: 'taken', doseId: 'dose-a', idempotencyKey: 'key-a' })
  await expect(pendingDoseMutations('alice')).resolves.toEqual([
    expect.objectContaining({ action: 'taken', doseId: 'dose-a', idempotencyKey: 'key-a' }),
  ])
  await cacheOfflineUser({ id: 'bob', display_name: 'Bob' })
  await enqueueDoseMutation('bob', { action: 'skipped', doseId: 'dose-b', idempotencyKey: 'key-b' })
  await expect(pendingDoseMutations('alice')).resolves.toEqual([])
  await expect(pendingDoseMutations('bob')).resolves.toEqual([
    expect.objectContaining({ action: 'skipped', doseId: 'dose-b', idempotencyKey: 'key-b' }),
  ])
  db.close()
})

test('clears encrypted data and keys on logout', async () => {
  await cacheOfflineUser({ id: 'alice', email: 'alice@example.com', display_name: 'Alice' })
  await cacheForOffline('alice', 'upcoming', [{ id: 'one' }])
  await enqueueDoseMutation('alice', { action: 'taken', doseId: 'dose-a' })
  await clearOfflineData()

  await expect(readOfflineCache('alice', 'upcoming')).resolves.toBeNull()
  await expect(readOfflineUser()).resolves.toBeNull()
  await expect(pendingDoseMutations('alice')).resolves.toEqual([])
})

test('reads offline actions in capture order rather than UUID order', async () => {
  await cacheOfflineUser({ id: 'alice', display_name: 'Alice' })
  await enqueueDoseMutation('alice', { action: 'taken', doseId: 'first', idempotencyKey: 'z-first' })
  await enqueueDoseMutation('alice', { action: 'skipped', doseId: 'second', idempotencyKey: 'a-second' })
  expect((await pendingDoseMutations('alice')).map((item) => item.doseId)).toEqual(['first', 'second'])
})

test('uses one encryption key for simultaneous first writes', async () => {
  const db = await openDB('app-medica-offline', 2)
  await db.delete('keys', 'alice')
  db.close()
  await Promise.all([
    cacheForOffline('alice', 'upcoming', [{ id: 'one' }]),
    cacheForOffline('alice', `doses:${new Date().toISOString().slice(0, 10)}`, [{ id: 'two' }]),
  ])
  expect(await readOfflineCache('alice', 'upcoming')).toEqual([{ id: 'one' }])
  expect(await readOfflineCache('alice', `doses:${new Date().toISOString().slice(0, 10)}`)).toEqual([{ id: 'two' }])
})

test('minimizes cached fields, refuses raw content and expires medical snapshots', async () => {
  await cacheForOffline('alice', 'upcoming', [{ id: 'one', medicine_name: 'Oficial', pdf: 'original', ocr_text: 'sensible', user_id: 'alice' }])
  expect(await readOfflineCache('alice', 'upcoming')).toEqual([{ id: 'one', medicine_name: 'Oficial' }])
  await expect(cacheForOffline('alice', 'chat', { text: 'privado' })).rejects.toThrow('no se puede guardar')
  const db = await openDB('app-medica-offline', 2)
  const value = await db.get('cache', 'alice:upcoming')
  await db.put('cache', { ...value, expiresAt: Date.now() - 1 }, 'alice:upcoming')
  expect(await readOfflineCache('alice', 'upcoming')).toBeNull()
  db.close()
})

test('keeps the latest unsent intent, but freezes attempted actions until reviewed', async () => {
  await enqueueDoseMutation('alice', { action: 'taken', doseId: 'one', idempotencyKey: 'first' })
  await enqueueDoseMutation('alice', { action: 'pending', doseId: 'one', idempotencyKey: 'second' })
  const queue = await pendingDoseMutations('alice')
  expect(queue).toEqual([expect.objectContaining({ action: 'pending', idempotencyKey: 'second' })])
  await setDoseMutationState('alice', 'second', { attempted: true }, queue[0].session)
  await expect(enqueueDoseMutation('alice', { action: 'skipped', doseId: 'one' })).rejects.toThrow('pendiente de revision')
  const db = await openDB('app-medica-offline', 2)
  expect(JSON.stringify(await db.getAll('mutations'))).not.toContain('"doseId"')
  db.close()
})

test('rejects a captured session after logout and same-user login, including null sessions', async () => {
  const previous = await captureOfflineSession('alice')
  await clearOfflineData()
  await cacheOfflineUser({ id: 'alice', display_name: 'Alice' })
  expect(await cacheForOffline('alice', 'upcoming', [{ id: 'late' }], previous)).toBe(false)
  expect(await cacheForOffline('alice', 'upcoming', [{ id: 'late' }], null)).toBe(false)
  await expect(enqueueDoseMutation('alice', { doseId: 'one', action: 'taken' }, previous)).rejects.toThrow('terminado')
})

test('cannot remove another user queue record', async () => {
  await enqueueDoseMutation('alice', { action: 'taken', doseId: 'one', idempotencyKey: 'first' })
  await removeDoseMutation('first', 'bob')
  expect(await pendingDoseMutations('alice')).toHaveLength(1)
})

test('does not recreate encrypted data after logout while encryption is in flight', async () => {
  await cacheOfflineUser({ id: 'alice', display_name: 'Alice' })
  const original = crypto.subtle.encrypt.bind(crypto.subtle)
  let release
  let started
  const encryptionStarted = new Promise((resolve) => { started = resolve })
  const spy = vi.spyOn(crypto.subtle, 'encrypt').mockImplementationOnce(async (...args) => {
    started()
    await new Promise((resolve) => { release = resolve })
    return original(...args)
  })
  try {
    const writing = cacheForOffline('alice', 'upcoming', [{ id: 'late' }])
    await encryptionStarted
    await clearOfflineData()
    release()
    await writing
    expect(await readOfflineCache('alice', 'upcoming')).toBeNull()
    const db = await openDB('app-medica-offline')
    expect(await db.count('cache')).toBe(0)
    db.close()
  } finally {
    spy.mockRestore()
  }
})
