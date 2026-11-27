# Arquitectura

## Estado Auditado

El [checkpoint 1](auditoria-arquitectura-checkpoint-1.md) diferencia la arquitectura
original de la propuesta y contiene evidencias, prioridades y criterios de prueba.
El checkpoint 2 migra de forma incremental la vertical backend de tratamientos y
dosis. El checkpoint 3 organiza el frontend por funcionalidades y separa estado
remoto, sesion, infraestructura y componentes de formulario. Las propiedades
descritas aqui no constituyen una certificacion de seguridad o de produccion.

## Principios

- Datos medicos aislados por usuario y persistidos en PostgreSQL.
- CIMA/AEMPS es la unica fuente de informacion de medicamentos.
- OCR local determinista con revision manual; Ollama no interviene en recetas ni pautas.
- El asistente es local, efimero y de solo lectura.
- El navegador no recibe credenciales de PostgreSQL, VAPID privadas ni identificadores de otros usuarios.
- Las respuestas `/api` llevan `Cache-Control: no-store`.

## Componentes

### Frontera CIMA/AEMPS

El [checkpoint 7](checkpoint-7-cima-aemps.md) conserva el cliente publico y separa
la validacion de URLs (`cima_urls`) y retry HTTP (`cima_http`). La busqueda recorre
paginas oficiales con filtros remotos y limite explicito, sin listas parciales.
Cache de catalogo por proceso: 128 entradas, busqueda 60 s/detalle 5 min; la
actualizacion explicita evita esa cache. No contiene usuarios, recetas o pautas.

El texto documental mantiene PostgreSQL y memoria (16 entradas, 24 h), valida
cada redireccion y usa UPSERT para concurrencia. Caducidad de lectura no equivale
a purga SQL. PDF/HTML se procesan en threadpool con limites y recursos cerrados.
El modulo documental sigue acoplado a SQLAlchemy; no se presenta como una vertical
completa de Clean Architecture. HTTP no se comparte entre workers. Workbox y la
cache HTTP no guardan estas respuestas. Catalogo, pauta e IA llevan origen visible;
no cambia la logica del asistente ni se certifica su seguridad en este checkpoint.

### Frontend

React, Vite y React Router exponen paginas independientes: Hoy, Medicamentos,
Recetas, Tratamientos, Calendario, Proximas tomas, Asistente y Preferencias.
TanStack Query gestiona estado remoto; React Hook Form y Zod validan
autenticacion.

```text
frontend/src/
  app/                 router, shell, paginas de composicion y efectos globales
  features/            auth, medicines, prescriptions, treatments, doses,
                       calendar, today, notifications, privacy, assistant, settings
  shared/              cliente HTTP, query keys, IndexedDB, PWA, UI y utilidades
  main.jsx             composition root del navegador
  sw.js                 service worker Workbox
```

Cada feature agrupa sus paginas, componentes, hooks, modelo y API cuando los
necesita. No hay barrels globales: las rutas lazy importan directamente su pagina
para conservar code splitting. Una prueba arquitectonica impide que `shared`
dependa de `app` o `features` y detecta la reaparicion de las carpetas horizontales
anteriores.

Las query keys medicas comienzan por `['user', user_id]`. Hoy, calendario,
proximas tomas y tratamientos no comparten cache entre cuentas. Las mutaciones de
dosis y tratamientos viven en hooks de dominio y coordinan invalidaciones. Al
cerrar sesion se elimina la cache del usuario aunque falle la revocacion remota;
al activar otra cuenta se limpia primero la cache e IndexedDB de la anterior.

Los formularios grandes se separan por responsabilidad: el tratamiento tiene un
modelo puro, editor de pauta y confirmacion CIMA; OCR divide captura, borrador y
revision; autenticacion divide acceso, recuperacion, campos y schemas. La pauta
medica sigue siendo un dato introducido o confirmado por el usuario.

El service worker Workbox precachea solo el shell y assets versionados. No registra rutas de cache para `/api`. IndexedDB guarda un resumen cifrado de agenda y una cola idempotente para marcar dosis. La CryptoKey no es extraible y se elimina junto con cache y cola al cerrar sesion.

