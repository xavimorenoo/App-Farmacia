import { useSyncExternalStore } from 'react'
import { getUpdateInstaller, subscribeToUpdates } from '../../shared/pwa/update'

export function useServiceWorkerUpdate() {
  return useSyncExternalStore(subscribeToUpdates, getUpdateInstaller, () => null)
}
