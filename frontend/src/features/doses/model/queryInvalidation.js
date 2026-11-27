import { queryKeys } from '../../../shared/api/queryKeys'

export function invalidateDoseData(queryClient, userId) {
  queryClient.invalidateQueries({ queryKey: queryKeys.todayRoot(userId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.dosesRoot(userId) })
  queryClient.invalidateQueries({ queryKey: queryKeys.upcoming(userId) })
}
