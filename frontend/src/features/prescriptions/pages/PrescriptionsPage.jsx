import { ArrowLeft, Plus } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { PrescriptionOcrPanel } from '../components/PrescriptionOcrPanel'

export function PrescriptionsPage() {
  const navigate = useNavigate()

  function createTreatment(item, { sourceType, draftId }) {
    navigate('/tratamientos?nuevo=1', {
      state: {
        prefill: {
          medicine_name: item.nombre_medicamento || '',
          dosage_text: item.dosis || '',
          instructions: [item.frecuencia, item.duracion, item.instrucciones].filter(Boolean).join(' - '),
          source: sourceType === 'manual' ? 'manual' : 'ocr',
          prescription_draft_id: draftId,
          start_date: '',
          end_date: '',
          specific_times: [''],
          reminder_enabled: false,
        },
      },
    })
  }

  return (
    <div className="page-stack">
      <Link className="page-back-link" to="/tratamientos"><ArrowLeft size={20} aria-hidden="true" />Volver a tratamientos</Link>
      <header className="page-title-row">
        <div><h1>Recetas</h1><p>Revisa todos los campos antes de confirmar.</p></div>
        <Link className="button" to="/tratamientos?nuevo=1" state={null}><Plus aria-hidden="true" />Nuevo tratamiento manual</Link>
      </header>
      <PrescriptionOcrPanel onCreateTreatmentFromOcr={createTreatment} />
    </div>
  )
}
