# ADR 0003 - Entregas De Avisos Por Suscripcion Y Dispositivo

Fecha: 2026-10-16. Estado: implementado y aprobado en el checkpoint 9.

## Contexto

La unicidad por dosis/suscripcion ya existia, pero un exito marcaba la dosis de
forma global y bloqueaba otros dispositivos; una fila fallida no se reintentaba.
El polling local tambien compartia ese booleano y no reservaba el aviso antes de
mostrarlo. No podemos equiparar aceptacion HTTP del proveedor con lectura humana.

## Decision

- Mantener el ledger PostgreSQL con unicidad `(dose_id, subscription_id)` como
  fuente de verdad. Nunca filtrar nuevos envios por el booleano global de la dosis.
- Reservar con `FOR UPDATE SKIP LOCKED`, lease de dos minutos y token por intento.
  Confirmar antes del HTTP; solo el token vigente puede guardar el resultado.
- Hasta cinco intentos por entrega, backoff 30/60/120/240 segundos y `Retry-After`
  limitado a 900 s. Caducar a los 30 minutos posteriores a la toma. `sent` es
  terminal para esa suscripcion; 404/410 retiran la suscripcion invalida.
- Misma politica UTC para push y primer plano: dosis pendiente, tratamiento activo,
  recordatorio habilitado, cuenta habilitada y antelacion propia de la pauta.
  Las preferencias globales `reminder_minutes_before` se conservan solo por
  compatibilidad, no sobrescriben esa antelacion.
- No cambiar `doses.version` ni estados clinicos al notificar. Mantener el flag
  global como agregado de compatibilidad, que no es un recibo de lectura.
- Respaldo local solo con opt-in de este navegador/cuenta y permiso concedido.
  Reservar y confirmar un recibo `(user_id, dose_id, device_id)` sin bloquear otros
  dispositivos. Si Web Push esta registrado y configurado, no correr ambos canales
  simultaneamente. No se intenta inferir si el scheduler esta averiado.
- Controles independientes: cuenta entera y dispositivo. Dar de baja el navegador
  intenta borrar su fila y revoca la suscripcion nativa incluso con fallo HTTP.
- Payload y ruta fijos, sin datos/IDs medicos. Endpoint HTTPS de proveedor permitido,
  DNS publico comprobado antes del envio, sin redirects/proxies de entorno, request
  limitado a 10 s, TTL limitado a la ventana restante. Errores solo por codigo.
- Upsert no cambia el propietario de un endpoint; maximo 20 suscripciones por
  usuario, serializado por fila de usuario para impedir carreras de cuota.

## Fronteras

`domain/notifications` contiene politica pura. `application/notifications` recibe
puerto de cola y sender; `infrastructure` implementa PostgreSQL y transporte.
`workers/notification_worker.py` compone e invoca, sin SQL ni reglas clinicas.
Los recibos locales usan un puerto pequeno del Unit of Work de tratamientos para
compartir su lock padre, aislamiento y rollback. No se crean carpetas vacias ni
una segunda planificacion de dosis.

## Consecuencias Y Limites

- Una caida despues de que el proveedor acepte y antes del commit puede repetir
  un aviso al expirar el lease. Es entrega al menos una vez, no exactamente una vez.
  El tag generico fijo agrupa notificaciones en navegadores compatibles.
- Un fallo en la comprobacion de elegibilidad inmediatamente anterior al envio
  evita la peticion. Un cambio posterior no puede retirar un push ya en vuelo.
- El resolver comprueba IPs publicas pero no fija esa IP al socket posterior. Los
  dominios del proveedor y DNS/TLS siguen siendo dependencias confiadas (TOCTOU).
  El timeout de request no establece un plazo global del resolver del sistema.
- El ciclo es serial, hasta 50 envios; `NOTIFICATION_POLL_SECONDS` es espera entre
  ciclos, no garantia de hora exacta. Saturacion/OS/ahorro de bateria pueden retrasar.
- Logout limpia opt-in/UUID local; no elimina automaticamente la suscripcion
  servidor, que puede seguir enviando avisos genericos. En un equipo compartido,
  desactivar en Preferencias antes de logout. La vinculacion completa a sesiones
  y la politica de retencion se auditan en el checkpoint 10.
- No se ejecuta Web Push real en tests automatizados: transporte/permiso/visor
  nativo simulados, con queries, locks, API y PostgreSQL reales donde corresponde.
  Android/iOS/Safari y avisos con PWA cerrada requieren validacion fisica.

## Fuentes Primarias

- [PostgreSQL: SELECT y SKIP LOCKED](https://www.postgresql.org/docs/16/sql-select.html).
- [pywebpush: transporte, timeout y TTL](https://github.com/web-push-libs/pywebpush).
- [Apple: Web Push y accion del usuario](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers).
- [Firefox: servicio Push](https://firefox-source-docs.mozilla.org/dom/push/).
- [Microsoft Edge: endpoints](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-security-endpoints).
