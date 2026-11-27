import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'

import { ActionMenu } from './ActionMenu'

test('moves focus into the disclosure and returns it on Escape', () => {
  render(<ActionMenu label="Menú de cuenta" trigger="CD"><button>Preferencias</button></ActionMenu>)
  const trigger = screen.getByRole('button', { name: 'Menú de cuenta' })
  fireEvent.click(trigger)
  expect(trigger).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('button', { name: 'Preferencias' })).toHaveFocus()
  fireEvent.keyDown(screen.getByRole('button', { name: 'Preferencias' }), { key: 'Escape' })
  expect(trigger).toHaveFocus()
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
})

test('closes after an action without losing its callback', () => {
  const action = vi.fn()
  render(<ActionMenu label="Acciones" trigger="..."><button onClick={action}>Pausar</button></ActionMenu>)
  fireEvent.click(screen.getByRole('button', { name: 'Acciones' }))
  fireEvent.click(screen.getByRole('button', { name: 'Pausar' }))
  expect(action).toHaveBeenCalledOnce()
  expect(screen.getByRole('button', { name: 'Acciones' })).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByRole('button', { name: 'Acciones' })).toHaveFocus()
})

test('opens above a low trigger instead of hiding actions below the viewport', () => {
  const previous = window.innerHeight
  Object.defineProperty(window, 'innerHeight', { value: 300, configurable: true })
  const rect = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function () {
    if (this.classList.contains('action-menu-trigger')) return { top: 230, bottom: 274, height: 44 }
    return { top: 282, bottom: 482, height: 200 }
  })
  try {
    render(<ActionMenu label="Acciones" trigger="..."><button>Eliminar</button></ActionMenu>)
    fireEvent.click(screen.getByRole('button', { name: 'Acciones' }))
    expect(screen.getByRole('button', { name: 'Eliminar' }).parentElement).toHaveClass('action-popover-up')
    expect(screen.getByRole('button', { name: 'Eliminar' })).toHaveFocus()
  } finally {
    rect.mockRestore()
    Object.defineProperty(window, 'innerHeight', { value: previous, configurable: true })
  }
})
