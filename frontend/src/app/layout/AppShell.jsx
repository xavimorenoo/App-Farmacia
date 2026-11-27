import {
  Bell,
  Bot,
  CalendarDays,
  ClipboardList,
  Home,
  LogOut,
  MoreHorizontal,
  Pill,
  ScanLine,
  Settings,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'

import { useAuth } from '../../features/auth/model/AuthContext'
import { useForegroundNotifications } from '../../features/notifications/hooks/useForegroundNotifications'
import { useOnlineStatus } from '../../shared/hooks/useOnlineStatus'
import { Brand } from '../../shared/ui/Brand'
import { SafetyBanner } from '../../shared/ui/SafetyBanner'
import { ActionMenu } from '../../shared/ui/ActionMenu'
import { useDoseSynchronization } from '../hooks/useDoseSynchronization'
import { useServiceWorkerUpdate } from '../hooks/useServiceWorkerUpdate'
import { SyncStatus } from './SyncStatus'

const desktopNavigation = [
  ['/hoy', 'Hoy', Home],
  ['/medicamentos', 'Medicamentos', Pill],
  ['/recetas', 'Recetas', ScanLine],
  ['/tratamientos', 'Tratamientos', ClipboardList],
  ['/calendario', 'Calendario', CalendarDays],
  ['/proximas-tomas', 'Próximas tomas', Bell],
  ['/asistente', 'Asistente', Bot],
  ['/preferencias', 'Preferencias', Settings],
]

const mobileNavigation = [
  ['/hoy', 'Hoy', Home],
  ['/medicamentos', 'Medicamentos', Pill],
  ['/tratamientos', 'Tratamiento', ClipboardList],
  ['/calendario', 'Calendario', CalendarDays],
  ['/mas', 'Más', MoreHorizontal],
]

export function AppShell() {
  const { user, logout } = useAuth()
  const online = useOnlineStatus()
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const previousLocation = useRef(location.key)
  const main = useRef(null)
  const secondaryRoute = ['/proximas-tomas', '/asistente', '/preferencias'].includes(location.pathname)
  const prescriptionRoute = location.pathname === '/recetas'
  const sync = useDoseSynchronization({ online, userId: user?.id })
  const installUpdate = useServiceWorkerUpdate()
  useForegroundNotifications({ online, userId: user?.id })

  useEffect(() => {
    if (previousLocation.current !== location.key) main.current?.focus({ preventScroll: true })
    previousLocation.current = location.key
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' })
  }, [location.key])

  async function signOut() {
    if (sync.pendingCount && !window.confirm('Hay cambios locales sin sincronizar. Cerrar sesion los eliminara de este dispositivo. ¿Continuar?')) return
    await logout()
    queryClient.clear()
    navigate('/login', { replace: true })
  }

  return (
    <div className="app-frame">
      <a className="sr-only skip-link" href="#main-content">Saltar al contenido</a>
      <header className="app-topbar">
        <NavLink to="/hoy" className="brand-link" aria-label="Ir a Hoy"><Brand /></NavLink>
        <nav className="desktop-nav" aria-label="Navegación principal">
          {desktopNavigation.map(([path, label], index) => (
            <NavLink key={path} to={path} className={({ isActive }) => `nav-item${isActive ? ' nav-item-active' : ''}${index >= 5 ? ' nav-secondary' : ''}`}>
              <span>{label}</span>
            </NavLink>
          ))}
          <NavLink to="/mas" className={({ isActive }) => `nav-item nav-more${isActive || ['/proximas-tomas', '/asistente', '/preferencias'].includes(location.pathname) ? ' nav-item-active' : ''}`}>Más</NavLink>
        </nav>
        <div className="topbar-actions">
          <span className={online ? 'connection-state online' : 'connection-state offline'} title={online ? 'Con conexión' : 'Sin conexión'}>
            {online ? <Wifi size={17} /> : <WifiOff size={17} />}<span>{online ? 'Con conexión' : 'Sin conexión'}</span>
          </span>
          <NavLink className="icon-button" to="/proximas-tomas" aria-label="Ver próximas tomas"><Bell size={20} /></NavLink>
          <ActionMenu className="account-menu" triggerClassName="account-trigger" label="Menú de cuenta" trigger={initials(user?.display_name)}>
            <div className="account-profile"><strong>{user.display_name}</strong><small>{user.email}</small></div>
            <NavLink to="/preferencias"><Settings size={20} />Preferencias</NavLink>
            <button type="button" onClick={signOut}><LogOut size={20} />Cerrar sesión</button>
          </ActionMenu>
        </div>
      </header>

      <SafetyBanner />
      {installUpdate && <div className="update-banner" role="status"><span>Hay una nueva version disponible.</span><button type="button" onClick={installUpdate}>Actualizar ahora</button></div>}
      <SyncStatus sync={sync} online={online} />
      <main className="page-container" id="main-content" tabIndex={-1} ref={main}><Outlet /></main>

      <nav className="mobile-nav" aria-label="Navegacion movil">
        {mobileNavigation.map(([path, label, Icon]) => {
          const active = path === location.pathname || (path === '/mas' && secondaryRoute) || (path === '/tratamientos' && prescriptionRoute)
          return <Link key={path} to={path} aria-current={active ? 'page' : undefined} className={active ? 'mobile-nav-active' : ''}>
            <span><Icon size={20} aria-hidden="true" /></span><small>{label}</small>
          </Link>
        })}
      </nav>
    </div>
  )
}

export function LoadingScreen() {
  return <main className="loading-screen"><Brand /><span className="spinner" /><p>Preparando tu espacio privado...</p></main>
}

function initials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'AM'
}
