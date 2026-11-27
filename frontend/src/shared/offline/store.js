import { openDB } from 'idb'

const DB_NAME = 'app-medica-offline'
const DB_VERSION = 2
export const LAST_USER_KEY = 'app-medica-last-user'
const encoder = new TextEncoder()
const decoder = new TextDecoder()
const DAY = 86_400_000
let connection
let lifecycle = 0

function database() {
  if (connection) return connection
  let blocked = false
  let rejectBlocked
  const blockedResult = new Promise((_resolve, reject) => { rejectBlocked = reject })
  const opening = openDB(DB_NAME, DB_VERSION, {
    upgrade(db, oldVersion) {
      if (oldVersion < 1) {
        db.createObjectStore('keys')
        db.createObjectStore('cache')
        db.createObjectStore('mutations', { keyPath: 'id' })
      }
      if (oldVersion < 2) db.createObjectStore('meta')
    },
    blocked() {
      blocked = true
      const error = new Error('Cierra las otras pestanas de App Medica y recarga para actualizar el almacenamiento offline.')
      error.name = 'OfflineStorageBlockedError'
      rejectBlocked(error)
    },
    blocking() { connection?.then((db) => db.close()); connection = null },
  })
  connection = Promise.race([opening, blockedResult]).catch((error) => { if (!blocked) connection = null; throw error })
  opening.then((db) => { if (blocked) { db.close(); connection = null } }, () => {})
  return connection
}

export async function captureOfflineSession(userId) {
  const session = await (await database()).get('meta', 'session')
  return session?.userId === userId ? session : null
}

function matches(current, session) {
  return Boolean(session && current?.userId === session.userId && current?.epoch === session.epoch)
}

export async function isOfflineSessionCurrent(session) {
  return matches(await (await database()).get('meta', 'session'), session)
}

async function encryptionKey(session) {
  const db = await database()
  const existing = await db.get('keys', session.userId)
  if (existing) return existing
  const candidate = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
  const tx = db.transaction(['keys', 'meta'], 'readwrite')
  if (!matches(await tx.objectStore('meta').get('session'), session)) { await tx.done; return null }
  const keys = tx.objectStore('keys')
  const key = await keys.get(session.userId) || candidate
  await keys.put(key, session.userId)
  await tx.done
  return key
}

async function encrypt(session, value) {
  const key = await encryptionKey(session)
  if (!key) return null
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const encrypted = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encoder.encode(JSON.stringify(value)))
  return { epoch: session.epoch, iv: Array.from(iv), data: Array.from(new Uint8Array(encrypted)) }
}

async function decrypt(userId, value) {
  const key = await (await database()).get('keys', userId)
  if (!key) throw new Error('La clave offline no esta disponible.')
  const data = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: new Uint8Array(value.iv) }, key, new Uint8Array(value.data))
  return JSON.parse(decoder.decode(data))
}

const treatmentFields = ['id', 'medicine_name', 'nregistro', 'dosage_text', 'instructions', 'start_date', 'end_date', 'frequency_type', 'frequency_value', 'times_per_day', 'specific_times', 'status', 'source', 'timezone', 'version', 'reminder_enabled', 'reminder_minutes_before']
const doseFields = ['id', 'treatment_id', 'medicine_name', 'dosage_text', 'instructions', 'scheduled_at', 'status', 'taken_at', 'notes', 'version', 'reminder_enabled', 'notification_scheduled', 'notification_sent', 'queued']
function pick(value, fields) { return Object.fromEntries(fields.filter((key) => value?.[key] !== undefined).map((key) => [key, value[key]])) }

function minimized(key, value) {
  if (key === 'profile') return pick(value, ['id', 'display_name', 'email', 'timezone', 'role'])
  if (key === 'treatments') return value.map((item) => pick(item, treatmentFields))
  if (key === 'upcoming' || key.startsWith('doses:')) return value.map((item) => pick(item, doseFields))
  if (key.startsWith('today:')) return {
    next_dose: value.next_dose ? pick(value.next_dose, doseFields) : null,
    doses: (value.doses || []).map((item) => pick(item, doseFields)),
    active_treatments: (value.active_treatments || []).map((item) => pick(item, treatmentFields)),
    treatment_summary: value.treatment_summary,
    synced_at: value.synced_at,
  }
  throw new Error('Este contenido no se puede guardar offline.')
}

