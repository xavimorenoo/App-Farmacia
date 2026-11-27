import { useEffect, useState } from 'react'

import { claimNotification, getNotificationPreferences, getVapidPublicKey, listDueNotifications, markNotificationSent, pushSubscriptionStatus } from '../api/notifications'
import { activeRegistration, showLocalNotification } from '../../../shared/pwa/notifications'
import { notificationDevice } from '../../../shared/pwa/notificationDevice'
import { useNotificationPermission } from '../../../shared/pwa/notificationPermission'

export function useForegroundNotifications({ online, userId }) {
  const permission = useNotificationPermission()
  const [preferencesRevision, setPreferencesRevision] = useState(0)

  useEffect(() => {
    const preferencesChanged = () => setPreferencesRevision((value) => value + 1)
    window.addEventListener('app-medica-notification-preferences', preferencesChanged)
    window.addEventListener('storage', preferencesChanged)
    return () => {
      window.removeEventListener('app-medica-notification-preferences', preferencesChanged)
      window.removeEventListener('storage', preferencesChanged)
    }
  }, [])

  useEffect(() => {
    if (!online || !userId || permission !== 'granted') return undefined
    let cancelled = false
    let interval
    let polling = false
    const device = notificationDevice(userId)
    if (!device.enabled || !device.id) return undefined

    async function poll() {
      if (cancelled || polling) return
      polling = true
      try {
        const preferences = await getNotificationPreferences()
        if (cancelled || !preferences.enabled || !notificationDevice(userId).enabled) return
        const registration = await activeRegistration()
        const subscription = await registration?.pushManager?.getSubscription()
        if (subscription) {
          const vapid = await getVapidPublicKey()
          if (cancelled) return
          if (vapid.available && (await pushSubscriptionStatus(subscription.endpoint)).registered) return
        }
        if (cancelled) return
        const doses = await listDueNotifications(device.id)
        for (const dose of doses) {
          if (cancelled) break
          let claim
          try { claim = await claimNotification(dose.id, device.id) }
          catch (error) { if ([404, 409].includes(error.status)) continue; throw error }
          if (cancelled) break
          await showLocalNotification()
          if (!cancelled) await markNotificationSent(dose.id, device.id, claim.claim_token)
        }
      } catch {
        // Web Push o el siguiente ciclo se encargaran del aviso.
      } finally { polling = false }
    }

    async function start() {
      let seconds = 60
      try {
        const preferences = await getNotificationPreferences()
        if (cancelled) return
        seconds = preferences.polling_interval_seconds
        await poll()
      } catch {
        // Un fallo temporal no debe desactivar silenciosamente los siguientes ciclos.
      }
      if (!cancelled) interval = window.setInterval(poll, seconds * 1000)
    }

    start()
    return () => {
      cancelled = true
      if (interval) window.clearInterval(interval)
    }
  }, [online, permission, preferencesRevision, userId])
}
