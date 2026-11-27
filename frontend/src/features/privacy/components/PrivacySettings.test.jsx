import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import { PrivacySettings } from './PrivacySettings'
import { createDeletionRequest, deleteAccount, getDeletionRequest, getPrivacyPreferences } from '../api/privacy'

const mocks = vi.hoisted(() => ({ logout: vi.fn() }))
vi.mock('../../auth/model/AuthContext', () => ({ useAuth: () => ({ logout: mocks.logout }) }))
vi.mock('../api/privacy', () => ({ createDeletionRequest: vi.fn(), deleteAccount: vi.fn(), getDeletionRequest: vi.fn(), getPrivacyPreferences: vi.fn() }))

beforeEach(() => {
  vi.clearAllMocks()
  getPrivacyPreferences.mockResolvedValue({ retain_prescription_originals: false, retain_chat_history: false })
  getDeletionRequest.mockResolvedValue(null)
  deleteAccount.mockResolvedValue(null)
  mocks.logout.mockResolvedValue(undefined)
})

test('deletion requires explicit confirmation and password; cancellation never calls the API', async () => {
  render(<PrivacySettings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Eliminar mi cuenta' }))
  expect(screen.getByRole('button', { name: 'Eliminar definitivamente' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Contraseña actual para eliminar la cuenta'), { target: { value: 'synthetic-password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
  expect(deleteAccount).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Eliminar mi cuenta' }))
  expect(screen.getByLabelText('Contraseña actual para eliminar la cuenta')).toHaveValue('')
})

test('successful deletion calls only the account endpoint then clears the session', async () => {
  render(<PrivacySettings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Eliminar mi cuenta' }))
  fireEvent.change(screen.getByLabelText('Contraseña actual para eliminar la cuenta'), { target: { value: 'synthetic-password' } })
  fireEvent.change(screen.getByLabelText('Escribe ELIMINAR para confirmar'), { target: { value: 'ELIMINAR' } })
  fireEvent.click(screen.getByRole('button', { name: 'Eliminar definitivamente' }))
  await waitFor(() => expect(mocks.logout).toHaveBeenCalledOnce())
  expect(deleteAccount).toHaveBeenCalledExactlyOnceWith('synthetic-password', 'ELIMINAR')
  expect(createDeletionRequest).not.toHaveBeenCalled()
})

test('a failed password confirmation keeps the session and exposes a readable error', async () => {
  deleteAccount.mockRejectedValue(new Error('Contraseña incorrecta.'))
  render(<PrivacySettings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Eliminar mi cuenta' }))
  fireEvent.change(screen.getByLabelText('Contraseña actual para eliminar la cuenta'), { target: { value: 'wrong' } })
  fireEvent.change(screen.getByLabelText('Escribe ELIMINAR para confirmar'), { target: { value: 'ELIMINAR' } })
  fireEvent.click(screen.getByRole('button', { name: 'Eliminar definitivamente' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Contraseña incorrecta.')
  expect(mocks.logout).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Eliminar definitivamente' })).toBeEnabled()
})
