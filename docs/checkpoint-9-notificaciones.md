# Checkpoint 9 - Notificaciones

Fecha: 2026-10-16. Estado: implementado y aprobado manualmente por el usuario.
Rama: `refactor/clean-architecture-production-readiness`.
Checkpoint 8 cerrado en `ad32219`, sin push. Cierre y commit del 9 autorizados
el 2026-10-16, incluido el inicio exclusivo del checkpoint 10. Sin push.
Decision: [ADR 0003](adr/0003-notification-delivery-per-device.md).

## Hallazgos Y Caracterizacion

Se anadieron nueve tests antes de modificar el comportamiento: ocho fallaron.
Reprodujeron bloqueo entre dispositivos por booleano global, fallo sin retry,
fila pending abandonada, antelacion global distinta de la pauta, replay de avisos
antiguos, acuse local que mutaba la version clinica, preferencias nulas y endpoint
push arbitrario. La concurrencia necesitaba ademas una prueba determinista con
el primer sender retenido mientras un segundo worker intentaba reservar.

La revision encontro tambien falta de cancelacion/recuperacion coherente al
desactivar la cuenta, preferencias del navegador ambiguas y un fallo temporal de
arranque que podia dejar el polling sin ningun ciclo posterior.

## Cambios

- Ledger por dosis/suscripcion. Un fallo no bloquea el exito ni retry de otro
  dispositivo; nuevos dispositivos no dependen del flag global de la dosis.
- Estados queued/sending/retry/sent/failed/expired/cancelled. Lease de dos minutos,
  token por intento, cinco intentos como maximo, backoff y `Retry-After` acotados.
- Ventana comun: desde la antelacion confirmada del tratamiento hasta 30 minutos
  despues de la toma. No se avisa de pendientes antiguos acumulados durante dias.
- Recheck de cuenta, estado de dosis/tratamiento y ventana antes del HTTP. Las
  entregas canceladas pueden recuperarse solo si vuelven a ser elegibles a tiempo.
- Bloqueos cortos, orden padre antes de entregas y sin transaccion durante red.
  El token viejo no puede confirmar una nueva reserva. 404/410 eliminan solo el
  dispositivo caducado, sin suprimir los demas.
- HTTPS de proveedores permitidos, sin credenciales/puertos alternativos/fragmentos,
  DNS publico validado, sin redirects ni proxies de entorno; timeout request 10 s
  y TTL limitado. No se guardan textos del proveedor, endpoints ni keys en errores.
- Validacion P-256/auth de la suscripcion, propietario inmutable y cuota 20 por
  cuenta, tambien bajo alta concurrente. El endpoint nunca se expone en querystring.
- Recibos locales separados, con reserva previa y acuse por UUID de navegador/cuenta.
  No cambia estado, version clinica ni agregado global de la dosis. Un acuse local
  no impide el push del resto de dispositivos.
- Opt-in local por cuenta, borrado junto con los datos locales al logout y guardas
  frente a resultados tardios de otra sesion. Web Push propio evita el canal local
  simultaneo. Sin suscripcion/configuracion, respaldo solo con la app abierta.
- Preferencias distingue cuenta completa y dispositivo, muestra permiso, modo,
  errores y carga; baja nativa incluso cuando falla el servidor. Renovacion explicita
  tras cambio de VAPID y limpieza de una nueva suscripcion si falla el alta.
- Se mantienen CIMA, OCR, calendario y planificacion clinica. No se anade IA ni
  se interpreta una pauta nueva.

## Arquitectura Y Datos

- Dominio puro: politica temporal, recibos y validacion de proveedores.
- Aplicacion: puerto de cola, coordinador de entregas y casos de uso locales sobre
  puerto de recibos del Unit of Work existente.
- Infraestructura: SQLAlchemy para cola/leases, recibos y adaptadores HTTP/Web Push.
  El worker solo compone; no contiene SQL. Frontend mantiene features y shared/PWA.
