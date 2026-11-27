import { useQuery } from '@tanstack/react-query'
import { Plus, ScanLine } from 'lucide-react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'

import { listTreatments } from '../api/treatments'
import { useAuth } from '../../auth/model/AuthContext'
import { TreatmentForm } from '../components/TreatmentForm'
import { TreatmentList } from '../components/TreatmentList'
import { useTreatmentMutations } from '../hooks/useTreatmentMutations'
import { offlineQuery } from '../../../shared/offline/query'
import { queryKeys } from '../../../shared/api/queryKeys'

export function TreatmentsPage() {
  const { user } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const editingId = params.get('editar')
  const prefill = location.state?.prefill || null
  const formOpen = params.get('nuevo') === '1' || Boolean(prefill) || Boolean(editingId)
  const treatments = useQuery({
    queryKey: queryKeys.treatments(user.id),
    networkMode: 'always',
    refetchInterval: 30000,
    queryFn: async () => {
      return (await offlineQuery(user.id, 'treatments', listTreatments)).data
    },
  })
  const editing = treatments.data?.find((treatment) => treatment.id === editingId) || null
  const mutations = useTreatmentMutations(user.id)

  function closeEditor() {
    navigate('/tratamientos', { replace: true, state: null })
  }

  async function remove(treatment) {
    if (!window.confirm('Se eliminará el tratamiento y todas sus dosis. ¿Continuar?')) return
    mutations.remove.mutate(treatment)
  }

  async function statusChange(treatment, status) {
    mutations.changeStatus.mutate({ treatment, status })
  }

  function edit(treatment) {
    navigate(`/tratamientos?editar=${encodeURIComponent(treatment.id)}`, { state: null })
  }

  return (
    <div className={`page-stack${formOpen ? ' treatment-form-page' : ''}`}>
      <header className="page-title-row">
        <div><h1>{formOpen ? editingId ? 'Editar tratamiento' : 'Nuevo tratamiento' : 'Tratamientos'}</h1><p>{formOpen ? 'Sigue la pauta indicada por tu médico o farmacéutico.' : 'Pautas introducidas o confirmadas por ti'}</p></div>
        {!formOpen && <div className="page-header-actions">
          <Link className="button button-primary" to="/tratamientos?nuevo=1" state={null}><Plus aria-hidden="true" />Nuevo tratamiento</Link>
          <Link className="button" to="/recetas"><ScanLine aria-hidden="true" />Escanear receta</Link>
        </div>}
      </header>

      {formOpen && (
        <section className="section-panel treatment-editor">
          {editingId && !editing ? <>
            {treatments.isLoading ? <div className="page-state compact" role="status"><span className="spinner" /><p>Cargando tratamiento...</p></div> : <div className="inline-alert inline-alert-error" role="alert">{treatments.isError ? treatments.error.message : 'El tratamiento no está disponible.'}</div>}
            <Link className="page-back-link" to="/tratamientos">Volver a tratamientos</Link>
          </> : <>
            {mutations.save.isError && <div className="inline-alert inline-alert-error" role="alert">{mutations.save.error.message}</div>}
            <TreatmentForm key={editing?.id || prefill?.prescription_draft_id || 'new'} defaultTimezone={user.timezone} initialValues={prefill} editingTreatment={editing} isSubmitting={mutations.save.isPending} onSubmit={(payload) => mutations.save.mutate({ payload, treatment: editing }, { onSuccess: closeEditor })} onCancel={closeEditor} />
          </>}
        </section>
      )}

      {!formOpen && <section className="section-panel" aria-label="Mis tratamientos">
        {treatments.isLoading && <div className="page-state compact"><span className="spinner" /><p>Cargando tratamientos...</p></div>}
        {treatments.isError && <div className="inline-alert inline-alert-error" role="alert">{treatments.error.message}</div>}
        {(mutations.remove.isError || mutations.changeStatus.isError) && <div className="inline-alert inline-alert-error" role="alert">{(mutations.remove.error || mutations.changeStatus.error).message}</div>}
        {treatments.data && <TreatmentList treatments={treatments.data} onEdit={edit} onDelete={remove} onStatusChange={statusChange} />}
      </section>}
    </div>
  )
}
