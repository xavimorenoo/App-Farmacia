import { Check, Plus, Trash2 } from 'lucide-react'

export function PrescriptionReview({ draft, items, status, saved, reviewConfirmed, onReviewConfirmed, onItemChange, onAddItem, onRemoveItem, onConfirm, onCreateTreatment }) {
  const locked = status === 'saving' || status === 'saved'
  return (
    <div className={`review-layout${draft.source_type === 'manual' || status === 'saved' ? ' review-layout-manual' : ''}`}>
      {draft.source_type !== 'manual' && status !== 'saved' && <div className="ocr-text"><h3>Texto detectado</h3><pre>{draft.ocr_text || 'No se detecto texto.'}</pre></div>}
      <div className="review-form">
        <div className="results-header"><h2>Revisar antes de guardar</h2>{draft.source_type !== 'manual' && <small>Cobertura de campos {Math.round((draft.confidence ?? 0) * 100)}%</small>}</div>
        <div className="inline-alert" role="status">Revisa el medicamento, la dosis, la frecuencia, la duración y las instrucciones antes de confirmar.</div>
        {items.map((item, index) => <PrescriptionItemEditor key={`item-${index}`} item={item} index={index} locked={locked} removable={items.length > 1} onChange={onItemChange} onRemove={onRemoveItem} />)}
        <label className="checkbox-row review-consent"><input type="checkbox" checked={reviewConfirmed} disabled={locked} onChange={(event) => onReviewConfirmed(event.target.checked)} />He revisado medicamento, dosis, frecuencia, duración e instrucciones, incluidos los campos no indicados.</label>
        <div className="review-actions"><button type="button" className="secondary-action" onClick={onAddItem} disabled={locked || items.length >= 20}><Plus />Añadir medicamento</button><button type="button" className="primary-action" onClick={onConfirm} disabled={locked || !reviewConfirmed} aria-busy={status === 'saving'}><Check />{status === 'saved' ? 'Receta confirmada' : status === 'saving' ? 'Guardando...' : 'Confirmar y guardar'}</button></div>
        {saved && <div className="state-panel state-panel-success" role="status"><h3>Receta guardada tras revisión manual</h3><div className="review-actions">{saved.items.map((item, index) => <button type="button" className="secondary-action" key={`${item.nombre_medicamento}-${index}`} onClick={() => onCreateTreatment(item)}>Crear tratamiento con medicamento {index + 1}</button>)}</div></div>}
      </div>
    </div>
  )
}

function PrescriptionItemEditor({ item, index, removable, locked, onChange, onRemove }) {
  return (
    <fieldset className="prescription-item" disabled={locked}>
      <legend>Medicamento {index + 1}</legend>
      <label>Nombre del medicamento<input maxLength={300} value={item.nombre_medicamento ?? ''} onChange={(event) => onChange(index, 'nombre_medicamento', event.target.value)} /></label>
      <label>Dosis<input maxLength={300} value={item.dosis ?? ''} onChange={(event) => onChange(index, 'dosis', event.target.value)} /></label>
      <label>Frecuencia<input maxLength={300} placeholder="No indicada" value={item.frecuencia ?? ''} onChange={(event) => onChange(index, 'frecuencia', event.target.value)} /></label>
      <label>Duración<input maxLength={300} placeholder="No indicada" value={item.duracion ?? ''} onChange={(event) => onChange(index, 'duracion', event.target.value)} /></label>
      <label>Instrucciones<textarea maxLength={5000} placeholder="No indicadas" value={item.instrucciones ?? ''} onChange={(event) => onChange(index, 'instrucciones', event.target.value)} /></label>
      {removable && <button type="button" className="secondary-action" onClick={() => onRemove(index)}><Trash2 />Quitar</button>}
    </fieldset>
  )
}