El [checkpoint 5](checkpoint-5-pwa.md) incorpora IndexedDB v2 con campos permitidos,
caducidad de snapshots y generacion de sesion. Una transaccion valida la generacion
antes de escribir, de modo que el logout no admite escrituras tardias. La clave
vive en el mismo perfil del navegador: no protege frente a XSS ni acceso al equipo.
`shared/offline/query.js` captura la sesion antes de llamar a la API; el fallo del
almacenamiento local no bloquea la lectura online ni sustituye errores 401/403.

La cola ordena por secuencia y compacta solo cambios no intentados de una dosis.
Tras un intento de red conserva UUID/cuerpo para reintentos idempotentes. La
proyeccion comun de dosis vive en `features/doses/model`; la coordinacion de
reconexion/revision en `app/hooks` y `app/layout`. Conflictos se consultan o
descartan localmente, nunca se fuerzan sobre el servidor. Web Locks coordina
pestanas compatibles. La app confirma la actualizacion del worker de forma
explicita y los avisos/clicks del worker usan contenido y ruta interna fijos.

### Backend

La vertical de tratamientos aplica estas dependencias:

```text
FastAPI / Pydantic (api, schemas)
              |
              v
application/treatments (casos de uso y ports)
              |
              v
domain/treatments (entidades y reglas puras)

infrastructure/persistence --------> application ports
    memory / SQLAlchemy async
```

- `domain/treatments` solo usa la biblioteca estandar; no conoce FastAPI,
  Pydantic, SQLAlchemy ni HTTP.
- `application/treatments` coordina casos de uso sobre puertos pequenos:
  tratamientos, dosis, preferencias, idempotencia y recibos locales de avisos.
- `infrastructure/persistence` implementa esos puertos con memoria para tests y
  SQLAlchemy async para PostgreSQL.
- `api` y `schemas` son la capa de presentacion existente. Los routers convierten
  requests Pydantic a comandos de aplicacion y entidades a respuestas HTTP.
- `repositories/registry.py` actua temporalmente como composition root. No expone
  el repositorio monolitico anterior y construye el servicio con el adaptador
  adecuado.

Crear un tratamiento y sus dosis usa una sola transaccion. Editar tratamiento y
reconciliar dosis futuras pendientes tambien comparte un Unit of Work.
La mutacion de dosis y su registro idempotente se confirma o revierte junta. El
adaptador in-memory serializa cada Unit of Work con un lock y una instantanea
para reproducir rollback sin pisar otras operaciones de tests.

En el [checkpoint 8](checkpoint-8-calendario.md), ediciones, eliminacion y acciones
de dosis bloquean primero el tratamiento propietario (`SELECT FOR UPDATE`).
El control optimista se comprueba despues del lock; el cliente conserva la version
original de su formulario y no descarta texto al refrescar desde otro dispositivo.
La reconciliacion mantiene IDs en instantes UTC iguales, no toca tomadas/omitidas
ni pendientes pasadas, y solo elimina pendientes futuras fuera de la nueva pauta.
Pausar/completar/cancelar retira pendientes futuras y excluye el tratamiento de
proximas tomas/recordatorios; reactivar planifica a partir de ahora. El borrado
explicito confirmado sigue eliminando tratamiento y dosis en cascada.

El registro idempotente usa INSERT ON CONFLICT y la misma transaccion de la dosis.
Tras esperar el lock se vuelve a comprobar la clave: reintentos iguales reciben
la respuesta original; colisiones diferentes hacen rollback y devuelven `409`.
No hay llamadas CIMA, OCR o IA dentro de estos locks. No se cambia el esquema SQL.

Las consultas de calendario ya se filtran en PostgreSQL por rango UTC, usuario,
tratamiento, estado y ventana de notificacion; no cargan todas las dosis del usuario.
Alembic versiona el esquema. CP13 conserva la revision historica inicial, pero
el arranque nuevo usa un snapshot SQL congelado en 0006 solo para bases vacias,
seguido de upgrades explicitos bajo lock/transaccion. No utiliza los modelos
vivos/create_all para inicializar produccion. Una base poblada sin version falla
cerrado. [ADR 0006](adr/0006-operational-bootstrap-and-recovery.md). El despliegue
normal mantiene `ALLOW_IN_MEMORY_REPOSITORY` desactivado.

