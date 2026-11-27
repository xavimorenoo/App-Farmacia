# Checkpoint 14 - CI Y Calidad

Fecha inicial: 2026-10-31. Validacion local y remota: 2026-11-01. Estado: aprobado,
validado y cerrado. Version final `982f19940b14c2f00affad25c3fd0ae05fd84f80`,
integrada en main por autorizacion posterior del usuario el 2026-11-01.
CI final de main correcto.
La implementacion inicial se publico en `9ffbf2a`; la cronologia siguiente conserva
sus comprobaciones y ajustes, no indica que el cierre siga pendiente.
CP13 cerrado en `3991c34`, cierre documental en `90f519b`.

## Alcance

- GitHub Actions con jobs separados de calidad y verificacion de codigo real.
- Ruff fijado: lint/formato sobre Python, tests y scripts. La normalizacion es
  mecanica; no cambia contratos HTTP, pautas, usuarios, SQL ni el OCR existente.
- ESLint 10 soportado con JSX nativo, globals por navegador/worker/Node y reglas
  hooks. No se anade un plugin JSX incompatible ni una nueva libreria de UI.
- AST independiente: domain sin frameworks/adapters; application sobre ports y
  domain. Imports relativos y llamadas dinamicas directas comprobados. Pruebas
  negativas contra dependencias externas. No es un control contra codigo hostil.
- Edge sigue por defecto en Windows. Chromium seleccionable reproduce el perfil
  de CI sin exigir Edge en Linux. La CLI limita las opciones de navegador.
- Todos los E2E que llaman CIMA/Ollama quedan etiquetados. Core los excluye de
  forma explicita; full sigue ejecutando todos, sin simular un resultado oficial.

## Ajustes Menores Detectados Por Lint

- AuthContext estabiliza activateUser con useCallback y declara su dependencia
  en el contexto memoizado; conserva los mecanismos de aislamiento y logout.
- La baja Web Push intenta desvincular el backend y siempre cancelar la
  suscripcion local, conservando el error de servidor si la baja local funciona.
  Evita lanzar desde finally y verifica tambien fallo de unsubscribe nativo.
- La expresion de rechazo de controles en enlaces oficiales es intencional y
  conserva una excepcion ESLint puntual documentada. No se debilita esa validacion.
- Imports realmente inutilizados retirados; ChatServiceError declara su export
  de compatibilidad y el registro de metadata SQL conserva un noqa justificado.
- La preparacion del perfil core descubre un fallo de portabilidad: npm.cmd
  interpreta el pipe de --grep-invert como un comando Windows. El filtro pasa a
  Playwright config con perfil validado e inyectado por el ejecutor, sin regex
  en argumentos del shell. Tests verifican core/full y rechazo de perfil invalido.

## Arquitectura Y Seguridad

Sin dependencias de calidad en la imagen backend de produccion. Sin typecheck
global con exclusiones artificiales. No hay migracion de datos ni env nuevo.
Se mantiene intacto el snapshot de CP13 y las revisiones Alembic historicas.

Actions usa solo contents:read, checkout sin credenciales persistidas, acciones
por SHA e imagen actionlint por digest. Runners hospedados efimeros, sin secretos
de la app ni acceso a la tailnet. No despliega, publica imagenes, ejecuta en el PC
ni sube informes crudos/dumps como artifacts. No usa pull_request_target.

## Verificacion

- Instalacion limpia npm ci, sin incompatibilidades de peer en el lockfile final.
- Ruff lint y formato: correctos, 139 archivos Python formateados o ya conformes.
- AST del repositorio y actionlint de workflow: correctos.
- ESLint: correcto, cero avisos.
- Sondas negativas por stdin: JSX no definido, hook condicional y nombre Python
  no definido producen el error y exit 1 esperado. No crean archivos ni se
  contabilizan como fallos de la app.
- Primera suite frontend: 120 tests correctos en 29 archivos.
- Full Edge: 354 backend, 120 frontend y 50 E2E correctos (8 minutos E2E), sin
  skips, unexpected ni flaky. Las 30 etapas terminan en 0 y failure=null. Proyecto
  `app-medica-test-df5ad025f1fa`, informes privados en
  `%TEMP%/app-medica-verification-ekhj9ukp`. Incluye backup/restore sintetico,
  outage/recovery, recreacion API/MCP sin reiniciar frontend, HSTS sintactico y
  worker con salida 0/sin OOM. Limpieza final sin contenedores propios.
