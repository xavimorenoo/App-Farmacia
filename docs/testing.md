# Estrategia De Pruebas

Checkpoint 12, ampliado con operacion en CP13 y CI en CP14. Las pruebas verifican contratos y regresiones; no certifican
seguridad, cumplimiento legal, entrega de avisos ni correccion clinica.

## Ejecucion Completa Y Aislada

Requisitos: Docker Desktop arrancado, Python 3.12 o posterior, Node compatible con
el proyecto (22.13+), dependencias frontend instaladas y Microsoft Edge.
Ollama debe estar abierto con un modelo local que soporte tools y salida estructurada.
No uses datos de pacientes. No necesitas copiar ni cambiar tus archivos `.env`.

Desde la raiz, tanto en CMD como PowerShell:

```text
cd frontend
npm ci
cd ..
ollama list
py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest
```

Sustituye el modelo por uno realmente instalado, sin descargar otro por obligacion.
Si tu Python tiene otra version, ajusta `py -3.12` o usa `python`.
El ejecutor genera un proyecto `app-medica-test-<id>`, un puerto localhost libre,
contrasena PostgreSQL, clave JWT y par VAPID exclusivos para esa ejecucion.
Publica la URL y la carpeta temporal de informes, nunca las claves.

`compose.test.yml` es independiente: no se combina con `docker-compose.yml`, no
incluye `env_file`, Adminer ni volumenes persistentes. El scheduler de CP13 solo
se activa tras E2E, con VAPID vacio, para heartbeat/parada. PostgreSQL 16
usa tmpfs; ningun puerto de base de datos se publica. Backend/MCP y Nginx usan el
codigo y builds de produccion, con autenticacion real. Las migraciones se ejecutan
antes de las pruebas. No se desactiva el rate limiting: los E2E esperan un 429.
Solo se montan tests, pytest.ini y scripts en lectura; no se monta todo backend
ni sus archivos `.env`. El codigo de aplicacion procede de la imagen construida.
Pytest SQL usa `app_medica_test_repositories`; los E2E usan
`app_medica_verification`, creada por Alembic. Las fixtures SQL manipulan datos
sinteticos solo en su base tambien migrada. Ninguna suite
backend se ejecuta contra la base del navegador. Ambas viven en el mismo tmpfs
temporal; se comprueba que la base E2E no tenga usuarios de tests de repositorio.

Secuencia: build Docker, claves efimeras, arranque/healthchecks, inspeccion de
propiedad y tmpfs, pytest PostgreSQL/OCR/migraciones, compileall, Vitest, build
Vite/Workbox y Playwright Edge en 1440x900 y 390x844. CP13 anade copia/restauracion
binaria de registros sinteticos, pausa/reanudacion de PostgreSQL con ready=503
acotado y recuperacion, reemplazo API/MCP sin reiniciar Nginx, nginx -t con HSTS
y heartbeat/SIGTERM del worker.
`full` falla si falta una
integracion, una prueba falla o hay tests omitidos; no convierte skips en exito.
No ejecuta el smoke operativo opcional del asistente: Ollama/MCP reales se cubren
en Playwright. Los casos operativos por ruta siguen siendo diagnostico adicional.

Al terminar, incluso con fallo controlado o interrupcion, intenta `down` sobre
su propio proyecto, incluido el perfil opcional operations. Verifica tambien
que no quede ningun contenedor propio. No usa `down -v`, no elimina imagenes ni toca el volumen
`app-medica_postgres_data`. Matar el proceso/PC puede impedir la limpieza; en ese
caso usa solo el nombre **exacto generado** que aparece en el informe:

```text
py -3.12 scripts/verify.py --cleanup app-medica-test-ID_GENERADO
```

No copies literalmente `ID_GENERADO`. No ejecutes esa limpieza contra `app-medica`.
El comando valida el prefijo/identificador y usa placeholders solo para parsear
el Compose de baja; no arranca servicios ni necesita las claves desaparecidas.
Las imagenes de build pueden quedar en Docker; no contienen la base tmpfs ni las
claves runtime. No se aplica limpieza global de Docker.

## Perfiles Y Diagnostico

```text
py -3.12 scripts/verify.py --profile core --ollama-model lfm2.5-thinking:latest
```

`core` ejecuta todas las suites backend (incluidos PostgreSQL, OCR y migraciones)
y frontend, pero excluye explicitamente todos los E2E que consultan CIMA u Ollama:
`@local-llm` y `@live-cima`. En CP14 se etiquetan tambien los recorridos historicos
de receta/manual que buscaban coincidencias. No se convierten en mocks ni skips;
siguen ejecutandose en `full`. `core` no demuestra la integracion del modelo o
el recorrido CIMA real y no sustituye `full`. Docker/npm necesitan red para
instalar o construir si no hay cache. No se usa retry automatico de tests.

