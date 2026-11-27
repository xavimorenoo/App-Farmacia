import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { Brand } from '../../../shared/ui/Brand'
import { confirmPasswordReset, recoverWithBackupCode, requestPasswordReset } from '../api/auth'
import { useAuth } from '../model/AuthContext'
import { backupRecoverySchema, resetConfirmSchema, resetRequestSchema } from '../model/authSchemas'
import { fieldError, PasswordInput } from './AuthFormFields'

export function RecoveryFlow() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [step, setStep] = useState('request')
  const [email, setEmail] = useState('')
  const [notice, setNotice] = useState('')
  if (auth.user) return <Navigate to="/hoy" replace />

  return (
    <main className="auth-layout"><section className="auth-card"><Brand /><div className="auth-heading"><h1>Recuperar acceso</h1><p>{step === 'backup' ? 'Usa un código de emergencia guardado.' : 'Recibe un código temporal en tu correo.'}</p></div>
      {notice && <div className="inline-alert inline-alert-success" role="status">{notice}</div>}
      {step === 'request' && <ResetRequestForm onRequested={(value, message) => { setEmail(value); setNotice(message); setStep('confirm') }} />}
      {step === 'confirm' && <ResetConfirmForm email={email} onCompleted={() => navigate('/login', { replace: true, state: { recovered: true } })} onBack={() => { setNotice(''); setStep('request') }} />}
      {step === 'backup' && <BackupRecoveryForm email={email} onCompleted={() => navigate('/login', { replace: true, state: { recovered: true } })} />}
      <div className="auth-links">{step !== 'backup' && <button className="link-button" type="button" onClick={() => { setNotice(''); setStep('backup') }}>Usar código de emergencia</button>}{step === 'backup' && <button className="link-button" type="button" onClick={() => setStep('request')}>Recibir código por correo</button>}<Link to="/login">Volver a iniciar sesión</Link></div>
    </section></main>
  )
}

function ResetRequestForm({ onRequested }) {
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(resetRequestSchema), defaultValues: { email: '' } })
  async function submit(values) {
    setServerError('')
    try { const result = await requestPasswordReset(values); onRequested(values.email, result.message) } catch (error) { setServerError(error.message) }
  }
  return <form onSubmit={form.handleSubmit(submit)} noValidate><label>Correo electrónico<input type="email" inputMode="email" autoComplete="email" {...form.register('email')} />{fieldError(form, 'email')}</label>{serverError && <div className="inline-alert inline-alert-error" role="alert">{serverError}</div>}<button className="button button-primary button-full" disabled={form.formState.isSubmitting} type="submit">{form.formState.isSubmitting ? 'Enviando...' : 'Enviar código'}</button></form>
}

function ResetConfirmForm({ email, onCompleted, onBack }) {
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(resetConfirmSchema), defaultValues: { email, code: '', new_password: '' } })
  async function submit(values) {
    setServerError('')
    try { await confirmPasswordReset(values); onCompleted() } catch (error) { setServerError(error.message) }
  }
  return <form onSubmit={form.handleSubmit(submit)} noValidate><label>Correo electrónico<input type="email" readOnly {...form.register('email')} />{fieldError(form, 'email')}</label><label>Código recibido<input inputMode="numeric" autoComplete="one-time-code" maxLength={6} {...form.register('code')} />{fieldError(form, 'code')}</label><PasswordInput form={form} field="new_password" label="Nueva contraseña" show={showPassword} onToggle={() => setShowPassword((value) => !value)} autoComplete="new-password" />{serverError && <div className="inline-alert inline-alert-error" role="alert">{serverError}</div>}<button className="button button-primary button-full" disabled={form.formState.isSubmitting} type="submit">Cambiar contraseña</button><button className="button button-secondary button-full" type="button" onClick={onBack}>Enviar otro código</button></form>
}

function BackupRecoveryForm({ email, onCompleted }) {
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(backupRecoverySchema), defaultValues: { email, recovery_code: '', new_password: '' } })
  async function submit(values) {
    setServerError('')
    try { await recoverWithBackupCode(values); onCompleted() } catch (error) { setServerError(error.message) }
  }
  return <form onSubmit={form.handleSubmit(submit)} noValidate><label>Correo electrónico<input type="email" autoComplete="email" {...form.register('email')} />{fieldError(form, 'email')}</label><label>Código de emergencia<input autoCapitalize="characters" {...form.register('recovery_code')} />{fieldError(form, 'recovery_code')}</label><PasswordInput form={form} field="new_password" label="Nueva contraseña" show={showPassword} onToggle={() => setShowPassword((value) => !value)} autoComplete="new-password" />{serverError && <div className="inline-alert inline-alert-error" role="alert">{serverError}</div>}<button className="button button-primary button-full" disabled={form.formState.isSubmitting} type="submit">Cambiar contraseña</button></form>
}
