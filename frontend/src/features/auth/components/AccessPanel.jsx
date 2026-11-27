import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { Brand } from '../../../shared/ui/Brand'
import { useAuth } from '../model/AuthContext'
import { loginSchema, registerSchema } from '../model/authSchemas'
import { fieldError, PasswordInput } from './AuthFormFields'

export function AccessPanel({ mode }) {
  const auth = useAuth()
  const navigate = useNavigate()
  const [showPassword, setShowPassword] = useState(false)
  const [serverError, setServerError] = useState('')
  const [recoveryCodes, setRecoveryCodes] = useState([])
  const form = useForm({
    resolver: zodResolver(mode === 'register' ? registerSchema : loginSchema),
    defaultValues: { email: '', password: '', display_name: '', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Madrid' },
  })

  if (auth.user && !recoveryCodes.length) return <Navigate to="/hoy" replace />

  async function submit(values) {
    setServerError('')
    try {
      if (mode === 'register') {
        const result = await auth.register(values)
        setRecoveryCodes(result.recovery_codes || [])
        return
      }
      await auth.login(values)
      navigate('/hoy', { replace: true })
    } catch (error) {
      setServerError(error.message)
    }
  }

  if (recoveryCodes.length) return <RecoveryCodes codes={recoveryCodes} onContinue={() => navigate('/hoy', { replace: true })} />

  const titles = {
    login: ['Iniciar sesión', 'Tu espacio privado en App Médica'],
    register: ['Crear cuenta', 'Tu espacio privado en App Médica'],
  }
  return (
    <main className="auth-layout"><section className="auth-card"><Brand /><div className="auth-heading"><h1>{titles[mode][0]}</h1><p>{titles[mode][1]}</p></div>
      <form onSubmit={form.handleSubmit(submit)} noValidate>
        {mode === 'register' && <label>Nombre visible<input autoComplete="name" aria-invalid={Boolean(form.formState.errors.display_name)} aria-describedby={form.formState.errors.display_name ? 'error-display_name' : undefined} {...form.register('display_name')} />{fieldError(form, 'display_name')}</label>}
        <label>Correo electrónico<input type="email" inputMode="email" autoCapitalize="none" autoComplete="email" aria-invalid={Boolean(form.formState.errors.email)} aria-describedby={form.formState.errors.email ? 'error-email' : undefined} {...form.register('email')} />{fieldError(form, 'email')}</label>
        {mode === 'register' && <input type="hidden" {...form.register('timezone')} />}
        <PasswordInput form={form} field="password" label="Contraseña" show={showPassword} onToggle={() => setShowPassword((value) => !value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
        {serverError && <div className="inline-alert inline-alert-error" role="alert">{serverError}</div>}
        <button className="button button-primary button-full" disabled={form.formState.isSubmitting} type="submit">{form.formState.isSubmitting ? 'Procesando...' : titles[mode][0]}</button>
      </form>
      <div className="auth-links">{mode !== 'login' && <Link to="/login">Iniciar sesión</Link>}{mode !== 'register' && <Link to="/registro">Crear cuenta</Link>}<Link to="/recuperar">He olvidado la contraseña</Link></div>
    </section></main>
  )
}

function RecoveryCodes({ codes, onContinue }) {
  return <main className="auth-layout"><section className="auth-card recovery-card"><Brand /><h1>Guarda tus códigos de recuperación</h1><p>Son una alternativa de emergencia si no puedes acceder a tu correo. Se muestran una sola vez.</p><div className="recovery-code-grid">{codes.map((code) => <code key={code}>{code}</code>)}</div><button className="button button-primary" type="button" onClick={onContinue}>He guardado los códigos</button></section></main>
}
