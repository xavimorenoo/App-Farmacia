import { Eye, EyeOff } from 'lucide-react'

export function PasswordInput({ form, field, label, show, onToggle, autoComplete }) {
  return (
    <label>{label}<span className="password-field"><input type={show ? 'text' : 'password'} autoComplete={autoComplete} aria-invalid={Boolean(form.formState.errors[field])} aria-describedby={form.formState.errors[field] ? `error-${field}` : undefined} {...form.register(field)} /><button type="button" onClick={onToggle} aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'} title={show ? 'Ocultar contraseña' : 'Mostrar contraseña'} aria-pressed={show}>{show ? <EyeOff size={18} /> : <Eye size={18} />}</button></span>{fieldError(form, field)}</label>
  )
}

export function fieldError(form, field) {
  const error = form.formState.errors[field]
  return error ? <small id={`error-${field}`} className="field-error" role="alert">{error.message}</small> : null
}