Cada consulta medica recibe `user_id` desde el access token. Los schemas de entrada no aceptan `user_id`. Las actualizaciones de tratamiento y dosis usan `version`; una version obsoleta devuelve `409`.

### Fechas

Las dosis se almacenan en UTC. Cada X horas mide tiempo real transcurrido desde
la primera toma en la zona IANA de la pauta. Las horas concretas/veces al dia usan
horas locales de esa pauta. Un roundtrip UTC valida cada hora fija: si no existe o
se repite por DST, devuelve `422` sin guardar nada, sin elegir fold ni desplazarla.
La planificacion rechaza mas de 10000 tomas, no devuelve una lista truncada.

El calendario consulta desde medianoche hasta la siguiente medianoche en la zona
de la cuenta: los dias DST pueden tener 23 o 25 horas. Hoy, calendario y proximas
tomas muestran esa misma zona, aunque el PC/movil use otra. La zona de la pauta
es editable de forma explicita; viajar no cambia instantes ni pautas por su cuenta.
La interfaz refresca cada 30 s mientras esta visible; Hoy cambia de fecha al pasar
medianoche. Sin conexion, las pendientes pasadas se proyectan como atrasadas,
sin mutar el snapshot ni inventar agenda no descargada. No se eligen como proxima
toma futura. Los estados tomados/omitidos siguen requiriendo accion del usuario.

### Recetas

Fotos y PDF se procesan en memoria o almacenamiento temporal y se eliminan al terminar. Tesseract usa el modelo `spa`; OpenCV/Pillow realizan rotacion, escala de grises, contraste y limpieza. El borrador siempre requiere confirmacion manual. Tras confirmar se conserva solo la estructura revisada y se descarta el texto OCR.

El [checkpoint 6](checkpoint-6-recetas-ocr.md) mantiene ese motor y separa el
trabajo bloqueante del event loop mediante threadpool, con dos trabajos activos
por proceso, limites de pixeles/paginas y timeout de Tesseract. Los campos ambiguos
no se completan. La confirmacion valida contenido, propietario y revision
explicita; se bloquea la fila para que un reintento no sobrescriba una receta
ya confirmada. La referencia de receta del request se verifica al crear el
tratamiento y se excluye del DTO de dominio; no se persiste aun esa relacion.

Un mantenimiento en lifespan elimina borradores sin confirmar de mas de 24 horas
al inicio y cada 15 minutos, sin contenido medico en logs. La limpieza usa un
indice parcial de edad. No afecta a recetas confirmadas ni tratamientos, y no
sustituye el borrado confirmado de cuenta ni la politica de backups. Los adapters de receta
todavia usan DTO Pydantic y comparten modulo con infraestructura: deuda conocida.

### CIMA

El navegador llama exclusivamente a FastAPI. El cliente backend consulta CIMA/AEMPS y normaliza campos sin completar datos ausentes. Los documentos oficiales del asistente se descargan solo por HTTPS desde una allowlist AEMPS, con validacion de MIME y limite de 12 MB.

### Autenticacion

- Contrasenas Argon2id.
- Access JWT de 15 minutos en memoria del navegador.
- Refresh token rotatorio en cookie `HttpOnly`, `SameSite=Strict` y `Secure` cuando se usa HTTPS.
- Sesiones refresh y codigos de recuperacion almacenados como hashes.
- El correo identifica la cuenta y el nombre visible es independiente.
- Los restablecimientos por email usan un codigo numerico hasheado, de un solo uso y con 15 minutos de caducidad.
- SMTP solo se configura mediante variables de entorno del backend; sus credenciales no llegan al navegador, MCP ni scheduler.
- Desde checkpoint 10, rate limit PostgreSQL por IP y cuenta HMAC compartido
  entre workers; Origin/SameSite y CORS explicitos para el navegador.
- El JWT contiene sub/sid y no identidad/rol. Cada acceso consulta usuario activo
  y `refresh_sessions.id` no revocado/caducado. Rotacion atomica y expiry absoluto.
- El administrador ya no puede fijar una clave ajena: tras reautenticarse inicia
  recuperacion al correo del titular, sin recibir el codigo. Ver [ADR 0004](adr/0004-revocable-account-sessions.md).

