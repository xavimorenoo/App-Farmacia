import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { loginAccount, logoutAccount, registerAccount, restoreSession } from '../api/auth'
import { setAccessToken, wasLastRefreshUnavailable } from '../../../shared/api/client'
import { cacheOfflineUser, clearOfflineData, LAST_USER_KEY, readOfflineUser } from '../../../shared/offline/store'
import { queryKeys } from '../../../shared/api/queryKeys'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState('loading')
  const operation = useRef(0)
  const storageUserDuringRestore = useRef(undefined)

  useEffect(() => {
    const expired = () => {
      operation.current += 1
      setAccessToken(null)
      setUser(null)
      queryClient.cancelQueries()
      queryClient.clear()
      clearOfflineData().catch(() => null)
      setStatus('ready')
    }
    window.addEventListener('app-medica-session-expired', expired)
    return () => window.removeEventListener('app-medica-session-expired', expired)
  }, [queryClient])

  useEffect(() => {
    let active = true
    const revision = ++operation.current
    restoreSession()
      .then(async (payload) => {
        if (!active || operation.current !== revision) return
        let restoredUser = payload?.user ?? null
        if (restoredUser && storageUserDuringRestore.current !== undefined && storageUserDuringRestore.current !== restoredUser.id) {
          setAccessToken(null)
          setUser(null)
          return
        }
        if (restoredUser) {
          const cachedUser = await readOfflineUser().catch(() => null)
          if (cachedUser?.id && cachedUser.id !== restoredUser.id) {
            queryClient.removeQueries({ queryKey: queryKeys.user(cachedUser.id) })
            await clearOfflineData()
          }
          if (!active || operation.current !== revision) return
          if (storageUserDuringRestore.current !== undefined && storageUserDuringRestore.current !== restoredUser.id) return
          await rememberUser(restoredUser)
        }
        else if (wasLastRefreshUnavailable() || !navigator.onLine) restoredUser = await readOfflineUser()
        if (active && operation.current === revision) setUser(restoredUser)
      })
      .catch(() => {
        if (active) setUser(null)
      })
      .finally(() => {
        if (active) setStatus('ready')
      })
    return () => {
      active = false
    }
  }, [queryClient])

  useEffect(() => {
    const changed = (event) => {
      if (event.key !== LAST_USER_KEY || event.newValue === user?.id) return
      if (status === 'loading' && event.newValue !== null) {
        storageUserDuringRestore.current = event.newValue
        return
      }
      operation.current += 1
      setAccessToken(null)
      queryClient.cancelQueries()
      queryClient.clear()
      setUser(null)
      setStatus('ready')
    }
    window.addEventListener('storage', changed)
    return () => window.removeEventListener('storage', changed)
  }, [queryClient, status, user?.id])

  const activateUser = useCallback(async (nextUser) => {
    const revision = ++operation.current
    const previousUser = user || await readOfflineUser().catch(() => null)
    if (previousUser?.id && previousUser.id !== nextUser.id) {
      queryClient.removeQueries({ queryKey: queryKeys.user(previousUser.id) })
      await clearOfflineData()
    }
    await rememberUser(nextUser)
    if (operation.current === revision) setUser(nextUser)
  }, [queryClient, user])

  const value = useMemo(
    () => ({
      user,
      status,
      async login(payload) {
        const result = await loginAccount(payload)
        await activateUser(result.user)
        return result
      },
      async register(payload) {
        const result = await registerAccount(payload)
        await activateUser(result.user)
        return result
      },
      async logout() {
        const userId = user?.id
        operation.current += 1
        setUser(null)
        queryClient.cancelQueries()
        if (userId) queryClient.removeQueries({ queryKey: queryKeys.user(userId) })
        const clearing = clearOfflineData().catch(() => null)
        const remote = logoutAccount()
        setAccessToken(null)
        try {
          await remote
        } finally {
          await clearing
        }
      },
    }),
    [activateUser, queryClient, status, user],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return context
}

async function rememberUser(user) {
  try {
    await cacheOfflineUser(user)
  } catch {
    // La sesion online sigue siendo valida aunque el navegador no permita IndexedDB cifrada.
  }
}
