# Checkpoint 5 - PWA, Offline Y Sincronizacion

Revision: 2026-10-12. Rama: `refactor/clean-architecture-production-readiness`.
Base: `99c1f6c`, commit aprobado del checkpoint 4.5.

Estado: implementado, verificado y aprobado manualmente el 2026-10-12.
El usuario autoriza cerrar y commitear este checkpoint y comenzar el 6.
Este informe forma parte de su commit; no se ha solicitado push.
No hay migraciones, dependencias ni variables de entorno nuevas.

## Hallazgos Y Correcciones

| Problema reproducido | Correccion |
| --- | --- |
| UUID ordenaba las acciones en lugar de su captura | Secuencia reservada mediante transaccion IndexedDB |
| Escrituras simultaneas creaban claves incompatibles | Una sola clave por cuenta, con insercion atomica |
| Una escritura podia reaparecer tras logout | Generacion de sesion validada dentro de la transaccion de escritura |
| TanStack pausaba la mutacion antes del guardado offline | `networkMode: always` en el adaptador de dosis y consultas con fallback offline |
| Navegar o recargar perdia la proyeccion de cambios locales | Proyeccion comun de la cola sobre snapshots de Hoy, Calendario y Proximas tomas |
| No existia revision visible de conflictos | Lista desplegable, calendario y descarte local explicito; nunca sobrescritura forzada |
| La hora tomada reflejaba la sincronizacion, no la captura | `occurred_at` opcional, UTC y ligada al hash idempotente |
| El aviso de actualizacion podia perderse antes de montar el shell | Estado compartido observable, sin recarga automatica |
| El service worker aceptaba titulo, texto y URL del payload push | Contenido generico fijo y apertura exclusiva de `/hoy` en el propio origen |
| `serviceWorker.ready` podia dejar Preferencias esperando indefinidamente | Consulta de registro existente y error controlado si aun no esta activo |
| Una pestana antigua podia bloquear la migracion IndexedDB | Error explicito para cerrar pestanas antiguas; el uso online no queda esperando |

Los tres primeros fallos se reprodujeron primero con tests que fallaban sobre
el almacenamiento anterior. El recorrido E2E detecto ademas la pausa de TanStack.

## Almacenamiento Y Privacidad

Se conservan dos mecanismos separados:

- **Cache Storage / Workbox**: HTML, JS, CSS, fuentes e iconos estaticos. Nunca
  respuestas `/api`, originales OCR, chats ni datos personales o de tratamientos.
  La navegacion SPA excluye `/api` y `/api/*`; el cliente usa `cache: no-store`
  y el backend mantiene `Cache-Control: no-store`.
- **IndexedDB v2**: perfil minimo, campos estructurados de tratamientos, snapshots
  de agenda y cambios manuales pendientes. El contenido se cifra con AES-GCM y una
  CryptoKey no extraible por cuenta. No se guardan tokens, recetas originales,
  texto OCR, chat ni documentos CIMA en este almacen.

La lista de campos permitidos vive en `shared/offline/store.js`. Los snapshots
medicos caducan a las 24 horas; el perfil permite reabrir offline durante 7 dias.
Solo se guardan snapshots diarios de fechas hasta 8 dias del reloj local;
Proximas tomas conserva la ultima respuesta limitada a 30 dosis. No es una copia
completa ni actualizada del servidor. No se crean tratamientos, se ejecuta OCR,
se consulta CIMA o se usa el asistente sin conexion con el PC.

Los snapshots caducados no se leen y se purgan en una escritura posterior.
Un navegador cerrado no ejecuta una purga a la hora exacta de caducidad.
La cola no caduca automaticamente: requiere sincronizacion o descarte explicito,
con limite de 200 entradas. Logout elimina claves, snapshots, cola y metadatos,
ademas de Query Cache y marcadores locales. Advierte antes de perder acciones
pendientes. Otras pestanas reciben el cierre y retiran su estado de usuario.

