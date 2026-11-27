import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock3 } from 'lucide-react'

import { listUpcomingDoses } from '../api/doses'
import { useAuth } from '../../auth/model/AuthContext'
import { DoseCard } from '../components/DoseCard'
import { useDoseMutation } from '../hooks/useDoseMutation'
import { offlineQuery } from '../../../shared/offline/query'
import { withOfflineDoseChanges } from '../model/offlineDoseState'
import { queryKeys } from '../../../shared/api/queryKeys'

export function UpcomingPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const doses = useQuery({
    queryKey: queryKeys.upcoming(user.id),
    networkMode: 'always',
    refetchInterval: 30000,
    queryFn: async () => {
      const result = await offlineQuery(user.id, 'upcoming', () => listUpcomingDoses(30), (data) => withOfflineDoseChanges(user.id, data, 'upcoming'))
      return result.data
    },
  })
  const mutation = useDoseMutation({
    userId: user.id,
    onUpdated: (updated) => {
      queryClient.setQueryData(queryKeys.upcoming(user.id), (current = []) => {
        const next = updated.status === 'pending'
          ? current.map((dose) => dose.id === updated.id ? { ...dose, ...updated } : dose)
          : current.filter((dose) => dose.id !== updated.id)
        return next
      })
    },
  })
  const action = (name) => (dose, notes) => mutation.mutate({ action: name, dose, notes })

  return (
    <div className="page-stack">
      <header className="page-title-row"><div><h1>Próximas tomas</h1><p>Dosis pendientes según la pauta confirmada · {user.timezone || 'Zona del dispositivo'}</p></div></header>
      <section className="section-panel">
        {doses.isLoading && <div className="page-state compact"><span className="spinner" /><p>Cargando próximas tomas...</p></div>}
        {doses.isError && <div className="inline-alert inline-alert-error">{doses.error.message}</div>}
        {mutation.isError && <div className="inline-alert inline-alert-error" role="alert">{mutation.error.message}</div>}
        {doses.data?.length === 0 && <div className="empty-inline"><Clock3 /><div><strong>No hay tomas pendientes</strong><p>Las próximas dosis aparecerán al crear un tratamiento activo.</p></div></div>}
        <div className="dose-timeline upcoming-timeline">{doses.data?.map((dose) => <DoseCard key={dose.id} dose={dose} showDate timeZone={user.timezone} busy={mutation.isPending} onTaken={action('taken')} onSkipped={action('skipped')} onPending={action('pending')} />)}</div>
      </section>
    </div>
  )
}
