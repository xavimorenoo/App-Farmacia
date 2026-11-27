# Checkpoint 13 - Operacion Y Recuperacion

Fecha inicial: 2026-10-21. Estado: cerrado en `3991c34`, validado por el agente
por delegacion expresa y aprobado por el usuario. Publicado el 2026-10-26 en
`refactor/clean-architecture-production-readiness`. CP12 cerrado en `b54a4d7`.
El 2026-10-31 el usuario autoriza expresamente comenzar el checkpoint 14.

## Confirmacion De Cierre

La repeticion completa del 2026-10-26 sobre el commit final pasa 341 tests backend,
119 frontend, 50 E2E y las 30 etapas operativas: failure=null, todos los codigos
de salida 0, sin skips, unexpected ni flaky. Proyecto
`app-medica-test-90fb818173af`, informes privados fuera del repositorio en
`%TEMP%/app-medica-verification-_7opipco`. El 2026-10-31 se comprueban de nuevo
esos informes y la identidad del commit; no se presenta esa lectura como otra
ejecucion de las suites. En esa confirmacion previa al CP14 no habia cambios
de codigo posteriores a la verificacion.

La validacion delegada descrita abajo cubre el procedimiento con datos sinteticos:
no se necesita modificar una pauta ni restaurar la base personal para cerrar el
checkpoint. TLS/Tailscale, dispositivos fisicos y entrega SMTP/Web Push real
siguen fuera de lo acreditado. No se declaran certificados ni se ocultan.

## Hallazgos

- /api/health no distinguia un proceso vivo de una base inaccesible/incompatible.
- La revision Alembic inicial usa modelos vivos: una base nueva podia depender
  del codigo futuro, aunque las revisiones posteriores fueran explicitas.
- Faltaban limites explicitos del pool y liberacion al apagar, heartbeat y
  cierre cooperativo del scheduler. Su shell de arranque podia interponer senales.
- Los limites del OCR protegian su procesamiento, pero faltaba acotar tambien
  cuerpos JSON/chunked y tiempo de subida antes del parser/autenticacion.
- Habia protecciones de logs/headers de fases anteriores, pero no correlacion
  JSON por request ni HSTS configurable solo para HTTPS. El timeout del proxy
  debia cubrir el presupuesto acotado del asistente sin bufferizar SSE.
- La guia proponia redireccionar un dump binario y restaurar con --clean en la
  base habitual. Eso no es una comprobacion de recuperacion aislada.

## Cambios Y Arquitectura

- GET /health/live y /health/ready en FastAPI/MCP. Ready requiere SELECT 1 y
  version esperada dentro de 3 s; responde un estado generico. CIMA/Ollama no
  son dependencias criticas de calendario/login. /api/health sigue compatible.
  La validacion delegada detecto que devolver una conexion al pool durante una
  interrupcion podia esperar su rollback/cierre y agotar el timeout del proxy.
  La sonda usa ahora una conexion asyncpg propia, con timeout de 1 s por conexion
  y consulta, limite global 3 s y terminate sin esperar limpieza del servidor.
  No consume una conexion del pool de negocio ni mide su ocupacion.
- Snapshot SQL fijo de 0006, hash verificado, bootstrap y stamp fijo atomicos,
  advisory lock para arranques concurrentes y upgrades explicitos posteriores.
  No se modifica ninguna revision ya aplicada ni el esquema de datos vigente.
  Bases pobladas sin version no se adoptan automaticamente.
- SQLAlchemy async: pre-ping, pool acotado/configurable, limites de conexion,
  sentencia/lock y dispose al salir. Backend/MCP/scheduler son procesos distintos.
  [SQLAlchemy async/dispose](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html).
- Worker con heartbeat tecnico sin IDs personales y parada SIGTERM/SIGINT:
  termina la entrega actual y evita reclamar otra; no cambia leases/retries ni
  promete exactly-once. Backend no root, init y tiempo de gracia en Compose.
- Middleware ASGI con limites JSON/MCP 256 KiB, multipart OCR 12 MiB y subida
  30 s; conserva el limite propio OCR de 10 MiB. Respuestas SSE no bufferizadas.
  X-Request-ID generado por servidor, no-store y logs JSON por lista permitida,
  sin URL real/query/body/identificadores clinicos ni excepciones crudas.
- Nginx sin access logs, timeouts explicitos, CSP/nosniff/frame/referrer y HSTS
  opcional mediante template. HTTP localhost no recibe HSTS. Rotacion Docker
  local 10 MB x 3 por servicio. No cambia el diseno visual ni logica medica.
  La validacion de recreacion detecta tambien el upstream fijado a una IP vieja:
  ahora usa zona compartida y resolve mediante el DNS interno de Docker, para
  recuperar el acceso al backend sin necesitar reiniciar el frontend.
