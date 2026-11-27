import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { useAuth } from '../features/auth/model/AuthContext'
import { AppShell, LoadingScreen } from './layout/AppShell'
import './styles.css'

const AssistantPage = lazy(() => import('../features/assistant/pages/AssistantPage').then(named('AssistantPage')))
const AuthPage = lazy(() => import('../features/auth/pages/AuthPage').then(named('AuthPage')))
const CalendarPage = lazy(() => import('../features/calendar/pages/CalendarPage').then(named('CalendarPage')))
const MedicinesPage = lazy(() => import('../features/medicines/pages/MedicinesPage').then(named('MedicinesPage')))
const MorePage = lazy(() => import('./pages/MorePage').then(named('MorePage')))
const PrescriptionsPage = lazy(() => import('../features/prescriptions/pages/PrescriptionsPage').then(named('PrescriptionsPage')))
const SettingsPage = lazy(() => import('../features/settings/pages/SettingsPage').then(named('SettingsPage')))
const TodayPage = lazy(() => import('../features/today/pages/TodayPage').then(named('TodayPage')))
const TreatmentsPage = lazy(() => import('../features/treatments/pages/TreatmentsPage').then(named('TreatmentsPage')))
const UpcomingPage = lazy(() => import('../features/doses/pages/UpcomingPage').then(named('UpcomingPage')))

export default function App() {
  return (
    <Suspense fallback={<RouteLoading />}>
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/registro" element={<AuthPage mode="register" />} />
        <Route path="/recuperar" element={<AuthPage mode="recover" />} />
        <Route element={<ProtectedApp />}>
          <Route element={<AppShell />}>
            <Route index element={<Navigate to="/hoy" replace />} />
            <Route path="/hoy" element={<TodayPage />} />
            <Route path="/medicamentos" element={<MedicinesPage />} />
            <Route path="/recetas" element={<PrescriptionsPage />} />
            <Route path="/tratamientos" element={<TreatmentsPage />} />
            <Route path="/calendario" element={<CalendarPage />} />
            <Route path="/proximas-tomas" element={<UpcomingPage />} />
            <Route path="/asistente" element={<AssistantPage />} />
            <Route path="/preferencias" element={<SettingsPage />} />
            <Route path="/mas" element={<MorePage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  )
}

function ProtectedApp() {
  const auth = useAuth()
  if (auth.status === 'loading') return <LoadingScreen />
  if (!auth.user) return <Navigate to="/login" replace />
  return <Outlet />
}

function NotFound() {
  return <section className="page-state"><h1>Página no encontrada</h1><p>La sección solicitada no existe.</p><a className="button button-primary" href="/hoy">Volver a Hoy</a></section>
}

function RouteLoading() {
  return <div className="route-loading" role="status"><span className="spinner" /><span>Cargando sección...</span></div>
}

function named(exportName) {
  return (module) => ({ default: module[exportName] })
}
