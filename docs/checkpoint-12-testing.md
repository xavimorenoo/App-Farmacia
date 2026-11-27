# Checkpoint 12 - Testing De Produccion

Fecha de verificacion: 2026-10-20. Estado: completado y aprobado el 2026-10-21.
CP11 aprobado manualmente y cerrado en `da5d09f`
(`fix: enforce evidence-only local assistant (checkpoint 11)`), sin push.
El usuario autoriza cerrar/commitear el 12 y comenzar el 13 tras revisar su
ejecucion completa y corregir ajustes menores. Sin push.

## Hallazgos

- Existian suites extensas por capas, pero los E2E apuntaban por defecto a la app
  habitual. La integracion SQL dependia de configurar manualmente una base segura.
- Dentro del entorno desechable tambien se separan las bases de pytest y E2E,
  migradas ambas con Alembic, para no mezclar datos de ambas suites. Las fixtures
  actuales esperan tablas migradas y no contienen create_all/drop_all.
- El flujo de receta llegaba a calendario sin demostrar en una sola prueba la
  seleccion CIMA viva y persistencia de una toma confirmada tras reload.
- El aislamiento se probaba en API/SQL, pero faltaba el recorrido combinado con
  dos navegadores/cuentas y login/logout UI.
- Un proxy de actualizacion PWA fijaba el upstream a 8080; ahora usa el baseURL
  temporal verificado. La prueba sigue usando un build real del service worker.
- Permisos/push/camara se simulan en escenarios concretos. No son prueba de
  hardware ni recepcion push del proveedor; se documentan sin equipararlos.

## Cambios Y Arquitectura

Solo testing/configuracion/documentacion. No se cambia backend runtime, OCR,
modelos, logica de tratamientos, dosis, CIMA, asistente, frontend de usuario,
contratos API, dependencias, archivos privados ni esquema SQL.

- `scripts/verify.py`: ejecutor stdlib con proyecto generado, puerto separado,
  claves runtime efimeras, informes fuera del repo y limpieza propia en finally.
- `compose.test.yml`: PostgreSQL 16 tmpfs sin volumen/puerto SQL, imagenes reales,
  migraciones, Nginx y MCP. Sin scheduler que envie a suscripciones sinteticas.
- Protecciones backend: rechaza DATABASE_URL, valida nombre de TEST_DATABASE_URL,
  markers estrictos y opcion de integraciones obligatorias sin skips/xfail.
  Tambien rechaza omisiones en fase de coleccion. Pruebas del propio ejecutor,
  redaccion de claves y limpieza tras fallo simulado.
- Playwright verifica proyecto, origen, etiquetas de contenedor y tmpfs antes de
  crear usuarios. Los generadores OCR usan ese proyecto; no el Compose habitual.
- E2E real de OCR/CIMA sin interceptar respuestas, con pauta ficticia confirmada;
  dos cuentas/contextos reales verifican lectura/mutacion ajena rechazada.
- Perfil full incluye CIMA vivo y Ollama/MCP. Perfil core los excluye con tags
  explicitamente y no se presenta como verificacion completa.

[Matriz por capas, comandos, dependencias y limites](testing.md).

## Verificacion

- Backend final: 319 passed, cero errores/fallos/skips, con PostgreSQL 16,
  Tesseract spa, migraciones, rollback, seguridad y concurrencia. JUnit verificado.
  Incluye 13 contratos de seguridad del propio entorno de pruebas.
- Frontend final: 119 passed en 29 archivos. Build Docker y Vite/Workbox correcto;
  compileall correcto. No hay lint/typecheck configurados.
- E2E final: 48 passed (24 casos x escritorio/movil), cero skips, fallos,
  inesperados o flaky; 8,5 minutos. CIMA, OCR, PostgreSQL, Ollama instalado y MCP
  reales en sus recorridos de integracion. No se simulan esas respuestas para
  convertir un fallo de integracion en exito. Los mocks de permisos/transporte
  se limitan a los escenarios descritos en la matriz.
- Perfil full final: proyecto `app-medica-test-9f660da0c7e0`, todas las etapas
  exit_code=0 y summary.failure=null. Informes locales fuera del repositorio en
  `%TEMP%/app-medica-verification-w1rt3wj8/`: backend.xml, browser-results.json,
  summary.json y capturas/trazas de navegador. Duracion total aproximada 10,6 min;
  no es una promesa de rendimiento ni tiempo fijo en otro PC/modelo.
- Confirmada la retirada de contenedores del proyecto final tras la suite.
  La primera pasada completa tambien paso 48 E2E antes de los refinamientos del
  ejecutor; las cifras finales anteriores corresponden a la version entregada.
- Comprobaciones negativas: Playwright directo sin proyecto temporal y pytest
  con DATABASE_URL ficticia de produccion se rechazan antes de crear datos.
  Puertos habituales/proyecto main rechazados en las pruebas del ejecutor.
- Limpieza CLI probada contra un proyecto temporal interrumpido y luego ya
  inexistente; nunca contra la app habitual. Sin down -v ni limpieza global.
- Montajes efectivos inspeccionados: solo tests, pytest.ini y scripts en lectura;
  `/app/.env` ausente. Servicios habituales saludables, sin reinicios, y volumen
  `app-medica_postgres_data` presente. No se abren sus registros ni credenciales.
