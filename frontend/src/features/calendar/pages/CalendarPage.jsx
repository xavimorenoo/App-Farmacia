import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useAuth } from '../../auth/model/AuthContext'
import { listDosesByDate } from '../../doses/api/doses'
import { DailyDoseCalendar } from '../../doses/components/DailyDoseCalendar'
import { useDoseMutation } from '../../doses/hooks/useDoseMutation'
import { offlineQuery } from '../../../shared/offline/query'
import { withOfflineDoseChanges } from '../../doses/model/offlineDoseState'
import { queryKeys } from '../../../shared/api/queryKeys'
import { toLocalDate } from '../../../shared/utils/dateTime'

export function CalendarPage() {
  const [params] = useSearchParams()
  const { user } = useAuth()
  const [selectedDate, setSelectedDate] = useState(params.get('date') || toLocalDate(new Date(), user.timezone))
  const queryClient = useQueryClient()
  const doses = useQuery({
    queryKey: queryKeys.doses(user.id, selectedDate),
    networkMode: 'always',
    refetchInterval: 30000,
    queryFn: async () => {
      const result = await offlineQuery(user.id, `doses:${selectedDate}`, () => listDosesByDate(selectedDate), (data) => withOfflineDoseChanges(user.id, data))
      return result.data
    },
  })
  const mutation = useDoseMutation({
    userId: user.id,
    onUpdated: (updated) => {
      queryClient.setQueryData(queryKeys.doses(user.id, selectedDate), (current = []) => {
        const next = current.map((dose) => dose.id === updated.id ? { ...dose, ...updated } : dose)
        return next
      })
    },
  })
  const action = (name) => (dose, notes) => mutation.mutate({ action: name, dose, notes })

  return (
    <div className="page-stack">
      <header className="page-title-row"><div><h1>Calendario</h1><p>Tomas ordenadas por fecha y hora · {user.timezone || 'Zona del dispositivo'}</p></div></header>
      {doses.isError && <div className="inline-alert inline-alert-error">{doses.error.message}</div>}
      {mutation.isError && <div className="inline-alert inline-alert-error" role="alert">{mutation.error.message}</div>}
      {doses.isLoading ? <section className="page-state"><span className="spinner" /><p>Cargando calendario...</p></section> : <DailyDoseCalendar selectedDate={selectedDate} doses={doses.data || []} timeZone={user.timezone} busy={mutation.isPending} onDateChange={setSelectedDate} onTaken={action('taken')} onSkipped={action('skipped')} onPending={action('pending')} />}
    </div>
  )
}
