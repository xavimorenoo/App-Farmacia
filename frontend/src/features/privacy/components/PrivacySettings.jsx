import { DatabaseZap, FileX2, MessageSquareOff, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'

import { createDeletionRequest, deleteAccount, getDeletionRequest, getPrivacyPreferences } from '../api/privacy'
import { useAuth } from '../../auth/model/AuthContext'


export function PrivacySettings() {
  const { logout } = useAuth()
  const [preferences, setPreferences] = useState(null)
  const [request, setRequest] = useState(null)
  const [status, setStatus] = useState('loading')
  const [error, setError] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([getPrivacyPreferences(), getDeletionRequest()])
      .then(([nextPreferences, nextRequest]) => {
        if (!active) return
        setPreferences(nextPreferences)
        setRequest(nextRequest)
        setStatus('ready')
      })
      .catch((nextError) => {
        if (!active) return
        setError(nextError.message)
        setStatus('error')
      })
    return () => { active = false }
  }, [])

  async function requestDeletion() {
    if (!window.confirm('Se registrará una solicitud para borrar tu cuenta y datos médicos. ¿Continuar?')) return
    setError('')
    try {
      setRequest(await createDeletionRequest())
    } catch (nextError) {
      setError(nextError.message)
    }
  }

  async function erase(event) {
    event.preventDefault()
    if (deleting) return
    setDeleting(true); setError('')
    try {
      await deleteAccount(password, confirmation)
      setPassword('')
      await logout()
    } catch (nextError) {
      setError(nextError.message)
      setDeleting(false)
    }
  }

  return (
    <section className="section-panel privacy-settings">
      <div className="panel-heading"><h2>Privacidad y borrado</h2></div>
      {error && <div className="inline-alert inline-alert-error" role="alert">{error}</div>}
      {status === 'loading' ? <div className="page-state compact"><span className="spinner" /></div> : <>
        <div className="privacy-facts">
          <div><FileX2 /><span><strong>Originales de recetas</strong><small>{preferences?.retain_prescription_originals ? 'Retenidos' : 'Se eliminan tras procesarlos'}</small></span></div>
          <div><MessageSquareOff /><span><strong>Historial del asistente</strong><small>{preferences?.retain_chat_history ? 'Retenido' : 'Solo vive durante la sesión'}</small></span></div>
        </div>
        {request?.status === 'pending' ? <div className="inline-alert deletion-pending"><DatabaseZap /><span><strong>Solicitud de borrado pendiente</strong><small>Puedes completar la eliminación aquí confirmando tu contraseña.</small></span></div> : <button className="button button-outline danger-action" type="button" onClick={requestDeletion}><DatabaseZap />Solicitar borrado de mis datos</button>}
        <div className="account-deletion">
          <h3>Eliminar mi cuenta</h3>
          <p>Se eliminarán tu cuenta, recetas, tratamientos, tomas y avisos del servidor activo. Esta acción no se puede deshacer. Las copias de seguridad tienen su propio plazo de conservación.</p>
          {!confirming ? <button className="button button-outline danger-action" type="button" onClick={() => setConfirming(true)}><Trash2 />Eliminar mi cuenta</button> :
            <form className="account-security-form" onSubmit={erase}>
              <label htmlFor="delete-password">Contraseña actual para eliminar la cuenta</label>
              <input id="delete-password" type="password" autoComplete="current-password" required maxLength={256} value={password} onChange={(event) => setPassword(event.target.value)} disabled={deleting} autoFocus />
              <label htmlFor="delete-confirmation">Escribe ELIMINAR para confirmar</label>
              <input id="delete-confirmation" type="text" autoComplete="off" required pattern="ELIMINAR" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} disabled={deleting} aria-describedby="delete-warning" />
              <p id="delete-warning">La eliminación afecta solo a tu cuenta. Se cerrará la sesión en este dispositivo.</p>
              <div className="account-security-actions">
                <button className="button button-outline" type="button" disabled={deleting} onClick={() => { setConfirming(false); setPassword(''); setConfirmation('') }}><X />Cancelar</button>
                <button className="button button-outline danger-action" type="submit" disabled={deleting || confirmation !== 'ELIMINAR'}><Trash2 />{deleting ? 'Eliminando…' : 'Eliminar definitivamente'}</button>
              </div>
            </form>}
        </div>
      </>}
    </section>
  )
}
