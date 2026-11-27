# ADR 0004 - Sesiones Revocables Y Borrado Confirmado

Fecha: 2026-10-19. Estado: implementado y aprobado en el checkpoint 10.

## Contexto

El JWT de acceso anterior seguia funcionando tras logout/recuperacion. La
rotacion y recuperacion realizaban commits separados. El administrador podia
elegir una contrasena ajena. El borrado solo registraba una solicitud.

## Decision

- Conservar PostgreSQL, Argon2id, JWT corto en memoria del cliente y refresh
  HttpOnly/SameSite=Strict. No introducir otro proveedor de identidad.
- Usar `refresh_sessions.id` como `sid` estable del dispositivo/sesion. Cada
  acceso comprueba usuario activo y sesion no revocada/no caducada en servidor.
  El JWT no incluye email ni rol; los privilegios se consultan en la cuenta.
- Rotar el hash del refresh mediante compare-and-swap en la misma fila y
  transaccion. El vencimiento original es absoluto, no se prolonga cada refresh.
  Una repeticion se rechaza; no se revocan otras sesiones por una carrera normal.
- `AuthRepository.atomic()` delimita el agregado de identidad: registro/codigos/
  sesion, consumo/cambio de clave/revocacion y borrado. El adapter PostgreSQL
  bloquea primero el usuario y hace un solo commit; memoria solo sirve para tests.
  Contrato en application, entidad en domain y adapters en infrastructure.
- El administrador solo puede iniciar un correo de recuperacion al titular,
  reautenticandose. No elige ni recibe la nueva clave o el codigo. Sin SMTP no
  existe una alternativa administrativa que permita suplantar al titular.
- Regenerar codigos y eliminar cuenta requiere contrasena. El borrado ademas
  exige `ELIMINAR`; el usuario sale de la sesion al confirmar la transaccion.
  No existe un parametro `user_id` de cliente que seleccione al propietario.
- Vincular altas push nuevas a `sid` y revalidarlo antes del envio. Logout elimina
  el alta de esa sesion; recuperar la cuenta revoca todas. Las altas heredadas
  sin sid se conservan, pero quedan inactivas hasta reactivacion explicita.
- Limites compartidos PostgreSQL por IP y cuenta pseudonimizadas con HMAC,
  independientes de la transaccion que falla. Origin explicito + SameSite para
  peticiones de navegador; no confiar en X-Forwarded-For del cliente.

## Consecuencias

- Hay consultas adicionales de sesion por request; disponibilidad de PostgreSQL
  es necesaria. No usar cache larga que vuelva inefectiva la revocacion.
- Tras desplegar esta version hay que iniciar sesion de nuevo y reactivar avisos.
  La migracion no borra usuarios, recetas, tratamientos, dosis ni suscripciones.
- Web Locks coordina el refresh entre pestanas cuando esta disponible. El
  servidor sigue siendo el arbitro; navegadores sin esa API pueden necesitar
  volver a iniciar sesion tras una rotacion concurrente.
- La sesion local se limpia antes de esperar la red. Si no hay conexion queda
  pendiente la revocacion; una app cerrada/offline no puede recibir borrado remoto.
- Un push ya en vuelo no se retira. Nunca contiene datos medicos. Retencion,
  backups y restricciones operativas se detallan en privacy.md y security.md.

Referencias: [sesiones OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
y [recuperacion OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).