- Esta pasada full es anterior al ultimo ajuste de filtro Windows y a sus tres
  tests de configuracion; no es una ejecucion final de esos tres tests nuevos.
  La aplicacion, esquemas y logica medica no cambian con ese ajuste del ejecutor.
- Playwright CLI real con el filtro corregido lista exactamente 42 tests core.
  Los tres tests unitarios de core/full/perfil invalido pasan. Su primera version
  cargaba todo Playwright y excedio 5 segundos bajo carga: se aisla solo defineConfig
  en la prueba unitaria, sin aumentar timeout ni introducir skips/retries. La CLI
  y los E2E siguen usando Playwright real, no ese mock.
- Primer core/Chromium: 354 backend y 123 frontend correctos; 38/42 E2E, cuatro
  fallos y cero skips. Proyecto `app-medica-test-94a41b5c9721`, informes en
  `%TEMP%/app-medica-verification-bae45yfh`. No se presenta como una pasada verde;
  su limpieza comprobo ausencia de contenedores propios.
- Dos fallos eran el segundo login del calendario: la traza confirma HTTP 429,
  no un problema de aislamiento/credenciales. El test espera la ventana solo ante
  429 y repite una vez, como el registro existente; cualquier otro error sigue
  fallando. No se desactiva ni amplia el rate limit de la app.
- Los otros dos eran permisos de la camara virtual en headless shell Chromium:
  una pagina sintetica reproduce getUserMedia NotSupportedError; anadir el flag
  --use-fake-ui-for-media-stream junto al dispositivo ficticio devuelve un track.
  Solo se configura el lanzador de esos tests, no se mockea la captura nativa,
  cambia el OCR o se alteran permisos reales. La prueba de denegacion se conserva.
- Segunda pasada core, proyecto `app-medica-test-50d418740464`, falla antes de
  E2E con 353/354 backend: la prueba heredada test_upcoming_doses_and_due_notifications
  mezclaba date.today() UTC del contenedor con hora Europe/Madrid. La cercania a
  medianoche expone una dosis del dia anterior, correctamente caducada por la app.
  Informes en `%TEMP%/app-medica-verification-cllmtfnh`, limpieza completada.
- Se fija el reloj solo de ese test API mediante su dependencia y se parametrizan
  mediodia UTC y 23:30 UTC (ya otro dia en Madrid), con fechas locales explicitas.
  No se altera el reloj del runtime ni la caducidad de recordatorios.
- Tercera pasada core, proyecto `app-medica-test-ca8df7be375c`: 355 backend,
  123 frontend y 41/42 E2E correctos; cero skips. Informes en
  `%TEMP%/app-medica-verification-aqz2q42f`. Camara virtual y segundo login ya
  pasan en ambos viewports. El unico fallo es HTTP 429 en erase de la cuenta
  sintetica del asistente, despues de comprobar correctamente la navegacion.
  Limpieza Docker completada. No se cuenta esa suite como correcta.
- Se auditan las peticiones de credenciales E2E: erase era la unica llamada
  directa pendiente sin espera. Se aplica la misma espera de 61 s, una sola vez
  y solo ante 429, conservando la exigencia de respuesta 204. Sin cambiar limites
  del backend, falsear IPs, omitir casos ni activar retries de Playwright.
- La siguiente ejecucion (`app-medica-test-fbe6567dce30`, informes en
  `%TEMP%/app-medica-verification-hop9jtcp`) queda interrumpida sin summary ni
  resultado global; al reanudar sus cuatro contenedores estaban detenidos en 255.
  Se retiran mediante --cleanup del proyecto exacto, con comprobacion de ausencia.
  No se presenta como pasada completa ni se atribuye la interrupcion a la app.
- Su log parcial acredita 355 backend y 123 frontend, pero muestra un 429 al
  confirmar el borrado desde la UI movil. Se prepara tambien ese recorrido para
  esperar una ventana solo ante 429 y volver a pulsar una vez. Conserva la prueba
  de clave incorrecta (401), borrado correcto (204), logout y limpieza offline.
  Se espera el resultado visible de la UI, incluyendo su refresh de sesion ante
  401, no solo la primera respuesta HTTP. No hay cambios de runtime.
- El borrado UI ahora espera el resultado visible y el ultimo status de DELETE,
  incluido el reintento de autenticacion de la app tras una clave incorrecta.
  Solo repite el gesto ante 429; mantiene asserts 401/204 y el resto del recorrido.