GitHub Actions usa `--profile core --browser chromium`; en Windows el navegador
por defecto sigue siendo Edge (`--browser msedge`). Para reproducir el perfil CI:

```text
cd frontend
npx --no-install playwright install chromium
cd ..
py -3.12 scripts/verify.py --profile core --browser chromium
```

`--port 3280` permite elegir otro puerto libre; se rechazan 8080, 8081, 8001,
5432 y 5173. `--ollama-url` ajusta la URL vista **desde Docker**; en Windows el
valor por defecto es `http://host.docker.internal:11434`, no localhost del contenedor.
Un timeout/error de CIMA u Ollama en `full` es fallo visible, no se simula exito.

Informes fuera del repositorio: `summary.json`, logs redactados por etapa,
`backend.xml`, `browser-results.json`, capturas y trazas de fallos en `browser/`.
Los E2E historicos conservan algunas capturas en carpetas temporales cp9/cp10/cp11.
Aunque usan cuentas ficticias, los informes pueden contener sesiones efimeras y
datos sinteticos: no los publiques como si estuvieran anonimizados automaticamente.
La carpeta tmpfs desaparece con el contenedor; los informes locales no se borran.

`npm run test:e2e` sin el ejecutor se rechaza antes de crear cuentas. Su globalSetup
comprueba proyecto, origen, puerto, contenedores y tmpfs. Los generadores de fotos
y el proxy de actualizacion PWA tambien usan el proyecto/origen temporal.
El build local fuerza VITE_API_BASE_URL vacio para usar ese mismo origen, aunque
el `.env` de desarrollo apunte al backend habitual; no modifica dicho archivo.
Estas comprobaciones previenen errores operativos, no son una frontera contra un
operador malicioso con control de Docker.

## Matriz Backend

| Capa / riesgo | Suites en backend/tests | Dependencias reales / limites |
| --- | --- | --- |
| Dominio, casos de uso, atomicidad, contratos | test_treatment_application, test_treatment_characterization, test_treatments | Adaptador memoria para casos de uso; SQL separado debajo |
| Repositorios, rollback, queries y propietario | test_treatment_postgres_integration, test_prescription_postgres, test_cima_postgres | PostgreSQL real; datos sinteticos |
| Concurrencia, CAS, idempotencia | test_calendar_postgres_concurrency, test_account_postgres, test_notification_worker_postgres | Sesiones/conexiones SQL concurrentes reales |
| UTC, medianoche, DST, edicion e historico | test_calendar_regressions, test_calendar_postgres_concurrency | Reloj controlado, zonas IANA y PostgreSQL |
| API, auth, aislamiento y borrado | test_auth_and_isolation, test_account_security_regressions, test_privacy, test_account_postgres | HTTP ASGI; memoria y PostgreSQL segun caso |
| Push, leases, reintentos, payload y SSRF | test_notification_regressions, test_notification_worker_postgres, test_webpush_transport, test_push_api, test_push_schema | PostgreSQL real; transporte externo simulado, no entrega fisica |
| CIMA, documentos, cache, errores y procedencia | test_medicamentos, test_cima_client, test_cima_documents, test_cima_postgres | HTTP controlado para fallos; CIMA vivo en E2E etiquetado |
| OCR y revision | test_recetas, test_ocr_characterization, test_ocr_pipeline | Tesseract spa/Pillow/PDF reales con RUN_REAL_OCR=1; tambien OCR simulado en contratos API |
| MCP, evidencia, limites y prompt injection | test_mcp_chat, test_assistant_application, test_assistant_adapters, test_assistant_evidence_audit | LLM/transporte controlados para ataques; modelo/MCP reales en E2E |
| Migraciones reversibles | test_account_migration, test_notifications_migration | Bases PostgreSQL hijas desechables, upgrade/downgrade/upgrade |
| Operacion, arranque y recuperacion | test_operations, test_operations_postgres, test_database_tools | ASGI/pool/logs/signales; bootstrap concurrente/DDL rollback/schema diff en PG real; binarios/manifest sin datos reales |
| Arquitectura y configuracion | tests de direccion de dependencias, test_security_configuration, test_verification_safety | AST/contratos y protecciones del ejecutor |