- Alembic `20261016_0005` aditiva, sin borrar usuarios/tratamientos/dosis; ver
  [modelo de datos](modelo-datos.md#notificaciones---revision-20261016_0005).
- No hay nuevas variables obligatorias. Se comentan ejemplos de VAPID y polling;
  no se modifican `.env` privados ni se generan claves nuevas.

## Correccion Tras Revision Manual - Probar Aviso

El usuario comunico que el boton estaba desactivado en
`http://localhost:8080/preferencias` y no aparecia Actualizar ahora. Cinco tests
de caracterizacion nuevos reprodujeron fallos de UI: no habia accion de prueba
con permiso pendiente, ni ayuda al bloqueo, ni refresco al volver de ajustes.
Antes solo se guardaba el permiso al montar o al activar recordatorios.

- Probar aviso ahora solicita permiso solo desde el click si esta pendiente;
  muestra prueba generica y confirmacion de envio al navegador, no de recepcion.
  No activa preferencias ni registra una suscripcion por ese solo hecho.
- Si esta bloqueado, muestra pasos de permisos del sitio, sin insistir con prompts
  ni prometer cambiar ajustes del navegador/Windows. Incompatibilidad o contexto
  inseguro tienen su motivo visible, tambien asociado al boton con aria-describedby.
- El permiso se observa como estado externo compartido (useSyncExternalStore):
  Permissions API + focus/visibilidad, sin listeners duplicados y con limpieza.
  Tambien inicia/detiene el polling ya autorizado al cambiar el permiso.
- Un resultado tardio tras desmontar la pantalla no muestra un aviso. Los botones
  se bloquean mientras la accion esta en curso y no se muestra exito si se rechaza
  o se cierra el dialogo de permiso.
- No se inventa un banner de actualizacion: el E2E de worker distingue comprobacion
  sin cambio de script de una revision nueva que espera confirmacion. No se borra
  cache, IndexedDB, cuenta ni se fuerza skipWaiting para resolver esta incidencia.
- Frontend: 100 tests correctos (nueve nuevos respecto a 91). Build Vite/Workbox y
  build Docker correctos. Backend, base, contratos y .env sin cambios por esta
  correccion. La aprobacion posterior autoriza su inclusion en el cierre del 9.
- Suite E2E final tras esta correccion: 36 correctos, incluidos los cuatro casos
  nuevos de permisos en escritorio/movil, la actualizacion PWA sin cambios/con
  nueva revision, OCR, CIMA, calendario y sincronizacion. Capturas nuevas en
  `%TEMP%/app-medica-cp9/test-notice-permission-{desktop,mobile}-edge.png`.
  Los cuatro casos de permisos se repitieron ademas en el origen exacto indicado
  por el usuario (`http://localhost:8080`): cuatro correctos. Frontend saludable
  y scheduler reactivado tras comprobar cero suscripciones sinteticas restantes.

Casos E2E nuevos: pendiente -> click -> permiso -> prueba, sin activar cuenta;
bloqueado -> ayuda -> cambio externo -> refresco sin reload. La API y PostgreSQL
son reales, permiso/visor nativo simulados; falta confirmar recepcion fisica.
Ver [pasos de permisos y actualizacion](instalacion-y-pruebas.md#probar-aviso-y-permisos-del-navegador).

Referencias de navegador: [solicitud explicita de permiso](https://developer.mozilla.org/en-US/docs/Web/API/Notification/requestPermission_static),
[observacion de permisos](https://developer.mozilla.org/en-US/docs/Web/API/Permissions/query)
y [comprobacion del worker](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerRegistration/update).

## Verificacion

- Backend: 198 tests correctos con PostgreSQL 16 y OCR reales, incluida migracion
  fresca + downgrade/upgrade en otra base vacia y preservacion de dosis sinteticas.
  51 tests nuevos respecto a los 147 del checkpoint 8. Una respuesta 404/410 de
  un intento antiguo no elimina una suscripcion renovada durante el HTTP.
- Frontend: 100 tests correctos, incluidos permiso explicito, baja local sin alterar
  cuenta, alta fallida, unmount, claims, conflicto entre pestanas, retry del arranque
  y preferencia de Web Push frente al respaldo. Build Vite + Workbox correcto.
- E2E inicial: 32 correctos en Edge escritorio/movil, incluyendo cuatro de notificaciones
  y las regresiones de OCR real, CIMA, calendario y PWA/offline. La primera pasada
  tuvo 31 correctos y un timeout de arranque de camara sintetica a los 5 s. La
  repeticion aislada paso en ambos tamanos. Se amplio solo la espera del test a
  15 s (sin retries ni clicks forzados ni cambio de camara), y la suite completa
  paso despues con las 32 pruebas, sin saltos.
  Los cuatro casos de notificaciones se repitieron contra los contenedores finales:
  cuatro correctos. Backend/transportes e integracion se verifican con la suite
  final de 198 tests; no se ejecuta un envio real a un dispositivo de usuario.
- QA visual: localhost:8080/preferencias; Browser plugin not available, por eso
  Playwright/Edge configurado en el proyecto. Identidad/titulo, pantalla no vacia,
  ausencia de overlay/runtime errors y flujo opt-in/claim/acuse/baja comprobados.
  Capturas revisadas en 1440x900 y 390x844, tambien 320 px; sin overflow en 1440,
  1280, 1024, 768, 430, 390, 360 y 320. Cabecera y barra inferior no tapan controles.
  Capturas locales fuera del repositorio: `%TEMP%/app-medica-cp9/`.
- No hay comandos lint/typecheck configurados. Las reglas arquitectonicas existentes
  se ejecutan como tests. Advertencias de dependencias: TestClient/httpx y opcion
  Workbox `inlineDynamicImports`; no se hace una actualizacion masiva en esta fase.

Comandos frontend: `npm.cmd test -- --maxWorkers=2`, `npm.cmd run build`,
`npm.cmd run test:e2e -- --workers=1 --reporter=list`. Python: pytest con
`RUN_REAL_OCR=1`, `RUN_MIGRATION_TESTS=1`, `TEST_DATABASE_URL` hacia una base
desechable, sin `DATABASE_URL` en el proceso de tests (los tests HTTP usan memoria).
`python -m compileall -q app alembic`, build Docker y `git diff --check` correctos.

Para reproducir en Docker desde PowerShell/raiz, crea primero una base **nueva**.
Si ya existe, no la borres ni continues: usa otro nombre en los tres comandos.
No apuntes estos tests a la base habitual:

```powershell
docker compose exec -T postgres createdb -U app_medica app_medica_cp9_test
docker compose run --rm --no-deps -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os; from sqlalchemy.engine import make_url; os.environ['DATABASE_URL']=make_url(os.environ['DATABASE_URL']).set(database='app_medica_cp9_test').render_as_string(hide_password=False); from alembic import command; from alembic.config import Config; command.upgrade(Config('alembic.ini'),'head')"
docker compose run --rm --no-deps -e RUN_REAL_OCR=1 -e RUN_MIGRATION_TESTS=1 -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os,pytest; from sqlalchemy.engine import make_url; os.environ['TEST_DATABASE_URL']=make_url(os.environ.pop('DATABASE_URL')).set(database='app_medica_cp9_test').render_as_string(hide_password=False); os.environ.pop('MCP_INTERNAL_URL',None); raise SystemExit(pytest.main(['-q','--tb=short']))"
```

Tras comprobar el resultado, elimina **solo la base que acabas de crear** con
`docker compose exec -T postgres dropdb -U app_medica app_medica_cp9_test`.
El test de migracion crea y elimina otra base UUID propia; necesita CREATE DATABASE.
Estos comandos no imprimen contrasenas ni URLs privadas y no cambian `.env`.

Pruebas relevantes: `test_notification_worker_postgres.py`,
`test_notification_regressions.py`, `test_webpush_transport.py`, `test_push_api.py`,
`test_notifications_migration.py`, tests de componente/hook y
`frontend/e2e/notifications.spec.js`. El sender HTTP y visor/permiso del navegador
se simulan para no enviar push reales a endpoints sinteticos. Los locks, queries,
API y PostgreSQL de integracion/E2E son reales. No se simula que una notificacion
fisica haya llegado al sistema operativo.

## Instalacion Local Verificada

Antes de migrar se creo un dump cifrado DPAPI del usuario Windows en
`%TEMP%/AppMedicaCheckpoints/cp9-before-20261016-153916.dump.dpapi`.
Se verifico descifrado/hash, no restauracion completa de ese dump. No se versiona;
no es una copia portable ni sustituye backups cifrados externos (checkpoint 13).
La base habitual se actualizo de `0004` a `0005` despues de pasar las pruebas.
El scheduler se pauso mientras se usaban suscripciones sinteticas y quedo
reactivado con la imagen final, sin errores de arranque en sus logs. Se verifico
contador cero de suscripciones sinteticas antes de arrancarlo. La base de pruebas
del checkpoint se comprobo vacia y se elimino; no se elimino ni sustituyo la base
habitual. Backend/frontend/PostgreSQL sanos; MCP y scheduler levantados.
La app sigue en `http://localhost:8080`.

## Revision Manual

1. Abre `http://localhost:8080/preferencias`. Actualiza la PWA si ofrece version
   nueva y recarga una vez. No deberia pedir permiso automaticamente.
2. Confirma que ves controles distintos para cuenta y dispositivo. Activar los
   recordatorios de la cuenta no debe solicitar permiso por si solo.
3. Pulsa Activar recordatorios en este navegador y acepta el permiso del sistema.
   Con VAPID configurado y PWA activa debe indicar Web Push vinculado; sin soporte
   o claves de servidor, avisos locales con la app abierta.
4. En Opciones avanzadas, Probar aviso debe mostrar solo un aviso generico de
   prueba, sin medicamento, dosis, nombres o identificadores. No crea dosis.
5. Crea un tratamiento claramente ficticio, sin alterar pautas reales, con una
   toma a pocos minutos y antelacion 0 o 5. Comprueba que aparece en el calendario.
6. Con la misma cuenta en otro navegador/dispositivo, activa tambien sus avisos.
   Ambos deben recibir el aviso generico. Abrirlo lleva a Hoy; marcar tomada/
   omitida actualiza las vistas existentes y no programa una toma nueva.
7. Desactiva solo este dispositivo: el interruptor global debe seguir activo y
   el otro navegador debe conservar su suscripcion. Desactivar cuenta bloquea
   futuros envios de todos, salvo un aviso ya en vuelo que no se puede retirar.
8. Con Web Push activo, prueba PWA fuera de primer plano. Para movil usa el HTTPS
   privado Tailscale, no `http://IP-del-PC`; en iOS prueba desde la app instalada.
9. Si no llega, revisa permiso del navegador/OS, modo No molestar, ahorro de bateria,
   HTTPS, claves VAPID, scheduler y ventana de 30 minutos. No cambies la pauta real
   para resolver una notificacion. Sigue siempre la indicada por medico/farmaceutico.
10. Elimina el tratamiento ficticio, y desactiva avisos antes de cerrar sesion en
    equipos compartidos. No pruebes errores 404/410 pegando URLs privadas en chats.

Comandos desde la raiz, validos en CMD y PowerShell:

```text
docker compose up -d --build backend frontend mcp scheduler
docker compose ps
docker compose exec backend alembic current
docker compose logs --tail 40 scheduler
```

Nunca `down -v`. No compartas dumps ni logs con contenido personal. Diagnostico en
Adminer solo local: las entregas tienen status/intentos/fechas/codigo de error;
`sent` significa aceptado por proveedor. No es necesario consultar endpoints/keys.

## Riesgos Y Deuda Pendiente

- Sin validacion fisica en Android/iOS/Safari ni envio Web Push externo real en
  esta fase. La accion de permiso es explicita; falta comprobar restricciones
  de gesto/instalacion/ahorro de bateria de cada plataforma.
- No se promete entrega exacta: caida tras aceptacion y antes del commit puede
  repetir aviso tras lease. Un tag generico agrupa avisos; no es exactamente una vez.
- Cancelar/tomar despues del recheck no retira un push en vuelo. La antelacion
  y caducidad no cambian la pauta: una atrasada sigue visible en calendario.
- DNS y proveedor son dependencias confiadas; no hay IP pinning ni plazo absoluto
  DNS. Cola serial de 50 envios por ciclo, sin SLA bajo carga. Revisar en produccion.
- Logout limpia opt-in local, no da de baja por si solo el push servidor. Equipo
  compartido: desactivar dispositivo antes de salir; auditoria de sesiones y
  retencion de recibos/entregas reservada al checkpoint 10. No se oculta este limite.
- El flag global de dosis es solo compatibilidad y puede ser conservadoramente
  obsoleto tras baja/alta de dispositivos. Ledger y recibos mandan; ninguna vista
  debe interpretar el flag como comprobante clinico o de lectura.
- VAPID mal configurado, scheduler caido o PWA cerrada sin soporte no se sustituyen
  automaticamente por otro canal. La cuenta puede seguir con dosis pendientes;
  la aplicacion no toma decisiones medicas ni sustituye un sistema de alarma critico.

Revision manual aprobada explicitamente el 2026-10-16 tras la correccion de
Probar aviso. Suite final: 198 backend, 100 frontend, 36 E2E y cuatro casos de
permisos repetidos en localhost. El usuario autoriza commit del 9 e inicio del 10;
no se autoriza push ni cierre anticipado del checkpoint 10. La aprobacion no
implica certificacion de entrega fisica en plataformas no verificadas.

## Archivos Modificados

Backend:

- Nuevos: `domain/notifications/{policy,endpoints}.py`,
  `application/notifications/delivery.py`,
  `infrastructure/notifications/webpush.py`,
  `infrastructure/persistence/sqlalchemy/{notification_policy,push_deliveries}.py`
  y los `__init__.py` de sus paquetes.
- `api/{notifications,push}.py`, `schemas/push.py`, `db/models.py`,
  `application/treatments/{ports,service}.py`,
  `infrastructure/persistence/{memory,sqlalchemy}/treatments.py`,
  `repositories/push_repository.py`, `workers/notification_worker.py`.
- `alembic/versions/20261016_0005_notification_delivery_leases.py`,
  `requirements.txt` y `.env.example`.
- Tests nuevos: `test_notification_regressions.py`,
  `test_notification_worker_postgres.py`, `test_notifications_migration.py`,
  `test_push_api.py`, `test_webpush_transport.py`; actualizado `test_treatments.py`.

Frontend:

- `features/notifications/api/notifications.js`,
  `components/NotificationPreferences.jsx` y su test,
  `hooks/useForegroundNotifications.js` y su test nuevo.
- `shared/pwa/notificationDevice.js`, `shared/offline/store.js`,
  `features/settings/pages/SettingsPage.jsx`, `app/styles.css`.
- `shared/pwa/notificationPermission.js` y su test: observacion del permiso y
  solicitud explicita, compartidas entre Preferencias y el polling.
- `e2e/notifications.spec.js` nuevo y solo timeout de video en
  `e2e/camera-access.spec.js`.
- `e2e/pwa.spec.js`: comprueba que el mismo worker no anuncia actualizacion,
  antes de verificar que una nueva revision si la anuncia y conserva datos.

Documentacion: `.env.example` raiz, `README.md`, `docs/{arquitectura,modelo-datos,
roadmap,instalacion-y-pruebas}.md`, este informe y ADR 0003.