La generacion de sesion impide que respuestas o cifrados de una sesion cerrada
se escriban tras volver a iniciar sesion, incluso con la misma cuenta.
La cola contiene metadatos tecnicos visibles: cuenta, UUID, secuencia, generacion,
hash opaco de dosis y estado de envio/revision. Nombre, dosis, notas y hora de
captura permanecen cifrados. Los motivos de conflicto persistidos son genericos,
no el mensaje arbitrario devuelto por el servidor.

La clave reside en el mismo perfil del navegador. Esto evita texto medico en
claro, pero NO protege frente a XSS, un equipo desbloqueado o acceso al perfil
del navegador. Las cuotas, borrados del sistema y modos privados pueden impedir
la persistencia. Online, un fallo de IndexedDB no oculta datos frescos de la API;
offline, un guardado que falle muestra error y no se presenta como realizado.

## Cola Y Conflictos

Cada accion lleva version esperada, UUID idempotente y hora original. Unicamente
el ultimo cambio **no intentado** de la misma dosis sustituye al anterior: no se
reproducen clics intermedios como si fueran historial clinico.

Tras cualquier intento de red, incluido uno con respuesta perdida, la accion,
UUID y cuerpo quedan congelados hasta recibir confirmacion o revisar conflicto.
Un reintento envia exactamente la misma peticion. La sincronizacion conserva
orden de captura, se activa al reconectar, al guardar y cada 30 segundos con la
app abierta. Web Locks serializa entre pestanas compatibles; sin esa API hay
deduplicacion dentro de la pestana y la idempotencia transaccional del backend.

`409`, `404` y `422` retienen el cambio para revision. La interfaz permite:

1. Abrir el calendario y consultar el estado real.
2. Descartar expresamente **solo** el cambio local, con confirmacion.
3. Registrar una nueva accion revisada desde la agenda actual, si procede.

No se aplica una version forzada ni se modifica automaticamente la pauta.
Los conflictos no se proyectan como hechos confirmados. Tras reconectar se
refrescan las consultas, tambien si hubo conflicto sin ningun envio exitoso.
Ultima sincronizacion solo cambia tras una accion aceptada, no por una cola vacia.

La migracion v1 -> v2 conserva el perfil si es legible; los snapshots antiguos
sin caducidad/generacion no se reutilizan. Las acciones v1, cuyo orden no puede
deducirse con seguridad, quedan para revision y nunca se reenvian automaticamente.

`DoseActionRequest.occurred_at` es opcional y requiere zona horaria. El servicio
lo convierte a UTC y rechaza horas futuras de mas de cinco minutos sin cambiar
la dosis. `taken_at` conserva la captura; `updated_at` representa la escritura
del servidor. Los clientes antiguos sin ese campo siguen usando la hora del
servidor y conservan sus hashes idempotentes previos. No cambia la generacion de
pautas, el calendario, DST ni el esquema PostgreSQL.

## Instalacion, Actualizacion Y Avisos

Manifest: scope `/`, inicio `/hoy`, standalone, iconos normales y maskable,
shortcuts a Hoy, Recetas y Medicamentos. El shortcut de receta abre esa pagina;
no solicita permiso de camara automaticamente.

La actualizacion espera **Actualizar ahora**; no borra IndexedDB ni aplica cambios
pendientes por si misma. Conviene sincronizarlos antes de actualizar. La prueba
automatizada usa el worker de produccion servido en un origen local temporal,
cambia su revision sin cambiar archivos y comprueba espera, aprobacion y
conservacion de la cuenta. No equivale a instalar la PWA en el sistema operativo.

Los permisos se solicitan solo desde una accion del usuario. Las pruebas locales
usan `registration.showNotification` cuando existe un worker activo, con fallback
a `Notification` donde este disponible. Los avisos no contienen nombre, dosis,
identificador de toma ni URL externa. Se consulta la suscripcion del dispositivo
sin una espera indefinida y se ofrece activarlo si la preferencia global ya esta
activada pero ese navegador no esta suscrito.

El push real depende de VAPID, el scheduler, navegador y sistema operativo. No se
garantiza una alarma exacta ni la entrega con el PC apagado. Dedupe por dispositivo,
caducidad de suscripciones y worker de envios se revisaran en el checkpoint 9.

