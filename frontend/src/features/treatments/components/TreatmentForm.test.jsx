import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'

import { getMedicineByRegistration, searchMedicines } from '../../medicines/api/medicamentos'
import { TreatmentForm } from './TreatmentForm'

vi.mock('../../medicines/api/medicamentos', () => ({
  getMedicineByRegistration: vi.fn(),
  searchMedicines: vi.fn(),
}))

test('creates a manual treatment without initial values', () => {
  const onSubmit = vi.fn()
  render(<TreatmentForm initialValues={null} editingTreatment={null} onSubmit={onSubmit} />)
  fireEvent.change(screen.getByLabelText('Nombre del medicamento'), { target: { value: 'Medicamento de prueba' } })
  fireEvent.change(screen.getByLabelText('Dosis indicada', { exact: false }), { target: { value: 'Pauta confirmada de prueba' } })
  fireEvent.click(screen.getByRole('button', { name: 'Crear tratamiento' }))
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ medicine_name: 'Medicamento de prueba', source: 'manual' }))
})

test('preserves the existing treatment when editing', () => {
  const onSubmit = vi.fn()
  render(<TreatmentForm editingTreatment={{ medicine_name: 'Tratamiento revisado', dosage_text: 'Pauta de prueba', specific_times: ['07:15'] }} onSubmit={onSubmit} />)
  expect(screen.getByLabelText('Toma 1')).toHaveValue('07:15')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ medicine_name: 'Tratamiento revisado', specific_times: ['07:15'] }))
})

test('requires an explicit CIMA match before linking the registration number', async () => {
  searchMedicines.mockResolvedValue({
    items: [
      {
        nombre: 'IBUPROFENO CINFA 600 mg COMPRIMIDOS EFG',
        nregistro: '70039',
        laboratorio: 'CINFA',
        prospecto_url: 'https://cima.aemps.es/cima/dochtml/p/70039/P_70039.html',
      },
    ],
  })
  getMedicineByRegistration.mockResolvedValue({
    nombre: 'IBUPROFENO CINFA 600 mg COMPRIMIDOS EFG',
    nregistro: '70039',
    principios_activos: 'IBUPROFENO',
    laboratorio: 'CINFA',
    estado: 'Autorizado',
    comercializado: true,
    requiere_receta: true,
    prospecto_url: 'https://cima.aemps.es/cima/dochtml/p/70039/P_70039.html',
    ficha_tecnica_url: 'https://cima.aemps.es/cima/dochtml/ft/70039/FT_70039.html',
  })
  const onSubmit = vi.fn()
  render(
    <TreatmentForm
      initialValues={{ medicine_name: 'ibuprofeno', dosage_text: '1 comprimido', source: 'ocr' }}
      onSubmit={onSubmit}
    />,
  )

  fireEvent.click(screen.getByRole('button', { name: /Buscar coincidencias/i }))
  expect(await screen.findByText('IBUPROFENO CINFA 600 mg COMPRIMIDOS EFG')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Elegir' }))

  expect(await screen.findByText('IBUPROFENO')).toBeInTheDocument()
  expect(screen.getByText('CINFA')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Ficha técnica' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Crear tratamiento' }))

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  expect(onSubmit.mock.calls[0][0]).toMatchObject({
    medicine_name: 'IBUPROFENO CINFA 600 mg COMPRIMIDOS EFG',
    nregistro: '70039',
    dosage_text: '1 comprimido',
    source: 'ocr',
  })
})

test('allows changing the number and exact times of daily doses', async () => {
  const onSubmit = vi.fn()
  render(
    <TreatmentForm
      initialValues={{ medicine_name: 'Medicamento confirmado', dosage_text: '1 comprimido' }}
      onSubmit={onSubmit}
    />,
  )

  fireEvent.click(screen.getByRole('button', { name: /Veces al día/i }))
  fireEvent.click(screen.getByRole('button', { name: 'Aumentar tomas al día' }))
  fireEvent.change(screen.getByLabelText('Toma 1'), { target: { value: '07:15' } })
  fireEvent.change(screen.getByLabelText('Toma 4'), { target: { value: '21:45' } })
  fireEvent.click(screen.getByRole('button', { name: 'Crear tratamiento' }))

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  expect(onSubmit.mock.calls[0][0]).toMatchObject({
    frequency_type: 'times_per_day',
    times_per_day: 4,
    frequency_value: null,
    specific_times: ['07:15', '14:00', '21:45', '22:00'],
  })
})

test('recipe prefill requires CIMA review and explicit schedule confirmation before creating', async () => {
  searchMedicines.mockResolvedValue({ items: [] })
  const onSubmit = vi.fn()
  render(<TreatmentForm initialValues={{ medicine_name: 'Prueba', dosage_text: 'Dato revisado', source: 'ocr', prescription_draft_id: 'confirmed-fixture' }} onSubmit={onSubmit} />)
  const create = screen.getByRole('button', { name: 'Crear tratamiento' })
  expect(create).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: /Buscar coincidencias/ }))
  await screen.findByText(/No se encontraron coincidencias/)
  fireEvent.click(screen.getByRole('checkbox', { name: /He revisado las coincidencias/ }))
  fireEvent.click(screen.getByRole('checkbox', { name: /Confirmo el medicamento/ }))
  fireEvent.click(create)
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ prescription_draft_id: 'confirmed-fixture' }))
  fireEvent.change(screen.getByLabelText('Toma 1'), { target: { value: '07:30' } })
  expect(create).toBeDisabled()
})

test('does not discard edits or replace the original version after a remote refresh', () => {
  const onSubmit = vi.fn()
  const original = { id: 'treatment', version: 1, medicine_name: 'Prueba', dosage_text: 'Dato', specific_times: ['08:00'], timezone: 'Europe/Madrid' }
  const { rerender } = render(<TreatmentForm editingTreatment={original} onSubmit={onSubmit} />)
  fireEvent.change(screen.getByLabelText('Instrucciones'), { target: { value: 'Mi edición sin guardar' } })
  const remote = { ...original, version: 2, instructions: 'Edición remota' }
  rerender(<TreatmentForm editingTreatment={remote} onSubmit={onSubmit} />)
  expect(screen.getByLabelText('Instrucciones')).toHaveValue('Mi edición sin guardar')
  expect(screen.getByRole('alert')).toHaveTextContent('cambió en otro dispositivo')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ expected_version: 1, instructions: 'Mi edición sin guardar' }))
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
  fireEvent.click(screen.getByRole('button', { name: 'Cargar versión actual' }))
  expect(screen.getByLabelText('Instrucciones')).toHaveValue('Edición remota')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
  expect(onSubmit).toHaveBeenLastCalledWith(expect.objectContaining({ expected_version: 2 }))
  confirm.mockRestore()
})

test('defaults the treatment timezone to the account and allows explicit changes', () => {
  const onSubmit = vi.fn()
  render(<TreatmentForm defaultTimezone="Atlantic/Canary" initialValues={{ medicine_name: 'Prueba', dosage_text: 'Dato' }} onSubmit={onSubmit} />)
  expect(screen.getByLabelText('Zona horaria de la pauta')).toHaveValue('Atlantic/Canary')
  fireEvent.change(screen.getByLabelText('Zona horaria de la pauta'), { target: { value: 'Europe/Madrid' } })
  fireEvent.click(screen.getByRole('button', { name: 'Crear tratamiento' }))
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ timezone: 'Europe/Madrid' }))
})
