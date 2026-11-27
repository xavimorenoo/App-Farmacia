# Checkpoint 10 - Usuarios, Autenticacion Y Privacidad

Fecha: 2026-10-19. Estado: implementado, verificado y aprobado manualmente.
Rama `refactor/clean-architecture-production-readiness`.
Checkpoint 9 cerrado en `531fc59`, sin push. Cierre y commit del 10 autorizados
el 2026-10-19, incluido el inicio exclusivo del checkpoint 11. Sin push.

## Hallazgos Y Cambios

Seis tests iniciales fallaron antes de modificar comportamiento: acceso valido
tras logout, acceso tras recuperacion, administrador que elegia clave ajena,
ausencia de borrado real, refresh cross-origin permitido y regeneracion de
codigos sin reautenticacion. La prueba frontend reprodujo un refresh tardio que
reponia el token tras logout. Los primeros E2E descubrieron ademas una carrera
al abrir dos pestanas; se anadieron tests de mismo usuario y cambio de cuenta.

- Sesion revocable por sid en cada acceso, rol desde servidor y JWT sin email/rol.
  Logout con cookie o bearer y recuperacion invalidan los accesos correspondientes.
  Las otras sesiones siguen funcionando tras logout de un dispositivo.
- Refresh compare-and-swap, hash rotatorio, vencimiento absoluto y transaccion
  unica. Concurrencia, uso unico y rollback de registro/recuperacion/borrado
  verificados en PostgreSQL, no SQLite. Argon2 fuera del loop async.
- Recuperacion administrativa solo al email del titular; no se entrega el codigo
  ni se elige clave. Codigo email de 15 min y emergencia de uso unico. Cambio de
  clave invalida todas las sesiones, avisos y antiguos codigos de recuperacion.
- Rate limiting PostgreSQL compartido, por IP/cuenta HMAC. Origin/Sec-Fetch-Site
  y CORS explicitos; cookie HttpOnly/Strict/Secure excepto desarrollo loopback.
  Configuracion de produccion insegura falla al arrancar.
- Borrado definitivo del propio usuario con clave + ELIMINAR, distinto de la
  solicitud administrativa existente. Cascadas y fallo antes del commit probados;
  no permite seleccionar un user_id ajeno. Las solicitudes concurrentes se
  serializan para no crear duplicados.
- Altas push vinculadas a sesion; logout elimina la vinculacion de ese dispositivo
  y limpia avisos/suscripcion nativos. Worker rechaza sesiones revocadas/caducadas
  y cuentas inactivas. Suscripciones antiguas quedan conservadas e inactivas hasta
  autorizacion nueva. No se borra ninguna en la migracion.
- React invalida respuestas tardias, comparte refresh por Web Locks, propaga
  revocacion y limpia Query/IndexedDB. Al restaurar, distingue otra pestana del
  mismo usuario de un cambio de cuenta. Nuevos formularios de confirmacion en
  Preferencias, con errores legibles y campos de contrasena protegidos.
- Validacion no devuelve input; errores SMTP/API/SSE no imprimen excepciones
  crudas ni parametros medicos. Access logs `/api` desactivados en Nginx/Uvicorn.
  Retencion acotada de metadata de seguridad y avisos, no del historial clinico.

## Arquitectura

[ADR 0004](adr/0004-revocable-account-sessions.md): AuthUser en domain, contrato
transaccional en application y adapters memoria/SQLAlchemy en infrastructure.
`repositories/auth_repository.py` conserva imports de compatibilidad. Los casos
de uso existentes de `services/auth_service.py` usan el puerto; las respuestas
Pydantic siguen como fachada compatible, sin introducir otro stack de identidad.

No se rehacen CIMA, OCR, calendario ni Ollama. En chat/MCP solo se propaga el sid
autenticado y se protege el error de transporte; la evaluacion del asistente sigue
reservada al checkpoint 11. No se modifican pautas ni datos clinicos existentes.

## Verificacion

Pasada final: **252 backend** con PostgreSQL 16/OCR/migraciones reales, sin skips;
**111 frontend** en 27 archivos; **40 E2E** completos correctos en escritorio/movil,
incluidos cuatro nuevos de seguridad. Build Vite/Workbox y Docker correctos.
Se verifica tambien normalizacion de email para que variantes del mismo correo
no permitan eludir el presupuesto de recuperacion. No se simula autenticacion,
PostgreSQL ni borrado en los flujos nuevos.

