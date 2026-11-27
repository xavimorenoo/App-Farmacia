import { Bell, BellOff, CheckCircle2, ChevronDown, Send, ShieldX } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { activeRegistration, showLocalNotification } from '../../../shared/pwa/notifications'
import { notificationDevice, setNotificationDevice } from '../../../shared/pwa/notificationDevice'
import { notificationPermissionHelp, requestNotificationPermission, useNotificationPermission } from '../../../shared/pwa/notificationPermission'
import { deletePushSubscription, getNotificationPreferences, getVapidPublicKey, pushSubscriptionStatus, savePushSubscription, updateNotificationPreferences } from '../api/notifications'

export function NotificationPreferences({ userId }) {
  const [preferences, setPreferences] = useState({ enabled: false, polling_interval_seconds: 60 })
  const permission = useNotificationPermission()
  const [vapid, setVapid] = useState({ available: false })
  const [subscribed, setSubscribed] = useState(false)
  const [deviceEnabled, setDeviceEnabled] = useState(() => notificationDevice(userId).enabled)
  const [status, setStatus] = useState('loading')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const alive = useRef(null)

  useEffect(() => {
    if (permission === 'granted') setError('')
  }, [permission])

  useEffect(() => {
    alive.current = userId
    setStatus('loading'); setError(''); setNotice(''); setBusy(false)
    setDeviceEnabled(notificationDevice(userId).enabled)
    let cancelled = false
    async function load() {
      try {
        const [values, key, subscription] = await Promise.all([getNotificationPreferences(), getVapidPublicKey(), existingSubscription()])
        const owned = subscription ? await pushSubscriptionStatus(subscription.endpoint) : { registered: false }
        if (cancelled) return
        setPreferences(values)
        setVapid(key)
        setSubscribed(owned.registered)
        setStatus('ready')
      } catch (nextError) {
        if (!cancelled) { setError(nextError.message); setStatus('error') }
      }
    }
    load()
    return () => { cancelled = true; alive.current = null }
  }, [userId])

  async function save(changes) {
    const saved = await updateNotificationPreferences(changes)
    if (alive.current === userId) {
      setPreferences(saved)
      window.dispatchEvent(new Event('app-medica-notification-preferences'))
    }
    return saved
  }

  async function changeAccount(changes) {
    setBusy(true); setError(''); setNotice('')
    try { await save(changes) } catch (nextError) { if (alive.current === userId) setError(nextError.message) }
    finally { if (alive.current === userId) setBusy(false) }
  }

  async function enableDevice() {
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await requestNotificationPermission()
      if (alive.current !== userId) return
      if (result !== 'granted') throw new Error(notificationPermissionHelp(result))
      if (vapid.available && 'serviceWorker' in navigator && 'PushManager' in window) {
        const registration = await activeRegistration()
        if (alive.current !== userId) return
        if (!registration?.active) throw new Error('La PWA aun no esta lista para Web Push. Recarga la app en HTTPS o localhost.')
        let subscription = await registration.pushManager.getSubscription()
        if (alive.current !== userId) return
        const key = urlBase64ToUint8Array(vapid.public_key)
        const previousKey = subscription?.options?.applicationServerKey
        const keyChanged = previousKey && new Uint8Array(previousKey).join() !== key.join()
        if (subscription && (keyChanged || !(await pushSubscriptionStatus(subscription.endpoint)).registered)) {
          if (alive.current !== userId) return
          await deletePushSubscription(subscription.endpoint)
          await subscription.unsubscribe()
          subscription = null
        }
        if (alive.current !== userId) return
        const created = !subscription
        subscription ||= await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key })
        if (alive.current !== userId) { if (created) await subscription.unsubscribe(); return }
        try { await savePushSubscription(subscription) }
        catch (nextError) { if (created) await subscription.unsubscribe(); throw nextError }
        if (alive.current !== userId) return
        setSubscribed(true)
      }
      if (!preferences.enabled) await save({ enabled: true })
      if (alive.current !== userId) return
      setNotificationDevice(userId, true)
      setDeviceEnabled(true)
    } catch (nextError) { if (alive.current === userId) setError(nextError.message) }
    finally { if (alive.current === userId) setBusy(false) }
  }

  async function disableDevice() {
    setBusy(true); setError(''); setNotice('')
    try {
      setNotificationDevice(userId, false)
      setDeviceEnabled(false)
      const subscription = await existingSubscription()
      if (alive.current !== userId) return
      if (subscription) {
        let serverError
        try { await deletePushSubscription(subscription.endpoint) }
        catch (nextError) { serverError = nextError }
        const removed = await subscription.unsubscribe()
        if (!removed) throw new Error('No se pudo desactivar Web Push. Revisa el permiso del navegador.')
        if (alive.current === userId) setSubscribed(false)
        if (serverError) throw serverError
      }
      if (alive.current === userId) setSubscribed(false)
    } catch (nextError) { if (alive.current === userId) setError(nextError.message) }
    finally { if (alive.current === userId) setBusy(false) }
  }

  async function testNotification() {
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await requestNotificationPermission()
      if (alive.current !== userId) return
      if (result !== 'granted') throw new Error(notificationPermissionHelp(result))
      await showLocalNotification(true)
      if (alive.current === userId) setNotice('Aviso de prueba enviado al navegador. Si no lo ves, revisa las notificaciones del sistema y el modo No molestar.')
    } catch (nextError) {
      if (alive.current === userId) setError(nextError.name === 'NotAllowedError' ? notificationPermissionHelp('denied') : nextError.message)
    } finally { if (alive.current === userId) setBusy(false) }
  }

  const browserState = permission === 'granted' ? 'Permitidas' : permission === 'denied' ? 'Bloqueadas' : permission === 'unsupported' ? 'No disponibles' : 'Pendientes'
  const BrowserIcon = permission === 'granted' ? CheckCircle2 : permission === 'denied' ? ShieldX : BellOff
  const deviceActive = deviceEnabled || subscribed
  return <section className="section-panel notification-settings">
    <div className="panel-heading"><h2>Recordatorios</h2></div>
    {error && <div className="inline-alert inline-alert-error" role="alert">{error}</div>}
    {status === 'loading' ? <div className="page-state compact" role="status" aria-label="Cargando recordatorios"><span className="spinner" /></div> : status === 'error' ? <button className="button" type="button" onClick={() => window.location.reload()}>Reintentar</button> : <>
      <div className="permission-status"><BrowserIcon /><div><strong>Permiso del navegador: {browserState}</strong><small>{subscribed ? 'Web Push vinculado a esta cuenta.' : deviceEnabled ? 'Avisos locales con la app abierta.' : 'Avisos desactivados en este dispositivo.'}</small></div></div>
      {permission !== 'granted' && <p className="muted notification-permission-help" id="notification-permission-help">{permission === 'default' ? 'El permiso está pendiente. Al pulsar Probar aviso, el navegador podrá solicitarlo; la prueba no activa los recordatorios.' : notificationPermissionHelp(permission)}</p>}
      <div className="settings-form-row">
        <label className="checkbox-row"><input type="checkbox" checked={preferences.enabled} disabled={busy} onChange={(event) => changeAccount({ enabled: event.target.checked })} />Recordatorios de la cuenta (todos los dispositivos)</label>
        <div className="settings-device-action"><span>Este dispositivo</span>
          {!deviceActive ? <button className="button button-primary" type="button" onClick={enableDevice} disabled={busy || permission === 'denied' || permission === 'unsupported'}><Bell />Activar recordatorios</button> : <button className="button button-outline" type="button" onClick={disableDevice} disabled={busy}><BellOff />Desactivar en este dispositivo</button>}
        </div>
      </div>
      {!preferences.enabled && deviceActive && <p className="muted">Los recordatorios de la cuenta están desactivados.</p>}
      <p className="muted">Antelación: la indicada en cada tratamiento. Los avisos caducan 30 minutos después de la toma.</p>
      <details className="advanced-settings"><summary><ChevronDown aria-hidden="true" />Opciones avanzadas</summary>
        <label>Comprobación en primer plano<select value={preferences.polling_interval_seconds} disabled={busy} onChange={(event) => changeAccount({ polling_interval_seconds: Number(event.target.value) })}><option value="30">Cada 30 segundos</option><option value="60">Cada minuto</option><option value="300">Cada 5 minutos</option></select></label>
        <button className="button button-quiet" type="button" onClick={testNotification} disabled={busy || permission === 'unsupported'} aria-describedby={permission !== 'granted' ? 'notification-permission-help' : undefined}><Send />Probar aviso</button>
        {notice && <p className="muted notification-test-status" role="status">{notice}</p>}
        {!vapid.available && <p className="muted">Web Push no está configurado en el servidor. Solo hay avisos locales con la app abierta.</p>}
      </details>
    </>}
  </section>
}

async function existingSubscription() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) return null
  const registration = await activeRegistration()
  return registration?.pushManager?.getSubscription() || null
}

function urlBase64ToUint8Array(value) {
  const raw = atob((value + '='.repeat((4 - value.length % 4) % 4)).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (character) => character.charCodeAt(0))
}