- Incidencias del ejecutor corregidas: salida de simbolos de Vite en consola
  Windows legacy y preparacion Alembic de la base SQL separada. Las rondas que
  se interrumpieron no se presentan como verificaciones completas satisfactorias.
- Validacion del usuario 2026-10-21: perfil full `app-medica-test-094e7b63b38a`,
  summary.failure=null y todas las etapas exit_code=0; 319 backend, 119 frontend
  y 48 E2E. Informes `%TEMP%/app-medica-verification-2h2olbyp/`.
- Ajuste menor autorizado: eventos storage/revocacion simulados dentro de await
  act en AuthContext.test.jsx; no cambia AuthProvider. Repetidos 119 tests frontend
  y build correctos, sin la advertencia act del informe manual. No se oculta stderr
  ni se cambian dependencias. Los eventos DOM manuales requieren vaciar las
  actualizaciones antes de afirmar el estado: [React act](https://react.dev/reference/react/act).

## QA De Navegador

Flujo: registro -> imagen sintetica -> Tesseract -> revision -> CIMA vivo ->
tratamiento -> calendario -> tomada -> reload y lectura PostgreSQL.
Browser plugin not available: se usa Playwright/Edge ya configurado en el repo.
No se modifica el diseno aprobado ni se instala otro navegador/dependencia.

| Comprobacion | Evidencia |
| --- | --- |
| Identidad y contenido | URL calendario/fecha, titulo App Medica, heading y fila de toma visibles |
| Overlay y consola | Sin overlay de framework ni errores relevantes de app en el recorrido real; 401 inicial esperado se excluye |
| Interaccion | Toma confirmada sigue tomada tras reload, API devuelve taken_at y fuente OCR/CIMA vinculada |
| Capturas | 1440x900 y 390x844 revisadas: textos legibles, sin recortes/solapes ni overflow horizontal |
| Movil | Estado y acciones por encima de bottom nav; nombre oficial largo envuelto sin tapar botones |

La suite del asistente tambien recorre anchos 1440/1280/1024/768 y
430/390/360/320; no es una auditoria visual exhaustiva de cada ruta a cada ancho.
No se certifica accesibilidad AA ni hardware/camara fisica por estas capturas.

## Revision Manual

1. No cambies tus env ni borres volumenes. Revisa [testing.md](testing.md):
   diferencia full/core, integracion real y simulaciones de APIs del navegador.
2. Desde la raiz, con Docker Desktop y Ollama abiertos, ejecuta:
   `py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest`.
   Instala antes `npm ci` en frontend si faltan dependencias; ajusta Python/modelo
   a los que tienes instalados. No requiere reiniciar la app habitual.
3. Confirma salida sin errores, summary.json sin failure y etapas con exit_code 0.
   Revisa capturas de escritorio/movil en la carpeta temporal indicada. El puerto
   de prueba se cierra al terminar; la app habitual permanece en localhost:8080.
4. En Docker Desktop, confirma que no quedan contenedores del proyecto temporal;
   los habituales siguen activos y el volumen PostgreSQL habitual sigue presente.
5. No interpretes estas suites como garantia de entrega Web Push fisica, soporte
   iOS/Android real, criterio medico o aptitud de produccion. Confirma esos limites.

## Riesgos Y Deuda

- CIMA y Ollama reales pueden fallar o tardar: full lo registra como fallo, no
  inventa respuestas ni reemplaza silenciosamente la integracion por un mock.
- Interrumpir forzosamente el PC/proceso puede impedir finally. Limpieza manual
  solo del proyecto generado, nunca del volumen/base habitual.
- Las trazas pueden contener datos sinteticos y sesiones temporales; no subirlas.
- Edge desktop/mobile emulado no equivale a Safari, iOS, Android ni camara real.
  Web Push fisico, accesibilidad asistiva y MCP Inspector siguen pendientes.
- No se introduce lint/typecheck/porcentaje de cobertura ni CI en este checkpoint.
  Operacion, backups/restauracion, readiness y carga pertenecen al checkpoint 13.
- Advertencias no bloqueantes actuales: deprecacion httpx/TestClient en Starlette
  y opcion inlineDynamicImports de la cadena Vite/Workbox. Requieren seguimiento
  de compatibilidad; no se cambian dependencias por una advertencia en esta fase.
- Las migraciones iniciales conservan la deuda ya documentada de metadata actual;
  estos tests no acreditan todos los upgrades de cualquier version historica.

## Archivos

`compose.test.yml`, `scripts/verify.py`, `backend/pytest.ini`,
`backend/tests/{conftest.py,verification_safety.py,test_verification_safety.py}`,
`frontend/playwright.config.js`, `frontend/e2e/{verify-environment.js,production-journey.spec.js,assistant.spec.js,notifications.spec.js,pwa.spec.js}`,
`frontend/src/features/auth/model/AuthContext.test.jsx`,
README, arquitectura, modelo-datos, roadmap, instalacion-y-pruebas, testing y este informe.

Git: cierre/commit CP12 y comienzo del 13 autorizados el 2026-10-21. Sin push.
No se autoriza commit del 13 ni avanzar a CI sin su propia validacion manual.
