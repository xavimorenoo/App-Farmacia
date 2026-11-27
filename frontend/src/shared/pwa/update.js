let installer = null
const listeners = new Set()

export function announceUpdate(install) {
  installer = install
  listeners.forEach((listener) => listener())
}

export const getUpdateInstaller = () => installer
export function subscribeToUpdates(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
