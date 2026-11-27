import { useMutation, useQueryClient } from '@tanstack/react-query'

import { createTreatment, deleteTreatment, updateTreatment } from '../api/treatments'
import { queryKeys } from '../../../shared/api/queryKeys'

export function useTreatmentMutations(userId) {
  const queryClient = useQueryClient()
  const invalidate = () => invalidateTreatmentData(queryClient, userId)
  const save = useMutation({
    mutationFn: ({ payload, treatment }) => treatment
      ? updateTreatment(treatment.id, { ...payload, expected_version: payload.expected_version ?? treatment.version })
      : createTreatment(payload),
    onSuccess: invalidate,
    onError: invalidate,
  })
  const remove = useMutation({ mutationFn: deleteTreatment, onSuccess: invalidate, onError: invalidate })
  const changeStatus = useMutation({
    mutationFn: ({ treatment, status }) => updateTreatment(treatment.id, { status, expected_version: treatment.version }),
    onSuccess: invalidate,
    onError: invalidate,
  })
  return { save, remove, changeStatus }
}

function invalidateTreatmentData(queryClient, userId) {
  queryClient.invalidateQueries({ queryKey: queryKeys.treatments(userId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.todayRoot(userId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.dosesRoot(userId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.upcoming(userId) })
}
