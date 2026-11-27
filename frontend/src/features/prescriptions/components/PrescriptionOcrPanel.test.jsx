import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { PrescriptionOcrPanel } from './PrescriptionOcrPanel'
import { confirmPrescriptionDraft, createManualPrescriptionDraft, uploadPrescriptionForOcr } from '../api/recetas'

vi.mock('../api/recetas', () => ({ confirmPrescriptionDraft: vi.fn(), createManualPrescriptionDraft: vi.fn(), uploadPrescriptionForOcr: vi.fn() }))
const draft = { draft_id: 'fixture', source_type: 'manual', ocr_text: '', confidence: 0, items: [{ nombre_medicamento: '', dosis: '', confidence: 0 }], warnings: [] }
beforeEach(() => {
  vi.clearAllMocks()
  createManualPrescriptionDraft.mockResolvedValue(structuredClone(draft))
  confirmPrescriptionDraft.mockImplementation(async (id, items) => ({ draft_id: id, scan_id: id, items, manual_review_status: 'confirmed' }))
})

async function manual() {
  fireEvent.click(screen.getByRole('button', { name: 'Introducir manualmente' }))
  await screen.findByText('Revisar antes de guardar')
  fireEvent.change(screen.getByLabelText('Nombre del medicamento'), { target: { value: 'Prueba' } })
  fireEvent.change(screen.getByLabelText('Dosis', { exact: true }), { target: { value: 'Dato confirmado' } })
}

test('requires explicit review, locks confirmed fields and forwards only saved values', async () => {
  const onCreate = vi.fn()
  render(<PrescriptionOcrPanel onCreateTreatmentFromOcr={onCreate} />)
  await manual()
  expect(screen.getByRole('button', { name: 'Confirmar y guardar' })).toBeDisabled()
  expect(confirmPrescriptionDraft).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('checkbox', { name: /He revisado medicamento/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar y guardar' }))
  await screen.findByText('Receta guardada tras revisión manual')
  expect(screen.getByLabelText('Nombre del medicamento')).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Crear tratamiento con medicamento 1' }))
  expect(onCreate).toHaveBeenCalledWith(expect.objectContaining({ nombre_medicamento: 'Prueba', confidence: 0 }), { draftId: 'fixture', sourceType: 'manual' })
  fireEvent.click(screen.getByRole('button', { name: 'Introducir manualmente' }))
  await waitFor(() => expect(screen.queryByText('Receta guardada tras revisión manual')).not.toBeInTheDocument())
  expect(screen.queryByRole('button', { name: 'Crear tratamiento con medicamento 1' })).not.toBeInTheDocument()
  expect(screen.getByLabelText('Nombre del medicamento')).toHaveValue('')
})

test('resetting any reviewed field resets approval and displays server errors', async () => {
  render(<PrescriptionOcrPanel onCreateTreatmentFromOcr={vi.fn()} />)
  await manual()
  const consent = screen.getByRole('checkbox', { name: /He revisado medicamento/ })
  fireEvent.click(consent)
  fireEvent.change(screen.getByLabelText('Duración'), { target: { value: 'Dato revisado' } })
  expect(consent).not.toBeChecked()
  fireEvent.click(consent)
  confirmPrescriptionDraft.mockRejectedValueOnce(new Error('El borrador ha caducado.'))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar y guardar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('caducado')
  expect(screen.queryByRole('button', { name: 'Crear tratamiento con medicamento 1' })).not.toBeInTheDocument()
})

test('shows low coverage and multiple medicines without treating the metric as OCR accuracy', async () => {
  uploadPrescriptionForOcr.mockResolvedValue({ ...draft, source_type: 'image', ocr_text: 'Fármaco: Ácido fólico', confidence: 0.2, warnings: ['Cobertura baja'], items: [{ nombre_medicamento: 'Ácido fólico', confidence: 0.2 }, { nombre_medicamento: 'Otra prueba', confidence: 0.2 }] })
  const { container } = render(<PrescriptionOcrPanel onCreateTreatmentFromOcr={vi.fn()} />)
  fireEvent.change(container.querySelector('input[type=file]'), { target: { files: [new File(['fixture'], 'fixture.png', { type: 'image/png' })] } })
  await screen.findByText('Cobertura de campos 20%')
  expect(screen.getByText('Cobertura baja')).toBeInTheDocument()
  expect(screen.getAllByLabelText('Nombre del medicamento')).toHaveLength(2)
  expect(screen.getAllByLabelText('Dosis', { exact: true })[0]).toHaveValue('')
})

test('discards raw OCR text from the review after confirmation', async () => {
  uploadPrescriptionForOcr.mockResolvedValue({ ...draft, source_type: 'image', ocr_text: 'PACIENTE FICTICIO NO CONSERVAR', items: [{ nombre_medicamento: 'Prueba', dosis: 'Dato confirmado', confidence: 0.4 }] })
  const { container } = render(<PrescriptionOcrPanel onCreateTreatmentFromOcr={vi.fn()} />)
  fireEvent.change(container.querySelector('input[type=file]'), { target: { files: [new File(['fixture'], 'fixture.png', { type: 'image/png' })] } })
  await screen.findByText('PACIENTE FICTICIO NO CONSERVAR')
  fireEvent.click(screen.getByRole('checkbox', { name: /He revisado medicamento/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar y guardar' }))
  await screen.findByText('Receta guardada tras revisión manual')
  expect(screen.queryByText('PACIENTE FICTICIO NO CONSERVAR')).not.toBeInTheDocument()
})

test('a camera permission error preserves an existing manual draft and its review', async () => {
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError')) } })
  render(<PrescriptionOcrPanel onCreateTreatmentFromOcr={vi.fn()} />)
  await manual()
  fireEvent.click(screen.getByRole('checkbox', { name: /He revisado medicamento/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Permiso de cámara bloqueado')
  expect(screen.getByLabelText('Nombre del medicamento')).toHaveValue('Prueba')
  expect(screen.getByRole('checkbox', { name: /He revisado medicamento/ })).toBeChecked()
  expect(screen.getByRole('button', { name: 'Confirmar y guardar' })).toBeEnabled()
})
