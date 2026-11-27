import { BellRing, Download, KeyRound, MonitorSmartphone, RefreshCw, Wifi, WifiOff } from 'lucide-react'
import { useEffect, useState } from 'react'

import { usePwaInstall } from '../../../shared/pwa/install'
import { regenerateRecoveryCodes } from '../../auth/api/auth'
import { useAuth } from '../../auth/model/AuthContext'
import { NotificationPreferences } from '../../notifications/components/NotificationPreferences'
import { PrivacySettings } from '../../privacy/components/PrivacySettings'
import { useOnlineStatus } from '../../../shared/hooks/useOnlineStatus'
import { formatDateTime } from '../../../shared/utils/dateTime'

export function SettingsPage() {
  const { user } = useAuth()
  const pwa = usePwaInstall()
  const online = useOnlineStatus()
  const [codes, setCodes] = useState([])
  const [error, setError] = useState('')
  const [password, setPassword] = useState('')
  const [regenerating, setRegenerating] = useState(false)
  const [lastSync, setLastSync] = useState(() => window.localStorage.getItem('app-medica-last-sync'))

  useEffect(() => {
    const update = (event) => setLastSync(event.detail || window.localStorage.getItem('app-medica-last-sync'))
    window.addEventListener('app-medica-sync', update)
    return () => window.removeEventListener('app-medica-sync', update)
  }, [])

  async function regenerate(event) {
    event.preventDefault()
    if (!window.confirm('Los códigos anteriores dejarán de funcionar. ¿Continuar?')) return
    setRegenerating(true); setError(''); setCodes([])
    try {
      const result = await regenerateRecoveryCodes(password)
      setCodes(result.recovery_codes)
      setPassword('')
    } catch (nextError) {
      setError(nextError.message)
    } finally {
      setRegenerating(false)
    }
  }

  return (
    <div className="page-stack settings-page">
      <header className="page-title-row"><div><h1>Preferencias</h1><p>Cuenta, recordatorios y privacidad</p></div></header>
        <section className="section-panel profile-settings">
          <div className="panel-heading"><h2>Cuenta</h2></div>
          <dl><div><dt>Nombre visible</dt><dd>{user.display_name}</dd></div><div><dt>Correo</dt><dd>{user.email}</dd></div><div><dt>Zona horaria</dt><dd>{user.timezone}</dd></div><div><dt>Rol</dt><dd>{user.role === 'admin' ? 'Administrador' : 'Usuario'}</dd></div></dl>
        </section>
      <NotificationPreferences userId={user.id} />
      <section className="section-panel device-status-panel">
        <div className="panel-heading"><h2>Aplicación y conexión</h2></div>
        <div className="device-status-grid">
          <StatusItem icon={online ? Wifi : WifiOff} label="Conexión" value={online ? 'Con conexión' : 'Sin conexión'} tone={online ? 'ok' : 'warning'} />
          <StatusItem icon={RefreshCw} label="Última sincronización" value={lastSync ? formatDateTime(lastSync) : 'Todavía no sincronizado'} />
          <StatusItem icon={MonitorSmartphone} label="Instalación" value={pwa.standalone ? 'PWA instalada' : pwa.available ? 'Lista para instalar' : 'Depende del navegador'} />
          <StatusItem icon={BellRing} label="Web Push" value={pushCompatibility()} />
        </div>
        {pwa.available && <button className="button button-primary" type="button" onClick={pwa.install}><Download />Instalar App Médica</button>}
      </section>
      <PrivacySettings />
      <section className="section-panel recovery-settings">
        <div className="panel-heading"><h2>Recuperación de cuenta</h2></div>
        <p>Los códigos se muestran una sola vez. Guárdalos en un lugar seguro.</p>
        {error && <div className="inline-alert inline-alert-error">{error}</div>}
        <form className="account-security-form" onSubmit={regenerate}>
          <label htmlFor="recovery-password">Contraseña actual para generar códigos</label>
          <input id="recovery-password" type="password" autoComplete="current-password" required maxLength={256} value={password} onChange={(event) => setPassword(event.target.value)} disabled={regenerating} />
          <button className="button button-outline" type="submit" disabled={regenerating}><KeyRound />{regenerating ? 'Generando…' : 'Generar nuevos códigos'}</button>
        </form>
        {codes.length > 0 && <div className="recovery-code-grid">{codes.map((code) => <code key={code}>{code}</code>)}</div>}
      </section>
    </div>
  )
}

function StatusItem({ icon: Icon, label, value, tone = '' }) {
  return <div className={`device-status-item ${tone ? `device-status-${tone}` : ''}`}><Icon /><span><small>{label}</small><strong>{value}</strong></span></div>
}

function pushCompatibility() {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
    ? 'Compatible'
    : 'No compatible'
}