- **Resultado final core/Chromium: 355 backend, 123 frontend (30 archivos) y
  42 E2E correctos**, cero skips, unexpected o flaky. Las 30 etapas terminan
  en 0 y summary.failure=null. Proyecto `app-medica-test-325efbe34dd5`, informes
  privados en `%TEMP%/app-medica-verification-_x1yyssq`. E2E tarda 5,7 minutos
  en esta pasada, no es un compromiso de rendimiento.
- El resultado final incluye build Docker/Vite/Workbox, compileall, copia y
  restauracion sintetica, live=200/ready=503 durante pausa PostgreSQL y recuperacion,
  recreacion API/MCP manteniendo Nginx, template HSTS, worker healthy/salida 0
  sin OOM y comprobacion final de cero contenedores propios.
- Ruff/ESLint y actionlint correctos. El hash SQL sigue siendo
  `85a873fa08e5f7ea9e55a16a9649ee9e06a6993f0e7e3925f0509f5c6f0ed643`.
  No se modifica main, el remoto ni ningun env/dato habitual.

QA: Browser plugin no disponible, se usa Playwright/Edge del proyecto. Capturas
reales del recorrido confirmado en 1440x900 y 390x844 revisadas: nombre largo
envuelto, estados/acciones legibles y barra inferior sin solape. Los controles
de navegacion, errores y consola forman parte de E2E. No cambia el diseno ni se
certifica accesibilidad AA, Safari o camara fisica.

## Evidencia Remota De Cierre

Se publico la implementacion en `refactor/clean-architecture-production-readiness`
de `xavimorenoo/App-Farmacia`, destino canonico del remoto historico app-medica.
Se verifico la ejecucion real mediante la interfaz autenticada de GitHub, no por
inferirla de los resultados locales:

- Actions #1,
  commit `9ffbf2ad32195804dfdd965e3683df5d9a24f3d0`: Success, 11 min 3 s.
- Lint, format and architecture:
  correcto, 27 s.
- PostgreSQL, OCR, PWA and desktop/mobile E2E:
  correcto, 10 min 28 s; 355 backend, 123 frontend en 30 archivos y 42 E2E
  Chromium correctos. Build Vite/Workbox correcto, 41 entradas de precache.
- Entorno remoto `app-medica-test-cf05eea016da`: datos sinteticos y PostgreSQL
  temporal. Backup binario restaurado y base de restauracion retirada;
  live=200/ready=503 durante pausa y recuperacion a ready=200. API/MCP recreados
  manteniendo Nginx; template HSTS valido. Worker sin push healthy, salida 0 y
  sin OOM. Retirada del proyecto y comprobacion de ausencia de contenedores propios.
- No se han configurado secretos de la app ni acceso del runner al PC. El perfil
  remoto es core: no acredita CIMA vivo, Ollama, TLS, camara o Web Push fisicos.

El cierre documental referencia esta ejecucion de implementacion. Su publicacion
vuelve a ejecutar el workflow normal; no se omiten checks ni se usa skip ci.

### Seguimiento De La Publicacion

- El cierre documental `f32317d` desencadena
  Actions #2:
  calidad correcta, 355 backend y 123 frontend correctos, pero 41/42 E2E.
  Falla el recorrido de captura sintetica de receta en desktop. Se limpia el
  proyecto `app-medica-test-58144bab89c9`; no se presenta esta pasada como verde.
- El runner publicaba solo las ultimas 12 lineas de cada etapa, que en este caso
  contienen adjuntos y el nombre del test, no su asercion. No es posible deducir
  de ese extracto la causa exacta, ni recuperar la traza privada del runner retirado.
- La prueba de camara comprobaba el formulario con el timeout de asercion antes
  de esperar a que terminase el OCR, a diferencia de la prueba de subida. Se
  sincroniza con la respuesta HTTP real, exige exito y source_type=camera antes
  de comprobar los campos y la liberacion del stream. No se cambia el runtime ni
  se sustituyen resultados OCR. Tampoco se anaden sleeps ni se habilitan retries.
- Se anaden coordenadas de fallo estructuradas del JSON Playwright: archivo de
  test, linea y categorias cerradas de estado/asercion/timeout. Nunca se imprimen
  nombres de usuario, valores esperados/recibidos, tokens, mensajes ni stacks.
  Dos tests negativos comprueban la redaccion y el rechazo de nombres no validos.
- La nueva verificacion del tip es obligatoria para el cierre. El verde de #1
  no sustituye el resultado del commit que incorpora estos ajustes.