- scripts/database.py usa streams binarios, manifiesto SHA256 y destino nuevo
  UUID para restaurar. Rechaza sobrescritura y rutas dentro del repo. Solo copias
  de confianza; el hash no cifra ni autentica. No promociona/restaura in-place.
- scripts/verify.py prueba copia/restauracion de usuario/tratamiento/dosis
  sinteticos, configuracion HSTS y worker desactivado sin tocar el volumen real.

[Decision de bootstrap/recuperacion](adr/0006-operational-bootstrap-and-recovery.md)
y [procedimiento operativo completo](operacion-y-recuperacion.md).

## Verificacion

- Resultado final de cierre: **341 backend, 119 frontend y 50 E2E** correctos;
  cero skips, fallos, unexpected o flaky. Las 30 etapas tienen exit_code=0 y
  summary.failure=null. Proyecto app-medica-test-5673de72e4a8; evidencias locales
  %TEMP%/app-medica-verification-lg_mfl0y. Incluye las dos correcciones finales,
  build/compileall, outage/recovery PostgreSQL, recreacion de API/MCP sin reiniciar
  frontend, restauracion sintetica, HSTS y salida limpia del worker. Cero
  contenedores temporales tras cleanup. E2E tarda 10 min en esta pasada; no es
  una promesa de rendimiento. Capturas desktop/movil revisadas sin regresion UI.
- Revision final del indice: el snapshot generado aun no trackeado tenia espacios
  finales. Se normalizan mecanicamente antes de su primer commit y se actualiza
  su hash, sin cambiar DDL ni revisiones historicas. Despues pasan 30 regresiones
  PostgreSQL/operaciones/seguridad del ejecutor, incluidas comparacion de esquema,
  rollback y bootstrap concurrente. Proyecto app-medica-test-54ebbce67ca1;
  informe %TEMP%/app-medica-verification-htkbiypm/baseline-final.xml. Limpieza
  comprobada y git diff --cached --check correcto. La primera invocacion focalizada
  fue rechazada por faltar RUN_REAL_OCR; se repite con todos los requisitos del
  ejecutor activos, sin deshabilitar protecciones. Un timeout del revisor de
  permisos no llego a ejecutar otro intento; no se cuenta como prueba realizada.
- Resultado anterior a la delegacion: **338 backend, 119 frontend y 50 E2E** correctos; cero skips,
  fallos, unexpected o flaky. Build Docker/Vite/Workbox, compileall y diff --check
  correctos. Las 24 etapas terminan en 0; summary.failure=null.
  Proyecto app-medica-test-b26ab8f74644, informes fuera del repo en
  %TEMP%/app-medica-verification-86v35_v8. Incluye guardia final de cero contenedores,
  restauracion sintetica verificada y worker exit_code=0/OOMKilled=false.
  E2E tarda 8,3 minutos en esta ejecucion, no es una promesa de rendimiento.
- Primera pasada completa: 337 backend, 119 frontend y 50 E2E (25 x desktop/movil)
  correctos, cero skips/fallos. Build Docker/Vite/Workbox y compileall correctos.
  PostgreSQL16/Tesseract/CIMA vivo/Ollama instalado/MCP reales en sus recorridos;
  permisos y transporte push siguen controlados como documenta testing.md.
- Proyecto inicial app-medica-test-fb0f3ffacda0, summary.failure=null; informes
  %TEMP%/app-medica-verification-tyrc108n. La inspeccion posterior detecto un
  scheduler opcional parado que Compose no retiraba con el perfil desactivado.
  Se retiro solo ese contenedor, se corrigio la limpieza incluyendo operations
  y se anadio guardia de contenedores restantes y prueba negativa. No era un
  fallo de la app ni de su base, y el primer summary no acreditaba ausencia de
  ese contenedor. La pasada final anterior repite la suite completa con el ajuste.
- La siguiente ejecucion, app-medica-test-34f13e70a0f6, detecto una prueba de
  rate limiting que cruzo el cambio de minuto entre 12 intentos y el siguiente.
  Se fija exclusivamente el reloj del adaptador HTTP en las tres pruebas de
  presupuesto, sin cambiar ventanas, limites ni confianza del proxy en runtime.
  El fallo no se transforma en skip/retry ni se presenta como pasada completa.
  Su limpieza ya verifico ausencia de contenedores temporales.
- Pruebas PostgreSQL nuevas: dos inicializaciones concurrentes, rollback DDL y
  liberacion del lock tras fallo, schema diff sin diferencias, base sin version
  rechazada, version ajena no ready y 0006 -> 0005 -> 0006 preservando usuario.
