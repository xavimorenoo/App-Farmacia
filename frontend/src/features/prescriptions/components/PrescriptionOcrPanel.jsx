import { useEffect, useRef, useState } from 'react'
import { ScanLine, Upload } from 'lucide-react'

import { confirmPrescriptionDraft, createManualPrescriptionDraft, uploadPrescriptionForOcr } from '../api/recetas'
import { emptyPrescriptionItem, normalizePrescriptionItems, prescriptionReviewError, sanitizePrescriptionItems } from '../model/prescriptionDraft'
import { PrescriptionCamera } from './PrescriptionCamera'
import { PrescriptionReview } from './PrescriptionReview'

export function PrescriptionOcrPanel({ onCreateTreatmentFromOcr }) {
  const [draft, setDraft] = useState(null)
  const [items, setItems] = useState(() => [emptyPrescriptionItem()])
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(null)
  const [reviewConfirmed, setReviewConfirmed] = useState(false)
  const [rotationDegrees, setRotationDegrees] = useState(0)
  const operation = useRef(0)
  const controller = useRef(null)
  const busy = status === 'loading' || status === 'saving'
  useEffect(() => () => { operation.current += 1; controller.current?.abort() }, [])

  function begin() {
    const revision = ++operation.current
    controller.current?.abort()
    controller.current = new AbortController()
    setDraft(null)
    setItems([emptyPrescriptionItem()])
    setReviewConfirmed(false)
    setSaved(null)
    setError('')
    setStatus('loading')
    return revision
  }

  async function processFile(file, sourceType) {
    if (busy) return
    if (file.size > 10 * 1024 * 1024) { showError('La receta no puede superar 10 MB.'); return }
    const revision = begin()
    try {
      const nextDraft = await uploadPrescriptionForOcr(file, sourceType, { signal: controller.current.signal, rotationDegrees })
      if (revision !== operation.current) return
      setDraft(nextDraft)
      setItems(normalizePrescriptionItems(nextDraft.items))
      setStatus('review')
    } catch (nextError) {
      if (revision !== operation.current || nextError.name === 'AbortError') return
      showError(nextError.message)
    }
  }

  async function startManualEntry() {
    if (busy) return
    const revision = begin()
    try {
      const emptyItem = emptyPrescriptionItem()
      const nextDraft = await createManualPrescriptionDraft([emptyItem], { signal: controller.current.signal })
      if (revision !== operation.current) return
      setDraft(nextDraft)
      setItems([emptyItem])
      setStatus('review')
    } catch (nextError) {
      if (revision !== operation.current || nextError.name === 'AbortError') return
      showError(nextError.message)
    }
  }

  async function confirmReview() {
    if (!draft || busy || saved) return
    const validation = prescriptionReviewError(items, reviewConfirmed)
    if (validation) { setError(validation); return }
    const revision = ++operation.current
    setStatus('saving')
    setError('')
    try {
      const response = await confirmPrescriptionDraft(draft.draft_id, sanitizePrescriptionItems(items))
      if (revision !== operation.current) return
      setSaved(response)
      setItems(normalizePrescriptionItems(response.items))
      setDraft((current) => ({ ...current, ocr_text: '' }))
      setStatus('saved')
    } catch (nextError) {
      if (revision !== operation.current) return
      setError(nextError.message)
      setStatus('review')
    }
  }

  function showError(message) {
    setDraft(null)
    setReviewConfirmed(false)
    setSaved(null)
    setError(message)
    setStatus('error')
  }

  return (
    <section className="ocr-panel" aria-labelledby="ocr-title">
      <div className="ocr-upload">
        <ScanLine aria-hidden="true" /><h2 id="ocr-title">Añadir receta</h2><p>Foto, PDF o datos introducidos manualmente</p>
        <label className="ocr-rotation">Giro del documento<select value={rotationDegrees} disabled={busy} onChange={(event) => setRotationDegrees(Number(event.target.value))}><option value="0">Sin giro adicional</option><option value="90">90 grados horario</option><option value="180">180 grados</option><option value="270">90 grados antihorario</option></select></label>
        <div className="ocr-upload-actions">
          <PrescriptionCamera disabled={busy} onCapture={(file) => processFile(file, 'camera')} onManualEntry={startManualEntry}>
            <label className="upload-action" aria-disabled={busy}><Upload aria-hidden="true" />Subir foto o PDF<input disabled={busy} type="file" accept="image/jpeg,image/png,image/webp,image/tiff,image/bmp,application/pdf" onChange={(event) => { const file = event.target.files?.[0]; if (file) processFile(file, file.type === 'application/pdf' ? 'pdf' : 'image'); event.target.value = '' }} /></label>
          </PrescriptionCamera>
        </div>
      </div>

      {status === 'loading' && <div className="state-panel" role="status"><span className="spinner" /><h3>Preparando borrador</h3></div>}
      {status === 'error' && <div className="state-panel state-panel-error" role="alert"><h3>No se pudo procesar la receta</h3><p>{error}</p></div>}
      {draft?.warnings?.length > 0 && <div className="state-panel"><h3>Revisión recomendada</h3>{draft.warnings.map((warning) => <p key={warning}>{warning}</p>)}</div>}
      {error && status !== 'error' && <div className="inline-alert inline-alert-error" role="alert">{error}</div>}
      {(status === 'review' || status === 'saving' || status === 'saved') && draft && (
        <PrescriptionReview
          draft={draft}
          items={items}
          status={status}
          saved={saved}
          reviewConfirmed={reviewConfirmed}
          onReviewConfirmed={setReviewConfirmed}
          onItemChange={(index, field, value) => { setReviewConfirmed(false); setItems((current) => current.map((item, position) => position === index ? { ...item, [field]: value } : item)) }}
          onAddItem={() => { setReviewConfirmed(false); setItems((current) => [...current, emptyPrescriptionItem()]) }}
          onRemoveItem={(index) => { setReviewConfirmed(false); setItems((current) => current.filter((_, position) => position !== index)) }}
          onConfirm={confirmReview}
          onCreateTreatment={(item) => onCreateTreatmentFromOcr(item, { sourceType: draft.source_type, draftId: saved.draft_id })}
        />
      )}
    </section>
  )
}