No hay lint/typecheck configurados. Advertencias existentes: TestClient/httpx,
opcion Workbox inlineDynamicImports y NO_COLOR del runner; no se actualiza el
stack masivamente para eliminarlas. `git diff --check` correcto.

Comandos frontend: `npm.cmd test -- --maxWorkers=2`, `npm.cmd run build`,
`npm.cmd run test:e2e -- --workers=1 --reporter=list`. Browser plugin not available;
se usa Playwright/Edge del proyecto, origen exacto `http://localhost:8080`.

Los primeros cuatro E2E se intentaron en 127.0.0.1, que no estaba permitido en la
configuracion real: se bloqueo el refresh por Origin. Se fijo el origen de test
a localhost y el proxy de actualizacion PWA usa ese mismo hostname para cookies.
No se relajo CORS ni se cambiaron .env privados. Los 429 se esperan respetando
el presupuesto del servidor; no se desactiva el limitador para pasar pruebas.

Backend ejecutado con TEST_DATABASE_URL hacia `app_medica_cp10_20261019_1`, sin
DATABASE_URL en el proceso de tests HTTP; RUN_REAL_OCR=1 y RUN_MIGRATION_TESTS=1.
Las pruebas de migracion crean ademas sus propias bases UUID y las eliminan al
terminar. No se usa la base habitual para pruebas de cascada ni rollback.

QA de Preferencias: capturas desktop 1440x900 y movil 390x844 en
`%TEMP%/app-medica-cp10/account-deletion-{desktop,mobile}-edge.png`. API, revision
de clave, borrado y limpieza offline reales; no hay envio SMTP ni Web Push fisico
en los E2E nuevos. Permisos/camara/proveedor de los tests previos se simulan cuando
corresponde; no se afirma haber recibido un aviso en Android/iOS/Safari reales.
QA adicional en 1440, 1280, 1024, 768, 430, 390, 360 y 320: sin overflow,
formularios dentro del viewport, objetivos de al menos 44 px, foco de teclado
correcto y cero errores de consola/runtime. Pagina/titulo verificados; sin overlay
ni pantalla vacia. Las capturas inmediatas tras resize mostraron un frame de
composicion sin texto del boton disabled; la captura estabilizada lo muestra
correctamente, sin cambiar codigo para disimular el estado. Evidencia estable:
`%TEMP%/app-medica-cp10/deletion-320-steady.png` y `preferences-top-1440.png`.

## Instalacion Verificada

Antes de migrar se creo
`%TEMP%/AppMedicaCheckpoints/cp10-before-20261019-092830.dump.dpapi`.
Descifrado/hash verificados; no se afirma pg_restore completo de ese dump.
La base habitual se migro de 0005 a `20261019_0006`; usuarios, recetas, tratamientos,
dosis y suscripciones se conservan. Se requiere login y reactivacion del dispositivo.
El scheduler se pauso durante pruebas con suscripciones sinteticas y se reactivo
con la imagen definitiva tras comprobar contador cero de suscripciones de esas
cuentas. Backend/frontend/PostgreSQL saludables; MCP y scheduler arrancados.
La base desechable se comprobo sin usuarios, recetas, tratamientos, dosis o
suscripciones antes de retirarla. Nunca `docker compose down -v`.

## Revision Manual

