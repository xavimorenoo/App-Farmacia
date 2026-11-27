import { useSyncExternalStore } from 'react'

const listeners = new Set()
let stopWatching = null

export function notificationPermission() {
  return window.isSecureContext && 'Notification' in window ? Notification.permission : 'unsupported'
}

function changed() {
  listeners.forEach((listener) => listener())
}

function subscribe(listener) {
  listeners.add(listener)
  if (listeners.size === 1) {
    let disposed = false
    let permissionStatus
    const visible = () => { if (document.visibilityState === 'visible') changed() }
    window.addEventListener('focus', changed)
    document.addEventListener('visibilitychange', visible)
    if (navigator.permissions?.query) {
      Promise.resolve().then(() => navigator.permissions.query({ name: 'notifications' })).then((value) => {
        if (disposed) return
        permissionStatus = value
        permissionStatus.addEventListener('change', changed)
        changed()
      }).catch(() => { /* Focus/visibility also cover browsers without this permission query. */ })
    }
    stopWatching = () => {
      disposed = true
      window.removeEventListener('focus', changed)
      document.removeEventListener('visibilitychange', visible)
      permissionStatus?.removeEventListener('change', changed)
    }
  }
  return () => {
    listeners.delete(listener)
    if (!listeners.size) { stopWatching?.(); stopWatching = null }
  }
}

export function useNotificationPermission() {
  return useSyncExternalStore(subscribe, notificationPermission, () => 'unsupported')
}

export async function requestNotificationPermission() {
  const current = notificationPermission()
  if (current !== 'default') return current
  const permission = await Notification.requestPermission()
  changed()
  return permission
}

export function notificationPermissionHelp(permission) {
  if (permission === 'denied') return 'Las notificaciones están bloqueadas. En los permisos del sitio del navegador, cambia Notificaciones a Permitir y vuelve a la app.'
  if (permission === 'unsupported') return window.isSecureContext
    ? 'Este navegador no ofrece notificaciones. Prueba con un navegador compatible; en iPhone o iPad puede ser necesario abrir la app instalada.'
    : 'Las notificaciones necesitan HTTPS o localhost. En este PC abre http://localhost:8080; desde otro dispositivo usa la URL privada HTTPS.'
  return 'No has concedido el permiso. Puedes volver a pulsar Probar aviso y elegir Permitir en el navegador.'
}