La entidad de identidad vive en `domain/auth`; `application/auth` define puertos
de identidad transaccional y presupuestos. Los adapters estan en
`infrastructure/persistence/{memory,sqlalchemy}`; el modulo repositories anterior
solo reexporta para compatibilidad. El servicio de auth conserva su fachada
Pydantic y coordina el puerto `atomic()`, que bloquea primero usuario y hace
un commit para registro, rotacion, recuperacion o borrado. Memoria solo en tests.

`DELETE /api/privacy/account` exige clave y ELIMINAR, toma propietario de sesion
y elimina en cascada datos personales y medicos. Frontend limpia el estado local;
otros dispositivos lo hacen al observar revocacion. No hay borrado remoto offline.
Mantenimiento horario purga metadata de seguridad/avisos, no historial clinico.
Los filtros de errores/logs no imprimen inputs, SQL parameters ni excepciones SMTP.
Mas detalles: [seguridad](security.md), [privacidad](privacy.md) y
[revision del checkpoint 10](checkpoint-10-usuarios-privacidad.md).

La instalacion se publica solo en loopback; Tailscale Serve proporciona HTTPS y acceso privado dentro de la tailnet.

## Recordatorios

El [checkpoint 9](checkpoint-9-notificaciones.md) introduce una cola de entregas
por `(dose_id, subscription_id)`. `application/notifications/delivery.py` coordina
un puerto de cola y un sender; el adaptador SQLAlchemy reserva mediante
`FOR UPDATE SKIP LOCKED`, incrementa intentos y confirma un lease de dos minutos
antes del HTTP. El resultado solo se guarda si sigue vigente su token. No hay
locks ni transacciones abiertas durante la peticion externa. El worker es el
composition root de estos adapters, no contiene consultas SQL.

La seleccion y el recheck usan UTC, preferencia de cuenta activa, tratamiento
activo con recordatorio, dosis pendiente y la antelacion de ese tratamiento.
Caducidad: 30 minutos despues del instante de toma. Hasta cinco intentos con
backoff desde 30 s, `Retry-After` limitado a 15 min y sin superar la ventana.
404/410 eliminan solo la suscripcion caducada; otro dispositivo sigue siendo
elegible. `notification_sent` de la dosis es un agregado de compatibilidad, nunca
el criterio que bloquea otra suscripcion. Estos metadatos no cambian su version
clinica. Ver [ADR 0003](adr/0003-notification-delivery-per-device.md).

`infrastructure/notifications/webpush.py` restringe proveedores HTTPS, DNS publico,
puerto 443, sin redirects ni proxies de entorno; el request tiene timeout de
10 s. Solo conserva codigos tecnicos, no textos del proveedor/URL/keys. El payload
es fijo y generico, sin IDs ni detalles medicos, y abre `/hoy`. El service worker
ignora contenido/rutas remotas y muestra el aviso generico existente. La resolucion
DNS no fija la IP de la conexion posterior: queda riesgo TOCTOU y dependencia del
resolver del sistema. No se afirma proteccion de red absoluta.

Preferencias distingue activacion de toda la cuenta y de este navegador. El
polling local requiere opt-in y permiso, reclama un recibo por usuario/dosis/UUID
de dispositivo antes de mostrar y lo confirma despues. Un lease evita duplicados
entre pestanas; un recibo local no suprime Web Push de otros dispositivos. Si
existe suscripcion Web Push propia y servidor configurado, no se usa simultaneamente
el canal local; no hay failover automatico al detectar un scheduler caido.
Si no hay suscripcion/configuracion, el respaldo funciona solo con la app abierta.
No se depende de Periodic Background Sync.

El permiso del navegador es estado externo, no una instantanea de React.
`shared/pwa/notificationPermission.js` comparte una suscripcion con
`useSyncExternalStore`, escucha Permissions API cuando existe y focus/visibilidad
como respaldo, y libera listeners al desmontar el ultimo consumidor. Preferencias
y el polling leen el mismo estado. Probar aviso puede solicitar permiso desde el
click, sin activar la cuenta ni suscribir push. No se solicita permiso al cargar,
no se sobreescribe un bloqueo del navegador y no se fuerza una actualizacion PWA
cuando no hay un worker nuevo esperando.