export async function cacheForOffline(userId, key, value, session) {
  if (session === undefined) session = await captureOfflineSession(userId)
  if (!session) return false
  const datedKey = /^(?:today|doses):(.+)$/.exec(key)
  if (datedKey && Math.abs(new Date(datedKey[1]).getTime() - Date.now()) > 8 * DAY) return false
  const encrypted = await encrypt(session, minimized(key, value))
  if (!encrypted) return false
  const db = await database()
  const tx = db.transaction(['cache', 'meta'], 'readwrite')
  if (!matches(await tx.objectStore('meta').get('session'), session)) { await tx.done; return false }
  const cache = tx.objectStore('cache')
  for (const oldKey of await cache.getAllKeys()) {
    const old = await cache.get(oldKey)
    if (old.expiresAt && old.expiresAt < Date.now()) await cache.delete(oldKey)
  }
  await cache.put({ ...encrypted, expiresAt: Date.now() + (key === 'profile' ? 7 * DAY : DAY) }, `${userId}:${key}`)
  await tx.done
  return true
}

export async function readOfflineCache(userId, key) {
  const session = await captureOfflineSession(userId)
  if (!session) return null
  const db = await database()
  const value = await db.get('cache', `${userId}:${key}`)
  if (!value || value.epoch !== session.epoch || !value.expiresAt || value.expiresAt < Date.now()) return null
  try {
    const data = await decrypt(userId, value)
    return await isOfflineSessionCurrent(session) ? data : null
  } catch { return null }
}

export async function cacheOfflineUser(user) {
  let generation = lifecycle
  const previous = await (await database()).get('meta', 'session')
  if (generation !== lifecycle) return
  if (previous && previous.userId !== user.id) { await clearOfflineData(); generation = lifecycle }
  const db = await database()
  if (generation !== lifecycle) return
  const tx = db.transaction('meta', 'readwrite')
  const current = await tx.store.get('session')
  const session = current?.userId === user.id ? current : { userId: user.id, epoch: crypto.randomUUID() }
  await tx.store.put(session, 'session')
  await tx.done
  await cacheForOffline(user.id, 'profile', user, session)
  if (await isOfflineSessionCurrent(session) && generation === lifecycle) window.localStorage.setItem(LAST_USER_KEY, user.id)
}

export async function readOfflineUser() {
  const userId = window.localStorage.getItem(LAST_USER_KEY)
  if (!userId) return null
  const session = await captureOfflineSession(userId)
  if (session) return readOfflineCache(userId, 'profile')
  // Migrate only the v1 profile. Old queued actions require explicit review, not replay.
  const legacy = await (await database()).get('cache', `${userId}:profile`)
  if (!legacy || legacy.epoch) return null
  try {
    const user = await decrypt(userId, legacy)
    if (window.localStorage.getItem(LAST_USER_KEY) !== userId || user.id !== userId) return null
    await cacheOfflineUser(user)
    return readOfflineCache(userId, 'profile')
  } catch { return null }
}