Markers registrados: `postgres`, `migration`, `security`, `ocr`, `architecture`.
Son selecciones por archivo/contrato, no una medida porcentual de cobertura.
No todos los tests de un archivo de aplicacion son unidades puras.
Para pytest nativo, elimina DATABASE_URL de **esa terminal**; solo se admite
TEST_DATABASE_URL con nombre explicitamente desechable. No cargues `.env` de la
app real ni ejecutes tests destructivos en su servidor. Para la suite completa
usa el ejecutor; reserva `pytest -m ...` para entornos ya aislados.

## Matriz Frontend Y E2E

Vitest cubre componentes, formularios, hooks de reloj/mutacion/notificaciones,
API y errores, lifecycle de auth, claves por usuario, IndexedDB cifrada, revision
de conflictos, permisos, service worker, actualizacion, SSE y arquitectura por
features. Testing Library/fake-indexeddb/transportes controlados son pruebas
unitarias/de componentes: no equivalen a un dispositivo real.

| E2E | Integracion demostrada | Simulacion deliberada |
| --- | --- | --- |
| production-journey: OCR/CIMA | Registro UI, Tesseract imagen sintetica, revision, seleccion CIMA vivo y prospecto oficial, tratamiento, calendario, tomada y reload PostgreSQL | Ninguna respuesta interceptada; receta y pauta ficticias |
| production-journey: dos usuarios | Dos contextos navegador, login/logout UI, aislamiento SQL, 404 al leer/mutar datos ajenos | Ninguna API interceptada |
| account-security | Borrado confirmado, revocacion, offline limpio y logout entre pestanas | Datos ficticios |
| calendar | Estados, pausa/historico, Hoy actualizado y conflicto entre dos sesiones | Hora/pauta sinteticas |
| prescription-flow / core-flow | Imagen girada, PDF multipagina, revision y entrada manual con API/SQL reales | Camara alimentada por fixture, archivo invalido deliberado |
| assistant @local-llm | Navegador -> FastAPI -> MCP -> Ollama instalado -> evidencia, sin escritura | Datos confirmados sinteticos; otro caso simula solo stream tardio/cancelacion |
| pwa | Shell de build, IndexedDB, offline/reconexion, idempotencia, 409, logout, update SW | Red offline, cola antigua sembrada y proxy local que cambia revision SW |
| notifications | Preferencias, alta/baja dispositivo y API/SQL reales, contratos genericos | Notification/PushManager/permisos simulados; no entrega del proveedor |
| medicines / camera-access | Estados de UI, cache/error/limpieza, captura/denegacion | CIMA/auth controlados en UI y camara virtual; no acreditan CIMA vivo/camara fisica |
| operations | Nginx/FastAPI/PostgreSQL reales, live/ready, headers, no-store, UUID y 413 antes del registro | Ninguna respuesta API interceptada; HSTS ausente en HTTP |

El worker se prueba con PostgreSQL real y proveedor controlado para no enviar
avisos a terceros. Durante E2E el scheduler no se ejecuta: las suscripciones
sinteticas no deben disparar peticiones externas. Su comprobacion posterior
fuerza ambas claves VAPID vacias. No se presenta esta suite como
prueba de recepcion Web Push real en background.

## Validacion Manual Que No Sustituyen Estas Suites

1. Permisos/camara reales del PC y movil, HTTPS privado y Tailscale.
2. Instalacion PWA y actualizacion en Android/iOS/iPadOS/Safari reales.
3. Entrega generica Web Push en cada dispositivo, con app cerrada y permisos reales;
   seguir el checkpoint 9, nunca introducir datos clinicos en el payload.
4. Teclado, lector de pantalla, zoom, contraste y safe-area en equipos reales.
5. Custodia/recuperacion real, carga/rendimiento, TLS y roles SQL minimos: CP13
   verifica solo copia/restauracion sintetica, no restaura datos habituales.

CP14 configura Ruff (lint/formato Python), ESLint (JSX, hooks y codigo JS) y
reglas AST de dependencias. [Comandos y workflow](ci.md). El formateador no toca
las migraciones historicas ni el snapshot SQL. No se introduce typecheck global
ni se afirma cobertura porcentual, seguridad certificada o un sello WCAG.
Resultados concretos y revisiones: [informe CP12](checkpoint-12-testing.md)
y [operacion CP13](checkpoint-13-operacion.md).

Referencias primarias: [Compose services/tmpfs](https://docs.docker.com/reference/compose-file/services/#tmpfs),
[etiquetas Playwright](https://playwright.dev/docs/test-annotations),
[markers pytest](https://docs.pytest.org/en/stable/how-to/mark.html).
