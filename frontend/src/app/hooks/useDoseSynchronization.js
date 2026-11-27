import { useCallback, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { flushDoseQueue } from '../../features/doses/api/doses'
import { invalidateDoseData } from '../../features/doses/model/queryInvalidation'
import { captureOfflineSession, isOfflineSessionCurrent, pendingDoseMutations, removeDoseMutation } from '../../shared/offline/store'

export function useDoseSynchronization({ online, userId }) {
  const queryClient = useQueryClient()
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState({ userId: null, message: '', conflicts: [], pendingCount: 0 })
  const retry = useCallback(() => setRevision((value) => value + 1), [])

  useEffect(() => {
    if (!userId) return
    let active = true
    let busy = false
    async function synchronize() {
      if (busy) return
      busy = true
      try {
        const session = await captureOfflineSession(userId)
        const before = await pendingDoseMutations(userId)
        const result = online && before.some((item) => item.state !== 'conflict')
          ? await flushDoseQueue(userId) : { sent: 0 }
        if (!active || !await isOfflineSessionCurrent(session)) return
        const remaining = await pendingDoseMutations(userId)
        setState({ userId, message: '', conflicts: remaining.filter((item) => item.state === 'conflict'), pendingCount: remaining.length })
        if (online && (result.sent || before.some((item) => item.state !== 'conflict'))) invalidateDoseData(queryClient, userId)
        if (result.sent) {
          const syncedAt = new Date().toISOString()
          window.localStorage.setItem('app-medica-last-sync', syncedAt)
          window.dispatchEvent(new CustomEvent('app-medica-sync', { detail: syncedAt }))
        }
      } catch (error) {
        if (active) setState((previous) => ({ ...(previous.userId === userId ? previous : { conflicts: [], pendingCount: 0 }), userId, message: error.name === 'OfflineStorageBlockedError' ? error.message : 'No se pudieron comprobar o sincronizar los cambios locales. Intentalo de nuevo.' }))
      } finally { busy = false }
    }
    synchronize()
    if (online) invalidateDoseData(queryClient, userId)
    window.addEventListener('app-medica-queue-changed', synchronize)
    const timer = window.setInterval(synchronize, 30_000)
    return () => {
      active = false
      window.clearInterval(timer)
      window.removeEventListener('app-medica-queue-changed', synchronize)
    }
  }, [online, queryClient, revision, userId])

  async function discard(change) {
    if (!window.confirm('Se descartara solo este cambio local. La toma del servidor no se modificara. ¿Continuar?')) return
    try {
      await removeDoseMutation(change.idempotencyKey, userId, change.session)
      invalidateDoseData(queryClient, userId)
      retry()
    } catch {
      setState((previous) => ({ ...previous, message: 'No se pudo descartar el cambio local. Intentalo de nuevo.' }))
    }
  }

  return { ...(state.userId === userId ? state : { message: '', conflicts: [], pendingCount: 0 }), retry, discard }
}