- El backup sintetico se restauro mediante pg_restore; las tres filas estan
  presentes en la base generada, despues eliminada. No se lee la base habitual.
- Worker healthy con VAPID vacio y SIGTERM sale 0 sin OOM. No es recepcion push.
- nginx -t acepta template con max-age=31536000. E2E comprueba CSP y ausencia de
  HSTS en HTTP; no se acredita HTTPS/Tailscale con esa comprobacion sintactica.
- La imagen de backend ejecuta id como uid=100(appmedica), no root. Compose
  habitual valida con .env.example/config --quiet sin leer ni imprimir env real.
  Los servicios habituales siguen activos sin reinicios y el volumen
  app-medica_postgres_data sigue presente; no se consulta su contenido.
- No hay lint/typecheck configurados; no se introduce CI ni se actualizan
  dependencias para silenciar advertencias de terceros.

## QA De Navegador

No hay cambio de pantallas. Se reutiliza Playwright/Edge del proyecto porque
Browser plugin no esta disponible; no se instala otro navegador. Capturas reales
del recorrido OCR -> revision -> CIMA -> tratamiento -> tomada persistente
revisadas en 1440x900 y 390x844: nombre largo envuelto, estado/acciones legibles,
sin solape con la navegacion movil ni overflow horizontal. Los E2E verifican
navegacion del asistente, stream, offline, conflictos y autenticacion existentes.
No se certifican accesibilidad AA, Safari ni camara/dispositivos fisicos.

## Validacion Delegada De Cierre

El usuario encarga expresamente al agente seguir el informe y la guia, validar,
hacer el commit CP13 y detenerse antes del 14. No se presenta esa delegacion como
una prueba humana de hardware ni como autorizacion para cambiar datos medicos.

- Se repite el perfil full. La primera repeticion mantiene 338 backend,
  119 frontend y 50 E2E correctos: app-medica-test-be2104fbd5f5,
  %TEMP%/app-medica-verification-4llt1q7u. Es anterior al ajuste de readiness;
  no acredita por si sola la version final corregida.
- Ademas se usa docker-compose.yml real, con override efimero: proyecto/imagenes
  propios, PostgreSQL tmpfs, sin puertos SQL/API, sin volumen persistente,
  credenciales generadas y .env.example explicito. La instalacion habitual no
  se reinicia ni se lee su base o .env. No se restaura una copia real.
- Se detecta y corrige el bloqueo real de readiness durante docker pause de
  PostgreSQL. La misma prueba verifica recuperacion sin perder datos sinteticos.
  El ejecutor full incorpora ya pause/unpause, live=200, ready=503 antes de 4 s,
  y recuperacion a 200. finally siempre reanuda solo la base temporal propia.
- Regresiones nuevas: sonda propia terminada tanto tras exito como timeout, sin
  esperar close/rollback; reanudacion de la base aunque falle la comprobacion.
  26 tests focalizados correctos antes de la ultima suite completa.
- La rotacion sintetica descubre ademas que el proxy no resolvia de nuevo el
  nombre backend tras sustituir su contenedor. Se configura upstream con zone,
  resolve y resolver Docker de validez corta. El full tambien recrea API/MCP y
  comprueba readiness sin sustituir el contenedor frontend.
  La recreacion de la suite puede conservar la IP; la prueba operativa adicional
  siguiente fuerza que cambie para acreditar especificamente esa recuperacion.
- Recorrido operativo del Compose habitual completado con proyecto
  app-medica-test-68a27d2d597c y summary.failure=null; informe local en
  %TEMP%/app-medica-cp13-operations-2qud8jyp. Incluye registro/pauta ficticios,
  omision que actualiza Today, CIMA vivo, reinicios conservando esos datos,
  backup/restore mediante la CLI con destino aislado y rotacion PostgreSQL/JWT.
  El bearer anterior queda rechazado y un login posterior recupera los datos.
- La prueba DNS reserva la IP liberada del backend con un contenedor sin datos
  dentro de la red propia. El backend recibe necesariamente otra IP, y el
  frontend original recupera /health/ready y /api/treatments sin reiniciarse.
  La reserva y todos los contenedores/volumenes temporales quedan retirados.
- Se comprueba el header HSTS servido y la ausencia de email, bearer y marcador
  medico sintetico en los logs; Nginx construido es 1.31.7. HSTS probado por HTTP
  no acredita TLS/Tailscale. El guion y dumps son temporales, fuera del repo;
  nunca se incluyen credenciales ni copias en el commit.
- Limites sin alterar: sin TLS/Tailscale real, sin envio Web Push fisico ni SMTP
  real, sin cambio de claves verdaderas ni recuperacion/promocion de datos reales.

