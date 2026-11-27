import { act, fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { PrescriptionCamera } from './PrescriptionCamera'

test('stops a camera stream that arrives after cancel or unmount', async () => {
  let finish
  const stop = vi.fn()
  const media = vi.fn(() => new Promise((resolve) => { finish = resolve }))
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: media } })
  const { unmount } = render(<PrescriptionCamera onError={vi.fn()} onCapture={vi.fn()} />)
  expect(media).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar cámara' }))
  await act(async () => finish({ getTracks: () => [{ stop }] }))
  expect(stop).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  unmount()
  await act(async () => finish({ getTracks: () => [{ stop }] }))
  expect(stop).toHaveBeenCalledTimes(2)
})

test('denied camera permission displays a controlled error and allows manual entry', async () => {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError')) } })
  const error = vi.fn()
  const manual = vi.fn()
  render(<PrescriptionCamera onError={error} onCapture={vi.fn()} onManualEntry={manual} />)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Permiso de cámara bloqueado')
  expect(error).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Introducir manualmente' }))
  expect(manual).toHaveBeenCalledTimes(1)
})

test('retries only unsupported constraints with a generic video request', async () => {
  const stop = vi.fn()
  const media = vi.fn().mockRejectedValueOnce(new DOMException('constraints', 'OverconstrainedError')).mockResolvedValue({ getTracks: () => [{ stop }] })
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: media } })
  render(<PrescriptionCamera onCapture={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  await screen.findByRole('button', { name: 'Capturar receta' })
  expect(media).toHaveBeenCalledTimes(2)
  expect(media).toHaveBeenLastCalledWith({ video: true, audio: false })
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar cámara' }))
  expect(stop).toHaveBeenCalledTimes(1)
})

test('an unavailable API is distinguished from insecure HTTP', async () => {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: undefined })
  render(<PrescriptionCamera onCapture={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Este navegador no ofrece acceso a la cámara')
})

test('does not capture a frame before video data is ready and stops tracks on cancel', async () => {
  const stop = vi.fn()
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) } })
  render(<PrescriptionCamera onError={vi.fn()} onCapture={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  expect(await screen.findByRole('button', { name: 'Capturar receta' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar cámara' }))
  expect(stop).toHaveBeenCalledTimes(1)
})

test.each([
  ['NotAllowedError', 'Permiso de cámara bloqueado'],
  ['NotFoundError', 'No se encontró una cámara'],
  ['NotReadableError', 'La cámara no está disponible'],
  ['AbortError', 'La cámara no pudo iniciarse'],
])('explains %s without blaming localhost or discarding a draft', async (name, title) => {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('private driver message', name)) } })
  const error = vi.fn()
  render(<PrescriptionCamera onError={error} onCapture={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(title)
  expect(screen.getByRole('alert')).not.toHaveTextContent(name)
  expect(screen.getByRole('alert')).not.toHaveTextContent('Código:')
  expect(error).not.toHaveBeenCalled()
  expect(screen.queryByText(/private driver message/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Usar cámara' })).toBeEnabled()
  expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1)
})

test('insecure HTTP is rejected before requesting a device', async () => {
  const media = vi.fn()
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: media } })
  vi.stubGlobal('isSecureContext', false)
  try {
    render(<PrescriptionCamera onCapture={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('La cámara necesita una conexión segura')
    expect(media).not.toHaveBeenCalled()
  } finally { vi.unstubAllGlobals() }
})

test('video failure releases the active stream', async () => {
  const stop = vi.fn()
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) } })
  const { container } = render(<PrescriptionCamera onCapture={vi.fn()} />)
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' })))
  fireEvent.error(container.querySelector('video'))
  expect(await screen.findByRole('alert')).toHaveTextContent('La cámara no está disponible')
  expect(stop).toHaveBeenCalledTimes(1)
  expect(container.querySelector('video')).toBeNull()
})
