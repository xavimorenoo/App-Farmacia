import { cacheForOffline, captureOfflineSession, readOfflineCache } from './store'

// Storage is optional online; an unavailable browser database must not hide fresh API data.
export async function offlineQuery(userId, key, load, project = async (value) => value) {
  const session = await captureOfflineSession(userId).catch(() => null)
  try {
    const data = await load()
    await cacheForOffline(userId, key, data, session).catch(() => false)
    return { data: await project(data), offline: false }
  } catch (error) {
    if ([401, 403].includes(error.status)) throw error
    const cached = await readOfflineCache(userId, key).catch(() => null)
    if (cached) return { data: await project(cached), offline: true }
    throw error
  }
}