- La primera comprobacion local del ajuste (`app-medica-test-82de57004445`,
  informes privados `%TEMP%/app-medica-verification-6mox9anc`) detecta una asercion
  nueva incorrecta: se esperaba image cuando el contrato de captura es camera.
  Se corrige la asercion, no el endpoint. No se cuenta esa pasada como correcta.
- La repeticion corregida (`app-medica-test-ea151322e137`, informes privados
  `%TEMP%/app-medica-verification-do8gbfpw`) pasa: 357 backend, 123 frontend,
  42 E2E Chromium sin skips, unexpected o flaky, build y 30 etapas en 0.
  Backup/restore, recuperacion, worker y limpieza completos; failure=null.
- Actions #3,
  commit `937ac55`: la camara ya pasa en ambos viewports, pero falla la prueba
  de actualizacion PWA de escritorio (41/42 E2E). El nuevo diagnostico situa el
  fallo en pwa.spec.js:225, donde se consulta el worker despues de pulsar actualizar.
  El proyecto temporal `app-medica-test-432dee0fc9b4` se retira correctamente.
- La activacion de Workbox recarga el documento. El test comprobaba primero una
  cabecera que tambien existe antes de la recarga, y podia ejecutar page.evaluate
  durante la destruccion del contexto anterior. Se exige esperar el evento load
  de la recarga iniciada por el boton antes de consultar el worker. Se mantienen
  las aserciones de consentimiento, worker waiting, usuario y URL conservados.
  No se cambia el codigo PWA ni se anaden reintentos automaticos.
- El clasificador de diagnostico pasa a leer solo la cabecera del error, no el
  fragmento de codigo adjunto, que podia mencionar otra asercion cercana. Anade
  categorias cerradas navigation/closed y tres casos negativos de comprobacion.
  No se publica el texto de error ni se presenta la categoria anterior como una
  prueba concluyente de la causa. El cierre sigue exigiendo un CI verde del tip.
- La validacion focalizada preliminar (`app-medica-test-4075baeb6979`, informes
  `%TEMP%/app-medica-verification-ntt6skd5`) pasa 360 backend y 123 frontend, pero
  el filtro de titulo anclado no selecciona E2E. Se limpia el entorno; no se cuenta
  como verificacion de navegador. La seleccion corregida update.*waits lista
  exactamente seis casos: tres repeticiones en cada viewport, sin retries.
  Esa pasada focalizada no sustituye los 42 E2E core exigidos en Actions.

## Validacion Delegada Y Revision Posterior

Las instrucciones locales de [CI](ci.md) y [testing](testing.md) se verifican con
datos sinteticos, no con la cuenta personal ni alterando una toma real. Se
comprueban login, OCR/PDF/manual, calendario, offline/conflictos y permisos
controlados mediante los E2E del proyecto. No se rehace el diseno aprobado.

La comprobacion de los dos jobs del mismo commit en Actions queda completada.
Configurar checks obligatorios en main es una accion administrativa posterior,
no realizada ni necesaria para afirmar que esta ejecucion paso. No se cambia la
proteccion de ramas ni se fusiona main sin autorizacion. Los limites de dispositivos fisicos,
TLS/Tailscale, SMTP y Web Push real no se presentan como aprobados por el agente.

## Ultimo Checkpoint Del Plan

El 14 es el ultimo del plan de refactor aprobado. No hay un CP15 implicito.
Quedan operacion de backups cifrados/retencion/supresiones, roles PostgreSQL minimos,
lock Python/digests de runtime y comprobaciones fisicas. Son trabajo posterior
con alcance y aprobacion propios, no errores que se oculten para cerrar el plan.

## Archivos

- .github/workflows/quality.yml, ruff.toml, requirements-quality.txt.
- scripts/check_architecture.py y test_core_architecture.py; test de navegador
  en test_verification_safety.py y CLI verify.py.
- frontend/eslint.config.js, package.json/lockfile, playwright.config.js y
  verificationConfig.test.js; etiquetas de dos E2E y preparacion en calendar,
  camera-access, assistant y account-security. AuthContext, sourceUrl y
  NotificationPreferences/tests.
- Formato mecanico de backend/app, backend/tests, alembic/env.py y scripts.
- README, arquitectura, instalacion, testing, roadmap, ci y este informe.

Git final: CP14 publicado y validado en `982f199`, con 360 backend, 123 frontend,
42 E2E core y build correctos en Actions #4.
Tras autorizarlo el usuario, main se actualizo por fast-forward al mismo SHA y
Actions #5
termino correctamente. CP13 ya cerrado. No se cambia origin ni se inicia una fase nueva.