La entrega es al menos una vez ante caida entre aceptacion del proveedor y commit;
no puede prometerse exactamente una vez ni que el usuario haya leido el aviso.
El mismo tag generico agrupa avisos. El scheduler procesa hasta 50 envios por ciclo
y espera `NOTIFICATION_POLL_SECONDS` despues, sin garantia de precision al minuto
bajo carga/fallo de red. Detalles, despliegue y pruebas fisicas en el informe.

## Ollama Y MCP

El [checkpoint 11](checkpoint-11-asistente-auditoria.md) conserva Ollama y el MCP
interno, no publicado en Nginx. El host valida initialize/tools/list y el contrato
de las siete tools antes de tools/call; verifica version/id y acota respuestas.

Herramientas de calendario:

- `get_upcoming_doses`
- `get_daily_schedule`
- `get_active_treatments`
- `get_treatment`

Herramientas CIMA:

- `search_medicines`
- `get_medicine`
- `get_official_document_excerpt`

No hay herramientas de escritura. El LLM no recibe `user_id` como argumento;
el backend lo deriva de la sesion. Las fuentes se envian como eventos SSE.
Se elimina el filtro de salida basado en presencia de fuentes/palabras clave.
`domain/assistant` define evidencia y errores; `application/assistant` coordina
ports LanguageModel/ReadOnlyTools. Los adaptadores Ollama/MCP viven en infrastructure;
`services/chat_service` es el composition boundary compatible con la ruta SSE.
No hay dependencias del nucleo de tratamientos hacia el asistente.

Cada resultado validado genera IDs efimeros del host. El modelo selecciona IDs;
el backend renderiza los campos/citas originales, nunca su prosa o razonamiento.
Los metadatos no se convierten en evidencia clinica. Los hints validados van en
rol user, no system; no se reenvia historial assistant ni se guardan chats.
La sesion se comprueba antes de consultas/modelo y antes de publicar evidencias.

Progreso tool antes de ejecutar; tres rondas + seleccion, seis tools en total,
tres por ronda, 180 s por turno. Respuestas Ollama <=64 KiB, MCP <=256 KiB,
contexto interno <=60000 caracteres, seleccion <=6 evidencias. Dos streams por
proceso, uno por usuario; seis admisiones por usuario/minuto en PostgreSQL.
La concurrencia distribuida entre workers queda pendiente de produccion.

React cancela al salir/borrar, ignora respuestas tardias y valida enlaces. SSE
incompleto es error. La PWA no cachea /api/chat ni conserva el historial offline.
PDF/HTML preservan bloques/parrafos; no se cortan a mitad de condicion para cumplir
el limite de 3000 caracteres. Cache documental versionada por hash de extraccion,
sin migracion SQL. Esto no prueba pertinencia ni aplicabilidad clinica.
Ver [ADR 0005](adr/0005-evidence-only-local-assistant.md).

## Despliegue

Nginx sirve frontend y `/api` bajo un mismo origen. PostgreSQL, backend, scheduler y MCP viven en Docker. Ollama se ejecuta nativamente en Windows y Docker lo alcanza mediante `host.docker.internal`.

Los contenedores `backend`, `mcp` y `scheduler` usan la misma imagen, pero procesos
distintos. Frontend, FastAPI y PostgreSQL publican puertos en `127.0.0.1`; Adminer
es opcional con el perfil `tools`. MCP permanece interno. Consulta Compose para
los puertos configurables.

En CP13, backend/MCP tienen /health/live y /health/ready. Readiness comprueba
conexion PostgreSQL y revision Alembic, no Ollama/CIMA opcionales.
La sonda usa una conexion asyncpg propia con limites cortos y terminate inmediato,
sin esperar rollback de una conexion de negocio durante una caida. No mide la
ocupacion del pool. Scheduler tiene
heartbeat privado de proceso; un VAPID vacio significa sin envios, no una prueba
de entrega. Cada proceso mantiene un pool acotado y lo cierra al apagar. El
worker deja de reclamar al recibir SIGTERM y finaliza el trabajo en curso.

