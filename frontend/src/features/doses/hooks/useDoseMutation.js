import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

import { mutateDoseOfflineAware } from '../api/doses'
import { invalidateDoseData } from '../model/queryInvalidation'
import { captureOfflineSession, isOfflineSessionCurrent } from '../../../shared/offline/store'

export function useDoseMutation({ userId, onUpdated }) {
  const queryClient = useQueryClient()
  const mounted = useRef(true)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  return useMutation({
    networkMode: 'always',
    onMutate: () => captureOfflineSession(userId).catch(() => null),
    mutationFn: ({ action, dose, notes }) => notes === undefined
      ? mutateDoseOfflineAware(userId, action, dose)
      : mutateDoseOfflineAware(userId, action, dose, notes),
    onSuccess: async (updated, variables, session) => {
      if (session && !await isOfflineSessionCurrent(session)) return
      if (!mounted.current && !session) return
      if (mounted.current) onUpdated?.(updated, variables)
      invalidateDoseData(queryClient, userId)
    },
    onError: () => invalidateDoseData(queryClient, userId),
  })
}