La implementacion de terminate y los timeouts de conexion/operacion se apoyan en
la [API oficial de asyncpg](https://magicstack.github.io/asyncpg/current/api/index.html#asyncpg.connection.Connection.terminate).
Usar una sonda independiente es una decision operacional de este proyecto.
La resolucion dinamica con zone/resolve sigue la
[documentacion de Nginx](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#server);
requiere Nginx open-source 1.27.3 o posterior, como la imagen usada/verificada.

## Revision Manual

1. Revisa [operacion y recuperacion](operacion-y-recuperacion.md). No necesitas
   editar env: las nuevas opciones tienen default; no se muestran tus secretos.
2. Con Docker Desktop y Ollama abiertos, desde la raiz ejecuta:
   `py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest`.
   Revisa summary.failure=null, todas las etapas 0 y la comprobacion final de
   ausencia de contenedores temporales. Ajusta Python/modelo si fuera necesario.
3. Para probar la instalacion habitual, haz antes tu copia privada de confianza
   siguiendo la guia (no la adjuntes). Despliega solo cuando aceptes esa ventana:
   `docker compose --env-file .env up -d --build --wait backend mcp frontend scheduler`.
   No uses down -v. Se conserva la base actual en su revision.
4. Ejecuta `curl.exe --fail http://localhost:8080/health/live` y despues /health/ready:
   ok/ready, 200, sin detalles internos. `docker compose ps` debe mostrar health.
   Backend/MCP usan readiness; scheduler puede estar healthy sin enviar si VAPID
   esta vacio. Comprueba tambien Preferencias si tienes push configurado.
5. En localhost:8080 prueba login, tu calendario, una omision reversible, CIMA y
   Asistente. Hoy debe refrescarse; cambia de pagina durante chat sin bloquearla.
   No cambies una pauta real solo para probar. Comprueba que aparecen tus datos
   existentes sin adjuntar capturas con datos medicos ni correos.
6. Si pruebas una restauracion real, usa restore-check en la base generada y con
   almacenamiento privado; no uses --keep salvo un plan de recuperacion revisado.
   No publiques dumps/manifiestos. Una copia antigua puede reintroducir borrados.
7. Solo si usas HTTPS Tailscale: configura COOKIE_SECURE/origen/HSTS como indica
   la guia y comprueba el header en esa URL real. No marques este punto como
   verificado si solo has usado HTTP localhost.

## Limites Y Deuda

- La base normal y .env privados no se inspeccionan ni modifican en la suite.
  No se automatiza una recuperacion/promocion real ni reaplicacion de supresiones.
- Falta politica operativa de backup cifrado, retencion, custodia y alertas. La
  prueba sintetica no sustituye ensayos autorizados de recuperacion real.
- El rol POSTGRES_USER de la instalacion actual tiene privilegios elevados;
  separar roles runtime/migrador/backup sigue pendiente para un despliegue mayor.
- La cadena de proxies y rate limits de borde no se redefine. Auth sigue usando
  presupuestos compartidos PostgreSQL; clientes de un proxy pueden compartir IP.
- Readiness no certifica CIMA, modelo, calidad OCR, TLS o entrega push. No hay
  prueba de carga sostenida, intrusion, certificacion legal/clinica o auditoria AA.
- Imagenes base sin digest fijo y advertencias Starlette/httpx, Alembic
  path_separator y Workbox inlineDynamicImports siguen para seguimiento. No se
  cambian versiones de dependencias ni se declara compatibilidad no probada.
- CI/lint/formatting se reservan al siguiente checkpoint, aun no iniciado.

## Archivos Modificados

- Runtime: backend/app/api/operations.py, core/config.py, core/security.py,
  core/observability.py, db/session.py, main.py, mcp_app.py,
  infrastructure/operations/*, operations.py, workers/* y
  application/notifications/delivery.py.
- Despliegue: backend/Dockerfile, backend/alembic/env.py, snapshot SQL 0006,
  docker-compose.yml, compose.test.yml, frontend/Dockerfile, frontend/nginx.conf,
  .env.example y backend/.env.example. No hay cambios de env privados.
- Herramientas/tests: scripts/database.py, scripts/verify.py,
  tests/{test_operations,test_operations_postgres,test_database_tools},
  tests/{conftest,test_security_configuration,test_verification_safety,test_account_security_regressions} y
  frontend/e2e/operations.spec.js.
- Documentacion: README, arquitectura, modelo-datos, roadmap, instalacion-y-pruebas,
  security, privacy, testing, ADR0006, guia operativa y este informe.

Git: CP12 cerrado en b54a4d7; CP13 cerrado en 3991c34 y publicado el 2026-10-26.
La indicacion explicita del 2026-10-31 autoriza iniciar el checkpoint 14.