El middleware ASGI operacional limita cuerpos/tiempo de subida antes del parser,
sin bufferizar respuestas SSE. Emite X-Request-ID generado y logs JSON con ruta
declarada, no URL/query ni cuerpo. Nginx mantiene CSP/nosniff/frame/referrer,
timeouts y HSTS opcional solo HTTPS. Su upstream tiene zone/resolve con el DNS
interno de Docker para seguir cambios de IP al recrear el backend, sin reiniciar
el frontend. El backend se ejecuta con usuario no root.
Esto no sustituye aislamiento del host, roles SQL minimos o proteccion de borde.
[Operacion y limites](operacion-y-recuperacion.md).

## Limites Actuales

- El PC debe permanecer encendido.
- Web Push depende del soporte y permisos del navegador.
- OCR y coincidencias CIMA requieren revision humana.
- No hay diagnostico, prescripcion, interpretacion libre de pautas ni IA externa.
- La clave de cifrado offline vive en el mismo perfil del navegador; protege datos en reposo, no frente a codigo ejecutado dentro de una sesion comprometida.

## Frontera De Verificacion - Checkpoint 12

`scripts/verify.py` coordina solo pruebas, no forma parte del runtime de la app.
`compose.test.yml` es una composicion independiente con las mismas imagenes de
backend/frontend, PostgreSQL tmpfs, MCP interno y claves runtime desechables.
No importa el env de servicios de produccion, no tiene volumen PostgreSQL y
publica solo un puerto localhost separado para Nginx. CP13 anade un scheduler
exclusivo del perfil operations, sin VAPID, usado despues de E2E solo para
verificar heartbeat y SIGTERM; no envia a suscripciones sinteticas.
Monta solo tests/config pytest y el ejecutor en lectura, no el directorio backend
completo con sus archivos privados; la imagen contiene el codigo verificado.

El backend de navegador usa APP_ENV=production, migraciones y autenticacion
reales. Pytest se ejecuta en otro proceso dentro de ese contenedor, con
TEST_DATABASE_URL temporal y APP_ENV=test; los casos unitarios siguen usando
sus ports/fakes y las suites SQL acceden al PostgreSQL efimero real.
Las suites SQL usan otra base (`app_medica_test_repositories`), no la base de
E2E `app_medica_verification`; esta conserva el esquema generado por Alembic.
Playwright verifica propiedad de contenedores y tmpfs antes de crear cuentas;
el proxy de actualizacion SW y generadores OCR siguen ese mismo origen/proyecto.
No se exponen endpoints para saltarse auth ni habilitar mocks en la app normal.

Los mocks de frontera para errores/proveedor push no acreditan integracion real.
La matriz [testing](testing.md) distingue esas evidencias; no cambia el contrato
read-only de MCP ni el renderizado del asistente aprobado en CP11 `da5d09f`.
No se implementa CI ni operacion de produccion dentro de este checkpoint.

En CP13 la misma suite verifica bootstrap concurrente/rollback/schema diff y
readiness real, restaura una copia binaria con tres registros sinteticos en una
base UUID nueva y la elimina. No usa datos del PostgreSQL habitual. El helper de
operacion no restaura in-place ni promociona copias; custodia, supresiones,
revocacion y decision de recuperacion siguen siendo del operador.

## Controles De Calidad - Checkpoint 14

GitHub Actions ejecuta lint/formato/reglas de imports y el perfil core aislado;
no conoce la tailnet, credenciales, Ollama ni base de la instalacion habitual.
Cada job corre en un runner hospedado efimero. No se anaden rutas de test al API,
herramientas de escritura al MCP ni dependencias de CI al dominio.

`scripts/check_architecture.py` analiza AST sin importar la aplicacion ni su env.
Domain solo permite biblioteca estandar y domain. Application permite ademas
application/domain, pero nunca schemas Pydantic, presentation, repositories,
frameworks o adapters. Resuelve imports relativos y prohibe imports dinamicos
en esas dos capas. Tiene pruebas negativas; no es una sandbox contra codigo hostil
ni pretende analizar reglas de negocio automaticamente dentro de los endpoints.
Los tests de features/shared de React siguen formando parte de Vitest.

Ruff comprueba y formatea codigo Python/tests/scripts, excepto las revisiones
Alembic historicas. Se conserva sin cambios el snapshot con hash de CP13. ESLint
10 analiza JSX nativamente y aplica hooks sin activar una reescritura del frontend.
No se anade un checker de tipos global con exclusiones masivas. [CI](ci.md).