export async function enqueueDoseMutation(userId, mutation, session) {
  if (session === undefined) session = await captureOfflineSession(userId)
  if (!session) throw new Error('La sesion offline ha terminado. Inicia sesion de nuevo.')
  const id = mutation.idempotencyKey || crypto.randomUUID()
  const payload = { ...mutation, idempotencyKey: id, occurredAt: mutation.occurredAt || new Date().toISOString(), state: 'pending' }
  const doseKey = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(`${userId}:${mutation.doseId}`)))).map((byte) => byte.toString(16).padStart(2, '0')).join('')
  const db = await database()
  const reservation = db.transaction('meta', 'readwrite')
  if (!matches(await reservation.store.get('session'), session)) { await reservation.done; throw new Error('La sesion offline ha terminado.') }
  const sequence = (await reservation.store.get('sequence') || 0) + 1
  await reservation.store.put(sequence, 'sequence')
  await reservation.done
  const encrypted = await encrypt(session, payload)
  const tx = db.transaction(['meta', 'mutations'], 'readwrite')
  if (!encrypted || !matches(await tx.objectStore('meta').get('session'), session)) { await tx.done; throw new Error('La sesion offline ha terminado.') }
  const queue = tx.objectStore('mutations')
  const entries = (await queue.getAll()).filter((item) => item.userId === userId)
  const sameDose = entries.filter((item) => item.doseKey === doseKey)
  if (entries.some((item) => !item.sequence) || sameDose.some((item) => item.sequence > sequence)) { await tx.done; throw new Error('Hay cambios locales que requieren revision antes de registrar esta toma.') }
  if (sameDose.some((item) => item.attempted || item.conflict)) { await tx.done; throw new Error('Esta toma tiene un cambio pendiente de revision o envio. Sincroniza o revisalo antes de cambiarla.') }
  if (entries.length >= 200 && !sameDose.length) { await tx.done; throw new Error('Sincroniza los cambios pendientes antes de registrar mas tomas offline.') }
  for (const item of sameDose) await queue.delete(item.id)
  await queue.put({ id, userId, doseKey, sequence, epoch: session.epoch, attempted: Boolean(mutation.attempted), payload: encrypted })
  await tx.done
  window.dispatchEvent(new Event('app-medica-queue-changed'))
  return id
}

export async function pendingDoseMutations(userId) {
  const session = await captureOfflineSession(userId)
  if (!session) return []
  const values = await (await database()).getAll('mutations')
  const result = []
  for (const item of values.filter((item) => item.userId === userId).sort((a, b) => (a.sequence || 0) - (b.sequence || 0))) {
    try {
      const payload = await decrypt(userId, item.payload)
      const legacy = !item.sequence || item.epoch !== session.epoch
      result.push({ ...payload, state: legacy || item.conflict ? 'conflict' : 'pending', attempted: Boolean(item.attempted), conflictReason: legacy ? 'Cambio anterior a esta version: revisa la agenda antes de registrarlo.' : item.conflict, session })
    } catch { result.push({ idempotencyKey: item.id, state: 'conflict', conflictReason: 'No se puede leer este cambio local.', session }) }
  }
  return await isOfflineSessionCurrent(session) ? result : []
}

export async function setDoseMutationState(userId, id, changes, session) {
  const db = await database()
  const tx = db.transaction(['meta', 'mutations'], 'readwrite')
  const row = await tx.objectStore('mutations').get(id)
  const valid = row?.userId === userId && row.epoch === session?.epoch && matches(await tx.objectStore('meta').get('session'), session)
  if (valid) await tx.objectStore('mutations').put({ ...row, ...changes })
  await tx.done
  return Boolean(valid)
}

export async function removeDoseMutation(id, userId, session) {
  if (session === undefined) session = await captureOfflineSession(userId)
  const db = await database()
  const tx = db.transaction(['meta', 'mutations'], 'readwrite')
  const row = await tx.objectStore('mutations').get(id)
  if (row?.userId === userId && matches(await tx.objectStore('meta').get('session'), session)) await tx.objectStore('mutations').delete(id)
  await tx.done
}

export async function clearOfflineData() {
  lifecycle += 1
  for (const key of Object.keys(window.localStorage)) {
    if (key.startsWith('app-medica-notification-device:')) window.localStorage.removeItem(key)
  }
  window.localStorage.removeItem(LAST_USER_KEY)
  window.localStorage.removeItem('app-medica-last-sync')
  const db = await database()
  const tx = db.transaction(['keys', 'cache', 'mutations', 'meta'], 'readwrite')
  for (const name of ['keys', 'cache', 'mutations', 'meta']) await tx.objectStore(name).clear()
  await tx.done
}
