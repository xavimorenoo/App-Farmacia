import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { MedicinesPage } from './MedicinesPage'
import { searchMedicines, getMedicineByRegistration } from '../api/medicamentos'

vi.mock('../api/medicamentos', () => ({ searchMedicines: vi.fn(), getMedicineByRegistration: vi.fn() }))
const items = [{ nombre: 'Prueba A', nregistro: '123' }, { nombre: 'Prueba B', nregistro: '456' }]
beforeEach(() => {
  vi.clearAllMocks()
  searchMedicines.mockResolvedValue({ items })
  getMedicineByRegistration.mockResolvedValue(items[0])
})
async function search() {
  fireEvent.change(screen.getByLabelText('Nombre del medicamento'), { target: { value: 'Prueba' } })
  fireEvent.click(screen.getByRole('button', { name: 'Buscar', exact: true }))
  await screen.findByRole('heading', { name: 'Resultados (2)' })
}

test('clearing a search also clears its results and official detail', async () => {
  render(<MedicinesPage />)
  await search()
  fireEvent.click(screen.getByRole('button', { name: 'Limpiar búsqueda' }))
  expect(screen.queryByText('Resultados (2)')).not.toBeInTheDocument()
  expect(screen.getByText('Empieza con una búsqueda')).toBeInTheDocument()
})

test('closing a loading detail ignores its late response', async () => {
  let complete
  getMedicineByRegistration.mockImplementation(() => new Promise((resolve) => { complete = resolve }))
  render(<MedicinesPage />)
  await search()
  fireEvent.click(screen.getAllByRole('button', { name: 'Ver detalle' })[0])
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar', exact: true }))
  await act(async () => complete(items[0]))
  expect(screen.getByRole('heading', { name: 'Detalle del medicamento' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Detalle', exact: true })).not.toBeInTheDocument()
})

test('an older detail never replaces the latest selection and refresh is explicit', async () => {
  let first
  getMedicineByRegistration.mockImplementation((registration) => registration === '123' ? new Promise((resolve) => { first = resolve }) : Promise.resolve(items[1]))
  render(<MedicinesPage />)
  await search()
  fireEvent.click(screen.getAllByRole('button', { name: 'Ver detalle' })[0])
  fireEvent.click(screen.getAllByRole('button', { name: 'Ver detalle' })[1])
  await screen.findByText('Información oficial CIMA/AEMPS · Registro 456')
  await act(async () => first(items[0]))
  expect(screen.queryByText('Información oficial CIMA/AEMPS · Registro 123')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar detalle' }))
  await waitFor(() => expect(getMedicineByRegistration).toHaveBeenLastCalledWith('456', { refresh: true }))
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar resultados' }))
  await waitFor(() => expect(searchMedicines).toHaveBeenLastCalledWith('Prueba', expect.any(Object), { refresh: true }))
})
