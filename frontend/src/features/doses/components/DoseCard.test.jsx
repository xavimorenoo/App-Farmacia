import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'

import { DoseCard } from './DoseCard'

const dose = { id: 'fixture', medicine_name: 'Prueba', dosage_text: 'Dato ficticio', status: 'pending', scheduled_at: '2030-01-02T00:30:00Z' }

test('canceling the optional note never skips a dose', () => {
  const onSkipped = vi.fn()
  const prompt = vi.spyOn(window, 'prompt').mockReturnValue(null)
  render(<DoseCard dose={dose} timeZone="Atlantic/Canary" onSkipped={onSkipped} />)
  fireEvent.click(screen.getByRole('button', { name: 'Omitir' }))
  expect(onSkipped).not.toHaveBeenCalled()
  prompt.mockReturnValue('')
  fireEvent.click(screen.getByRole('button', { name: 'Omitir' }))
  expect(onSkipped).toHaveBeenCalledWith(dose, '')
  prompt.mockRestore()
})

test('shows the account timezone and disables actions while saving', () => {
  render(<DoseCard dose={dose} timeZone="Europe/Madrid" busy />)
  expect(screen.getByText('01:30')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Tomada' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Omitir' })).toBeDisabled()
})
