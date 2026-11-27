import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { NotificationPreferences } from './NotificationPreferences'
import { activeRegistration, showLocalNotification } from '../../../shared/pwa/notifications'
import { notificationDevice } from '../../../shared/pwa/notificationDevice'
import { deletePushSubscription, getNotificationPreferences, getVapidPublicKey, pushSubscriptionStatus, savePushSubscription, updateNotificationPreferences } from '../api/notifications'

vi.mock('../api/notifications', () => ({
  getNotificationPreferences: vi.fn().mockResolvedValue({ enabled: false, reminder_minutes_before: 10, polling_interval_seconds: 60 }),
  getVapidPublicKey: vi.fn().mockResolvedValue({ available: false }),
  updateNotificationPreferences: vi.fn(async (changes) => ({ enabled: false, reminder_minutes_before: 10, polling_interval_seconds: 60, ...changes })),
  deletePushSubscription: vi.fn(), savePushSubscription: vi.fn(), pushSubscriptionStatus: vi.fn(),
}))
vi.mock('../../../shared/pwa/notifications', () => ({ activeRegistration: vi.fn().mockResolvedValue(null), showLocalNotification: vi.fn().mockResolvedValue(undefined) }))

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  getNotificationPreferences.mockResolvedValue({ enabled: false, polling_interval_seconds: 60 })
  getVapidPublicKey.mockResolvedValue({ available: false })
  activeRegistration.mockResolvedValue(null)
  deletePushSubscription.mockResolvedValue({})
  savePushSubscription.mockResolvedValue({})
  pushSubscriptionStatus.mockResolvedValue({ registered: true })
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('Notification', { permission: 'default', requestPermission: vi.fn(async () => { Notification.permission = 'granted'; return 'granted' }) })
})
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

test('requests permission only after an explicit action and delegates the test to the worker helper', async () => {
  render(<NotificationPreferences userId="alice" />)
  const button = await screen.findByRole('button', { name: 'Activar recordatorios' })
  expect(Notification.requestPermission).not.toHaveBeenCalled()
  fireEvent.click(button)
  await screen.findByRole('button', { name: 'Desactivar en este dispositivo' })
  expect(Notification.requestPermission).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByText('Opciones avanzadas'))
  fireEvent.click(screen.getByRole('button', { name: 'Probar aviso' }))
  await waitFor(() => expect(showLocalNotification).toHaveBeenCalledWith(true))
})