Para instalar se necesita HTTPS o localhost/loopback, no la IP LAN por HTTP
([MDN](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable)).
En iOS/iPadOS la instalacion se realiza desde Compartir; no dispone del prompt
`beforeinstallprompt`. Web Push para apps de pantalla de inicio esta descrito
desde iOS/iPadOS 16.4 y exige una accion explicita para solicitar permiso
([WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/)).
Los detalles de exclusion entre pestanas siguen el contrato de
[Web Locks](https://developer.mozilla.org/en-US/docs/Web/API/Web_Locks_API).

## Verificacion

Browser plugin not available: se usa Playwright con Edge instalado. Datos
sinteticos; no se consultan cuentas personales ni se envian datos medicos externos.
Los tests E2E crean cuentas, recetas revisadas y tratamientos ficticios en la
base local de desarrollo. La prueba PostgreSQL crea y limpia solo su usuario
de prueba; no vacia tablas ni volumenes existentes.

- Vitest: suite de frontend, arquitectura, almacenamiento, regresiones de cola,
  cierre de sesion, sincronizacion y payload del worker.
- Backend: suite `.venv314` y suite Docker con PostgreSQL, incluida la prueba de
  rollback y los nuevos tests de hora original/idempotencia.
- Build local y Docker: service worker de produccion y manifest generados.
- E2E: flujo de receta/tratamiento previo, offline/recarga/navegacion/reconexion,
  conflictos, cierre en otra pestana, migracion v1 y actualizacion de produccion.
- Matriz visual: Hoy, Calendario y Preferencias en 1440, 1280, 1024, 768, 430,
  390 y 360 px; incluye medicion de overflow, areas tactiles y capturas.

Resultados finales:

| Comprobacion | Resultado |
| --- | --- |
| Vitest | 18 archivos, 52 tests aprobados |
| Backend `.venv314` | 50 aprobados, 1 PostgreSQL omitido por falta de URL de test |
| Backend Docker + PostgreSQL | 51 aprobados, incluida la integracion PostgreSQL |
| Build local / Docker frontend y backend | Correctos; 40 entradas de shell precacheadas |
| E2E Edge | 12 aprobados: 6 recorridos x escritorio 1440x900 y movil emulado 390x844 |
| Matriz visual | 21 casos, sin overflow, controles menores de 44 px ni errores de pagina |
| Revision de capturas | Preferencias movil, calendario desktop y conflictos desktop/movil revisados |
| API en Cache Storage | Ninguna entrada encontrada |
| Logout entre pestanas | Ambas vuelven al login; keys/cache/mutations/meta quedan vacios |
| `git diff --check` | Correcto |

La instalacion en el sistema operativo, iOS/Android fisicos, el notch real y el
transporte de Web Push cerrado no se han validado automaticamente. Los tests
del worker simulan payload/click y comprueban contenido generico y ruta interna;
los de Preferencias comprueban que el permiso requiere accion explicita.

Las capturas de matriz estan en `%TEMP%/app-medica-checkpoint-5`; E2E genera
evidencias ignoradas por Git en `frontend/test-results` y `playwright-report`.
El runner visual reutilizado tiene un campo historico `sourceCommit`; no identifica
esta implementacion, cuya base es `99c1f6c` con los cambios del checkpoint 5.

El `.venv` Python 3.12 antiguo sigue sin JWT/SQLAlchemy y falla al recoger tests;
no se ha modificado. `.venv314` pasa con un test PostgreSQL omitido al no tener
URL de test. Para ejecutar todo en Docker sin mostrar contrasenas, desde la raiz
en PowerShell:

```powershell
docker compose run --rm --no-deps -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os,pytest; os.environ['TEST_DATABASE_URL']=os.environ.pop('DATABASE_URL'); os.environ.pop('MCP_INTERNAL_URL', None); raise SystemExit(pytest.main(['-q','--tb=short']))"
```

Se retira el MCP remoto del entorno **solo de los tests** para que sus mocks
no intenten consultar el servicio real con el JWT de prueba. Permanecen avisos
heredados de Starlette/httpx y Workbox/Vite (`inlineDynamicImports`).

## Archivos Y Limites Del Cambio

- `backend/app/schemas/treatment.py`, `api/doses.py`,
  `application/treatments/service.py` y `tests/test_treatment_application.py`:
  hora de captura opcional, validacion y replay compatible.
- `frontend/src/shared/offline/`: almacen v2, lectura online/offline y tests de
  carreras, minimizacion, caducidad, orden, logout y propiedad.
- `frontend/src/features/doses/`: adaptador, proyeccion, hook de mutacion,
  Proximas tomas y regresiones de reintentos/respuesta perdida.
- `frontend/src/features/today/pages`, `features/calendar/pages` y
  `features/treatments/pages`: snapshots por sesion y lectura offline.
- `frontend/src/features/auth/model`: cierre local inmediato, otras pestanas y tests.
- `frontend/src/app/hooks`, `app/layout` y `app/styles.css`: sincronizacion,
  revision de conflictos, confirmacion de logout, update observable y safe-area.
- `frontend/src/shared/pwa`, `main.jsx` y `sw.js`: instalacion, update y avisos
  genericos con tests. `shared/api/client.js`: errores con status y `no-store`.
- `frontend/src/features/notifications`: registro sin espera indefinida,
  permiso explicito, fallback local y tests.
- `frontend/e2e/pwa.spec.js`: recorrido real con datos ficticios, migracion,
  bloqueo por pestana antigua y worker de produccion actualizado.
- README, arquitectura, modelo de datos, instalacion y roadmap: estado y limites.

No se cambian OCR, CIMA, generacion de dosis, modelos de PostgreSQL, migraciones,
Ollama/MCP, infraestructura del scheduler, credenciales ni archivos `.env`.
Backend y frontend ya estan reconstruidos; PostgreSQL y sus volumenes se conservan.
No se ha solicitado ni hecho push. El trabajo del checkpoint 5 se cierra con
su commit aprobado en la rama de refactor; comienza exclusivamente el 6.

## Revision Manual Antes De Aprobar

La app queda en [Hoy](http://localhost:8080/hoy). Usa datos ficticios:

1. Actualiza la PWA desde el aviso; no borres el almacenamiento para actualizar.
2. Crea un tratamiento con varias horas. Abre Hoy, Calendario y Proximas tomas
   online para disponer de esos snapshots.
3. En DevTools > Network, selecciona Offline. Marca una toma, navega y recarga.
   Comprueba su estado y el aviso de cambios pendientes sin necesitar una API.
4. Vuelve a Online. Comprueba que el aviso desaparece, la version aumenta una
   sola vez y `taken_at` refleja la captura, no la hora de reconexion.
5. Para conflicto, marca offline y cambia la misma toma online en otro navegador
   con esa cuenta. Reconecta el primero, abre Revisar cambios y consulta el
   calendario. Descartar local no debe modificar el estado del otro navegador.
6. Deja un cambio pendiente y cierra sesion: debe advertir su perdida. Con
   otra pestana abierta, ambas deben volver al login; IndexedDB debe quedar sin
   claves, cache, mutations ni meta. No pruebes esto con tomas reales pendientes.
7. En Preferencias, activa avisos expresamente. Prueba el aviso, estado bloqueado
   y permiso pendiente. Verifica que no se muestra informacion medica.
8. En Android y iPhone/iPad reales, abre la URL privada HTTPS de Tailscale, instala
   la app, vuelve desde el icono, navega offline y comprueba orientacion, notch,
   safe-area, teclado y barra inferior. **Pendiente de prueba fisica.**
9. Con VAPID configurado y el PC encendido, comprueba un Web Push con la app
   cerrada y un cambio de version ya instalada. **Pendiente de prueba real.**

Quedan para sus checkpoints: OCR/CIMA, reglas avanzadas de calendario/DST,
entregas push por dispositivo, recuperacion y seguridad integral, borrado del
servidor/backups y robustez del asistente. No se inicia ninguna de esas fases aqui.