1. Abre [Preferencias](http://localhost:8080/preferencias). Actualiza la PWA si hay
   version esperando y vuelve a iniciar sesion; los tokens viejos sin sid se rechazan.
   Los datos anteriores deben seguir presentes. No borres tu cuenta habitual.
2. Abre otra pestana con la misma cuenta: Hoy/Tratamientos deben cargar sin reload
   extra. Cierra sesion: ambas vuelven a login y recargar no reabre la sesion.
   Otra sesion en un navegador independiente debe conservarse.
3. En Preferencias, genera nuevos codigos con clave erronea y despues correcta.
   Debe mantenerte en la pagina al fallar, y mostrar nuevos codigos solo al acertar.
   Guardalos fuera de chats, screenshots compartidos o logs.
4. Recuperacion por correo: solo si tu SMTP real esta configurado, solicita un
   codigo a TU email y confirma la nueva clave; codigo reutilizado/caducado debe
   rechazarse. Sin SMTP el error 503 es intencional; no hay clave maestra del admin.
5. Crea una cuenta desechable y un tratamiento claramente ficticio. En esa cuenta,
   abre Eliminar mi cuenta: cancelar no debe borrar nada. Una clave erronea deja
   cuenta/datos intactos. Clave correcta + ELIMINAR borra y devuelve a login.
6. Comprueba que la cuenta desechable ya no puede iniciar sesion y tu cuenta
   habitual conserva sus datos. No pruebes este paso con registros medicos reales.
7. En Preferencias de tu cuenta reactiva avisos de este navegador. Cerrar sesion
   debe desvincular ese dispositivo; reactivarlos exige accion explicita al volver.
   Un aviso generico ya en vuelo no puede retirarse del proveedor.
8. Prueba los formularios en movil y teclado: etiquetas visibles, Cancelar y
   Eliminar no tapados por la barra inferior, errores comprensibles y sin overflow.

Desde raiz, para actualizar tras cambios/configuracion:

```text
docker compose up -d --build backend frontend mcp scheduler
docker compose ps
docker compose exec backend alembic current
```

No pongas ningun secreto en VITE_*. No hay variables nuevas obligatorias; ver
[seguridad](security.md#configuracion-y-logs) para localhost/HTTPS y SMTP.

## Limites Y Deuda

- No es certificacion RGPD/LOPDGDD ni auditoria externa. Falta politica operativa
  de backups/restauracion y reaplicacion de supresiones; no se borran dumps al
  eliminar cuenta. [Politica y derechos](privacy.md).
- No hay verificacion inicial de propiedad de email, MFA, portal de derechos,
  exportacion ni edicion de identidad/email. Evaluarlos antes de abrir el servicio.
- No hay borrado remoto de un dispositivo offline/apagado; se limpia al observar
  revocacion o cerrar sesion. Cifrado local no protege frente a XSS/operador del PC.
- Presupuesto por proxy puede agrupar usuarios; endurecer cadena de proxies y
  perimetro Tailscale en produccion. Sin Web Locks puede ser necesario relogin.
- Plazo de purga de altas push heredadas pendiente de acordar. Se conservan
  inactivas y aisladas; no se aplico la migracion destructiva propuesta inicialmente.
- Retencion limitada a 1000 filas/categoria/hora; backlog/carga requieren observacion.
  Registro de eventos y monitorizacion estructurada completa quedan para produccion.
- Memoria existe solo para tests; repositorios de privacidad mantienen fachada
  Pydantic anterior. No se hace un refactor masivo de modulos no afectados.
- Sigue pendiente el checkpoint 11 del asistente. Ninguna respuesta de esta fase
  implica validar las afirmaciones medicas generadas por el LLM.

## Archivos Afectados

- Backend: api/auth, dependencies, privacy, push, privacy_safety y errores de chat;
  domain/auth, application/auth, adapters memory/sqlalchemy/auth y auth_throttle;
  services/auth_service y account_retention; db/models/session, cli, schemas
  auth/privacy, repositorios compatibles auth/privacy/push/prescriptions y store
  de tratamientos en memoria; politica de elegibilidad push y migracion 0006.
- Tests: account_security_regressions, account_postgres, account_migration,
  security_configuration; fixtures de notification_worker_postgres y objetivo
  explicito de notifications_migration.
- Frontend: AuthContext/API, shared/api/client, PWA clearNotifications; formulario
  de privacidad, API privacidad y recuperacion en SettingsPage, estilos y tests.
  E2E account-security, hostname del proxy PWA y configuracion Playwright.
- Compose/Nginx para logs privados. README, arquitectura, modelo-datos, roadmap,
  instalacion-y-pruebas, security, privacy, este informe y ADR 0004.

Git: cierre y commit del checkpoint 10 aprobados por el usuario el 2026-10-19.
Se autoriza comenzar el 11, no su commit ni el inicio del 12. Sin push.