test('does not leave preferences loading when push is unavailable', async () => {
  vi.stubGlobal('isSecureContext', false)
  render(<NotificationPreferences userId="alice" />)
  expect(await screen.findByText('Permiso del navegador: No disponibles')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Activar recordatorios' })).toBeDisabled()
  expect(Notification.requestPermission).not.toHaveBeenCalled()
})

test('disabling this browser does not disable other devices, even if the server is unavailable', async () => {
  const subscription = mockPush()
  getNotificationPreferences.mockResolvedValue({ enabled: true, polling_interval_seconds: 60 })
  deletePushSubscription.mockRejectedValueOnce(new Error('Servidor no disponible.'))
  render(<NotificationPreferences userId="alice" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Desactivar en este dispositivo' }))
  await waitFor(() => expect(subscription.unsubscribe).toHaveBeenCalledTimes(1))
  expect(await screen.findByRole('alert')).toHaveTextContent('Servidor no disponible.')
  expect(updateNotificationPreferences).not.toHaveBeenCalled()
  expect(notificationDevice('alice').enabled).toBe(false)
  expect(screen.getByRole('checkbox')).toBeChecked()
})

test('a native unsubscribe failure remains visible and does not claim Web Push is disabled', async () => {
  const subscription = mockPush(true)
  subscription.unsubscribe.mockResolvedValueOnce(false)
  render(<NotificationPreferences userId="alice" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Desactivar en este dispositivo' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo desactivar Web Push')
  expect(screen.getByRole('button', { name: 'Desactivar en este dispositivo' })).toBeVisible()
  expect(updateNotificationPreferences).not.toHaveBeenCalled()
})

test('does not create a subscription or enable a different account after unmount', async () => {
  let resolve
  Notification.requestPermission.mockReturnValue(new Promise((done) => { resolve = done }))
  const view = render(<NotificationPreferences userId="alice" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Activar recordatorios' }))
  view.unmount()
  resolve('granted')
  await waitFor(() => expect(Notification.requestPermission).toHaveBeenCalledTimes(1))
  expect(savePushSubscription).not.toHaveBeenCalled()
  expect(updateNotificationPreferences).not.toHaveBeenCalled()
  expect(notificationDevice('alice').enabled).toBe(false)
})

test('an enrollment failure removes the newly created native subscription', async () => {
  const subscription = mockPush(false)
  savePushSubscription.mockRejectedValueOnce(new Error('No se pudo vincular.'))
  render(<NotificationPreferences userId="alice" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Activar recordatorios' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo vincular.')
  expect(subscription.unsubscribe).toHaveBeenCalledTimes(1)
  expect(notificationDevice('alice').enabled).toBe(false)
})

test('blocked permission is clear and is never requested on mount', async () => {
  Notification.permission = 'denied'
  render(<NotificationPreferences userId="alice" />)
  expect(await screen.findByText('Permiso del navegador: Bloqueadas')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Activar recordatorios' })).toBeDisabled()
  expect(Notification.requestPermission).not.toHaveBeenCalled()
})

test('Probar aviso can request pending permission without enabling reminders or enrolling push', async () => {
  render(<NotificationPreferences userId="alice" />)
  await screen.findByRole('button', { name: 'Activar recordatorios' })
  fireEvent.click(screen.getByText('Opciones avanzadas'))
  const button = screen.getByRole('button', { name: 'Probar aviso' })
  expect(button).toBeEnabled()
  fireEvent.click(button)
  await waitFor(() => expect(showLocalNotification).toHaveBeenCalledWith(true))
  expect(Notification.requestPermission).toHaveBeenCalledTimes(1)
  expect(updateNotificationPreferences).not.toHaveBeenCalled()
  expect(savePushSubscription).not.toHaveBeenCalled()
  expect(notificationDevice('alice').enabled).toBe(false)
  expect(await screen.findByRole('status')).toHaveTextContent('Aviso de prueba enviado al navegador')
})

test('denied permission explains site settings rather than leaving a silent disabled test button', async () => {
  Notification.permission = 'denied'
  render(<NotificationPreferences userId="alice" />)
  await screen.findByText('Permiso del navegador: Bloqueadas')
  fireEvent.click(screen.getByText('Opciones avanzadas'))
  fireEvent.click(screen.getByRole('button', { name: 'Probar aviso' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('permisos del sitio')
  expect(Notification.requestPermission).not.toHaveBeenCalled()
  expect(showLocalNotification).not.toHaveBeenCalled()
})

test('returning from browser settings refreshes permission without reloading the page', async () => {
  Notification.permission = 'denied'
  render(<NotificationPreferences userId="alice" />)
  await screen.findByText('Permiso del navegador: Bloqueadas')
  Notification.permission = 'granted'
  fireEvent(window, new Event('focus'))
  await screen.findByText('Permiso del navegador: Permitidas')
  expect(screen.getByRole('button', { name: 'Activar recordatorios' })).toBeEnabled()
})

test('dismissing the permission dialog neither sends a notice nor claims success', async () => {
  Notification.requestPermission.mockResolvedValueOnce('default')
  render(<NotificationPreferences userId="alice" />)
  await screen.findByRole('button', { name: 'Activar recordatorios' })
  fireEvent.click(screen.getByText('Opciones avanzadas'))
  fireEvent.click(screen.getByRole('button', { name: 'Probar aviso' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No has concedido')
  expect(showLocalNotification).not.toHaveBeenCalled()
})

test('a pending test permission result is ignored after unmount', async () => {
  let release
  Notification.requestPermission.mockReturnValueOnce(new Promise((resolve) => { release = resolve }))
  const view = render(<NotificationPreferences userId="alice" />)
  await screen.findByRole('button', { name: 'Activar recordatorios' })
  fireEvent.click(screen.getByText('Opciones avanzadas'))
  fireEvent.click(screen.getByRole('button', { name: 'Probar aviso' }))
  await waitFor(() => expect(Notification.requestPermission).toHaveBeenCalled())
  view.unmount()
  release('granted')
  await Promise.resolve()
  expect(showLocalNotification).not.toHaveBeenCalled()
})

function mockPush(existing = true) {
  vi.stubGlobal('PushManager', class {})
  vi.stubGlobal('navigator', { serviceWorker: {} })
  const subscription = { endpoint: 'https://fcm.googleapis.com/send/synthetic', unsubscribe: vi.fn().mockResolvedValue(true), toJSON: () => ({}) }
  activeRegistration.mockResolvedValue({ active: true, pushManager: {
    getSubscription: vi.fn().mockResolvedValue(existing ? subscription : null), subscribe: vi.fn().mockResolvedValue(subscription),
  } })
  getVapidPublicKey.mockResolvedValue({ available: true, public_key: 'AQ' })
  return subscription
}
