import { z } from 'zod'

const emailField = z.string().trim().email('Escribe un correo electrónico válido.')
const passwordField = z.string().min(10, 'La contraseña debe tener al menos 10 caracteres.')

export const loginSchema = z.object({ email: emailField, password: passwordField })
export const registerSchema = loginSchema.extend({
  display_name: z.string().trim().min(2, 'Escribe tu nombre visible.'),
  timezone: z.string().min(3),
})
export const resetRequestSchema = z.object({ email: emailField })
export const resetConfirmSchema = z.object({
  email: emailField,
  code: z.string().trim().regex(/^\d{6}$/, 'Escribe el código de 6 cifras.'),
  new_password: passwordField,
})
export const backupRecoverySchema = z.object({
  email: emailField,
  recovery_code: z.string().trim().min(7, 'Escribe uno de tus códigos de recuperación.'),
  new_password: passwordField,
})
