import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, test, vi } from 'vitest'

import { streamAssistant } from '../api/chat'
import { AssistantPage } from './AssistantPage'

vi.mock('../api/chat', () => ({ streamAssistant: vi.fn() }))

beforeEach(() => { streamAssistant.mockReset() })

function open() { return render(<MemoryRouter><AssistantPage /></MemoryRouter>) }
function ask(text = 'Consulta el calendario') {
  fireEvent.change(screen.getByLabelText('Pregunta al asistente'), { target: { value: text } })
  fireEvent.click(screen.getByRole('button', { name: 'Enviar pregunta' }))
}

test('renders host evidence with distinct origin and drops unsafe source links', async () => {
  streamAssistant.mockImplementation(async (_payload, event) => {
    event('message', { mode: 'evidence', content: 'Datos consultados.', evidence: [
      { id: '1', kind: 'calendar', title: 'Pauta confirmada', text: 'Fecha: datos sintéticos', source_url: '/calendario', source_label: 'Calendario' },
      { id: '2', kind: 'document', title: 'Prospecto de prueba', text: 'Fragmento oficial de prueba', source_url: 'https://cima.aemps.es/p.pdf', source_label: 'Documento oficial' },
      { id: '3', kind: 'document', title: 'No mostrar', text: 'UNSAFE', source_url: 'javascript:alert(1)' },
    ] })
  })
  open()
  ask()
  expect(await screen.findByRole('heading', { name: 'Pauta confirmada' })).toBeInTheDocument()
  expect(screen.getByText('Datos de tu pauta confirmada')).toBeInTheDocument()
  expect(screen.getByText(/Fragmento del documento oficial/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Documento oficial' })).toHaveAttribute('href', 'https://cima.aemps.es/p.pdf')
  expect(screen.queryByText('UNSAFE')).not.toBeInTheDocument()
})

test('clearing the chat cancels the request and late results cannot restore it', async () => {
  let callback, release, signal
  streamAssistant.mockImplementation((_payload, event, requestSignal) => {
    callback = event; signal = requestSignal
    return new Promise((resolve) => { release = resolve })
  })
  open()
  ask('Pregunta que se borra')
  fireEvent.click(screen.getByRole('button', { name: 'Borrar sesión' }))
  expect(signal.aborted).toBe(true)
  await act(async () => { callback('message', { content: 'LATE_RESULT' }); release() })
  expect(screen.queryByText('LATE_RESULT')).not.toBeInTheDocument()
  expect(screen.queryByText('Pregunta que se borra')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '¿Cuál es mi próxima toma?' })).toBeEnabled()
})

test('unmount cancels an in-flight query and does not block another route', () => {
  let signal
  streamAssistant.mockImplementation((_payload, _event, requestSignal) => {
    signal = requestSignal
    return new Promise(() => {})
  })
  const view = open()
  ask()
  view.unmount()
  expect(signal.aborted).toBe(true)
})

test('only the current question is sent, not previous assistant claims', async () => {
  streamAssistant.mockImplementation(async (_payload, event) => event('message', { mode: 'refusal', content: 'First result', evidence: [] }))
  open()
  ask('Primera pregunta')
  await screen.findByText('First result')
  ask('Segunda pregunta')
  await waitFor(() => expect(streamAssistant).toHaveBeenCalledTimes(2))
  expect(streamAssistant.mock.calls[1][0].messages).toEqual([{ role: 'user', content: 'Segunda pregunta' }])
})

test('a legacy free-form backend answer is not labelled as verified evidence', async () => {
  streamAssistant.mockImplementation(async (_payload, event) => event('message', { content: 'UNVERIFIED_LEGACY_ANSWER' }))
  open()
  ask()
  expect(await screen.findByText(/no tiene un formato verificable/)).toBeInTheDocument()
  expect(screen.queryByText('UNVERIFIED_LEGACY_ANSWER')).not.toBeInTheDocument()
})
