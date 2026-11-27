# Checkpoint 1 - Auditoria De Arquitectura

Estado: COMPLETADO, PENDIENTE DE APROBACION. No iniciar el checkpoint 2 ni hacer
commit hasta recibir autorizacion explicita.

Fecha de cierre: 2026-09-15. Base inspeccionada: `e7e653a778bd`, rama
`refactor/clean-architecture-production-readiness`. El codigo es la fuente de
verdad; las fases historicas del roadmap no prueban madurez de produccion.

## 1. Conclusion Y Alcance

La app tiene una base funcional reutilizable: rutas separadas, contratos HTTP,
repositorios sustituibles, PostgreSQL, revision OCR, herramientas MCP de lectura,
tokens rotatorios, control de versiones y PWA. No necesita una reescritura.
Sin embargo, **no esta lista para produccion multiusuario**: hay riesgos de
integridad, confidencialidad y recordatorios, ademas de deuda arquitectonica.

Se revisaron APIs, schemas, servicios, repositorios, modelos, migraciones, worker,
configuracion, CLI, OCR, CIMA, autenticacion, privacidad, MCP/Ollama, paginas React,
componentes, APIs frontend, hooks, offline, service worker, CSS, Docker, tests y
documentacion. Se uso tambien la skill `react-best-practices` para React.

Este checkpoint cambia solo documentacion e higiene Git autorizada. No cambia
contratos, pantallas, dependencias declaradas, logica medica ni infraestructura.
No se accedio a datos de usuarios, ni a CIMA/Ollama/SMTP/push reales. No se han
ejecutado migraciones ni operaciones sobre la base de datos existente.

Evidencias:

- **R**: reproducido en ejecucion con datos sinteticos y repositorios en memoria.
- **S**: demostrado por lectura del codigo; no probado contra infraestructura real.
- **P**: riesgo pendiente de prueba de integracion, navegador o carga.

Las referencias `archivo:linea` apuntan al codigo auditado. Los bugs se documentan
sin corregirlos en esta fase. La gravedad indica el impacto antes de produccion,
no que se haya observado una explotacion ni perdida de datos de usuarios.

## 2. Problemas Criticos

### C1. Guardados Parciales Y PATCH Sin Validacion Completa [R/S]

Referencias: `backend/app/services/treatment_service.py:34`, `:62`,
`backend/app/repositories/treatments_repository.py:184`, `:208`, `:236`,
`backend/app/schemas/treatment.py:91`.

Crear tratamiento y crear dosis hacen commits independientes. Editar, eliminar
futuras pendientes y regenerarlas tambien. `model_copy(update=...)` no revalida
el modelo; `TreatmentPatch.specific_times` no comparte el validador de creacion.
Se reproduce con `specific_times=["25:00"]`: se guarda ese valor, se eliminan las
dosis futuras y se lanza `ValueError`. En la prueba quedan cero dosis. Un fallo
simulado al insertar dosis durante creacion deja un tratamiento sin sus dosis.

Propuesta CP2: validar el estado final antes de escribir; caso de uso transaccional
con Unit of Work para tratamiento, dosis e idempotencia. Nunca commit dentro de
cada metodo repositorio. Pruebas PostgreSQL de rollback y conflicto antes de mover
comportamiento. No basta con simular rollback en memoria.

### C2. Cierre De Sesion Fallido Puede Dejar Cache De Otra Cuenta [S/P]

Referencias: `frontend/src/auth/AuthContext.jsx:49`,
`frontend/src/layout/AppShell.jsx:122`, `frontend/src/pages/TodayPage.jsx:26`,
`frontend/src/pages/TreatmentsPage.jsx:23`, `frontend/src/main.jsx`.

`logout()` limpia estado local en `finally`, pero propaga el fallo HTTP. Entonces
`signOut()` no llega a `queryClient.clear()`. Las query keys de Hoy, tratamientos,
calendario y proximas tomas no incluyen usuario. Un login de otra cuenta en la
misma SPA puede reutilizar datos de la cuenta anterior, incluso como resultado
fresco durante `staleTime`. Tampoco hay invalidacion de sesion entre pestanas.

Propuesta CP3/5/10: query keys por usuario, cancelacion de peticiones y limpieza
incondicional al cambiar identidad; coordinar pestanas y limpiar datos/claves
offline aunque falle el servidor. Probar A -> fallo de logout -> B sin recargar,
peticiones en vuelo y restauracion offline. No se afirma fuga entre usuarios por
los endpoints: este hallazgo pertenece al cliente y a su ciclo de sesion.

### C3. Administrador Puede Suplantar Una Cuenta [S]

Referencia: `backend/app/api/auth.py:215`.

El endpoint administrativo permite fijar directamente `new_password` de otro
usuario. Aunque los repositorios filtran por propietario, un administrador puede
conocer esa nueva clave y entrar como el usuario. Esto contradice el requisito de
restablecer cuentas sin consultar informacion medica ajena.

Propuesta CP10: iniciar recuperacion por un canal controlado por el titular, con
token de uso unico y caducidad, sin entregar ni elegir la clave al administrador.
Auditar solicitud y consumo sin contenido medico. No confundir este control de
la aplicacion con protegerse frente a un operador con acceso directo a PostgreSQL.

### C4. La Puerta De Seguridad Del Asistente No Exige Evidencia [R/S]

Referencias: `backend/app/services/chat_service.py:170`,
`backend/app/mcp_tools.py:153`, `SPEC.md`.

El filtro comprueba unas palabras de la pregunta y la existencia de cualquier
fuente CIMA/calendario, no las afirmaciones de la respuesta ni la pertinencia del
fragmento. La pregunta sintetica `Puedo combinar ibuprofeno y alcohol?` deja pasar
el marcador `AUDIT_NO_MEDICAL_CONTENT` sin fuentes. No se genero consejo medico:
el marcador solo demuestra el bypass. Una busqueda CIMA, incluso sin resultados,
aporta una fuente generica que puede desbloquear el filtro.

Propuesta CP11: respuestas ancladas a resultados verificables por afirmacion,
rechazo ante evidencia ausente/no pertinente, separacion explicita de fuentes de
calendario y medicamentos, pruebas adversariales. Mantener las siete herramientas
read-only y el usuario fuera de argumentos del modelo. Un prompt y una lista de
palabras no son una frontera de seguridad suficiente.

## 3. Problemas Altos

| ID | Hallazgo y evidencia | Referencias y siguiente validacion |
| --- | --- | --- |
| A1 | Pausar/completar/cancelar no suprime futuras dosis pendientes. Se regeneran sin mirar `status`; proximas tomas tampoco lo consulta. Pausa reproducida: siguen 2 tomas [R/S]. | `services/treatment_service.py:118`, `:343`. CP8: transiciones, reanudacion, historial y worker; no borrar tomadas/omitidas. |
| A2 | Intervalos sumados en hora local cruzan DST con duracion real distinta. Cada 8 h el 29-03-2026 en Madrid produce un intervalo de 7 h. `02:30` y `03:30` producen la misma hora UTC, chocando con la unicidad SQL [R/S]. | `services/treatment_service.py:369`, `:391`, `schemas/treatment.py:73`. CP8: decidir horas inexistentes/ambiguas sin modificar pautas, intervalos absolutos vs horas civiles, formatos equivalentes `8:0`/`08:00`, medianoche y cambio de zona. |
| A3 | Idempotencia solo pregunta si existe `(user,key)`: no verifica accion/recurso ni guarda respuesta. Reutilizar la clave de una toma para otra devuelve la segunda aun pendiente sin error. Mutacion y clave se guardan por separado [R/S]. | `services/treatment_service.py:138`, `repositories/treatments_repository.py:328`. CP2/8: huella de request, respuesta estable y version en la misma transaccion; 409 si se reutiliza para otra operacion. |
| A4 | La cola offline se recorre por clave UUID, no orden de captura. Se reproduce insercion tomada -> pendiente y lectura pendiente -> tomada. Versiones sucesivas de una dosis no se coordinan; conflictos se detectan por texto de error, no por HTTP 409; no hay resolucion operable [R/S]. | `frontend/src/offline/store.js:82`, `frontend/src/api/doses.js:35`. CP5: secuencia por usuario/dosis, reconciliacion o compactacion definida, UI de conflictos y `occurred_at` conservado. |
| A5 | Un registro delivery existente, fallido o pendiente, impide volver a intentar. Un exito activa `dose.notification_sent` para todos los dispositivos. Caida tras reservar entrega la deja bloqueada; dos workers pueden competir en select/insert [S/P]. | `workers/notification_worker.py:47`, `:80`, `:98`, `:130`. CP9: lease/claim atomico, reintentos acotados por suscripcion, expiracion y tests PostgreSQL con dos workers. La restriccion unica no demuestra entrega exactly-once. |
| A6 | Antelacion por tratamiento no se utiliza en due/worker; se usa preferencia global. Polling marca una dosis notificada globalmente y puede impedir push a otro dispositivo. Polling incluye atrasadas sin limite mientras worker limita a 30 min [S]. | `services/treatment_service.py:249`, `workers/notification_worker.py:50`, `frontend/src/layout/AppShell.jsx:90`. CP9: una politica comun por tratamiento/usuario y estado por canal/dispositivo. |
| A7 | La migracion inicial importa modelos actuales y ejecuta `create_all`/`drop_all`. Una revision antigua cambia de significado al editar modelos; una base nueva y otra actualizada pueden divergir [S]. | `backend/alembic/versions/20260720_0001_initial.py:21`. CP2/13: plan de baseline explicito sin reescribir ciegamente historial aplicado; comparar ambas rutas en bases desechables y verificar backups antes de cambios reales. |
| A8 | Borradores guardan texto OCR sin TTL; solo lo eliminan al confirmar. OCR/OpenCV/PDF/Tesseract bloquean la ruta async y carecen de presupuesto completo de tiempo/pixeles. Se leen todos los bytes antes de comprobar el limite; PDF procesa solo las primeras 3 paginas sin un flujo de revision del resto [S/P]. | `api/recetas.py:30`, `services/ocr_service.py:47`, `:87`, `:131`, `repositories/prescriptions_repository.py:70`. CP6: limites antes/durante lectura, trabajo bloqueante separado, limpieza garantizada y caducidad de borradores. |
| A9 | La persistencia puede arrancar en memoria fuera de tests; hay secreto JWT de desarrollo por defecto y `AUTO_CREATE_TABLES` no restringido al entorno. Compose reduce parte del riesgo, pero el codigo no falla de forma segura ante configuracion insegura [S]. | `core/config.py:53`, `main.py:25`, `repositories/registry.py:45`. CP10/13: validacion de configuracion normal, memoria solo mediante fixtures/dependencias de test y sin autenticacion implicita de prueba en rutas productivas. |
| A10 | Consultas cargan todas las dosis del usuario y filtran/limitan en Python; creacion genera todo el rango sin cota de dias/dosis. A mayor historial, mas memoria, latencia y ocupacion del event loop [S/P]. | `repositories/treatments_repository.py:244`, `services/treatment_service.py:104`, `:118`, `:130`, `:249`. CP2: filtros SQL e indices segun consultas reales, limites de generacion/paginacion y planes EXPLAIN. |
| A11 | Suscripcion push acepta cualquier `HttpUrl` y worker lo usa como destino de red. Falta politica de destinos y defensa frente a redes privadas/loopback [S/P]. | `schemas/push.py`, `repositories/push_repository.py:67`, `workers/notification_worker.py:101`. CP9/13: endpoints HTTPS de proveedores admitidos, validacion DNS/red/redirects y control de egress. Riesgo SSRF, sin ejecutar ataques ni verificar explotacion. |
| A12 | IndexedDB genera claves concurrentemente sin coordinacion; limpiar y escribir son operaciones independientes. Una peticion en vuelo puede volver a guardar datos tras logout. `clearOfflineData` abre la BD antes del `try`, por lo que un fallo de apertura impide limpiar el marcador local [S/P]. | `frontend/src/offline/store.js:19`, `:52`, `:108`, `auth/AuthContext.jsx:49`. CP5/10: ciclo de sesion con generacion/cancelacion, clave unica atomica, bloqueo de escrituras y pruebas multi-tab. |

En esta tabla las rutas backend abreviadas comienzan en `backend/app/`.

## 4. Problemas Medios

1. **Sesion y recuperacion [S].** Registro/codigos/sesion y consumo de reset/cambio
   de password/revocacion no son una unidad transaccional. Revocar refresh no
   invalida los JWT de acceso existentes hasta caducar; logout exige bearer.
   Rate limit vive en un diccionario por proceso/IP. Revisar atomicidad, politica
   de revocacion, varias pestanas, proxy y limites por cuenta en CP10.
   Referencias: `services/auth_service.py`, `repositories/auth_repository.py`,
   `api/auth.py:30`, `api/dependencies.py:35`.
2. **CIMA [S/P].** Cliente HTTP nuevo por llamada, sin estrategia de retry acotado;
   una sola pagina CIMA, filtro de laboratorio local sobre ella, payload inesperado
   puede parecer cero resultados. `get_frontend_origins` esta en el cliente CIMA.
   Documentos mezclan descarga, parsing, ranking y cache SQL/memoria; faltan
   limites de cache y prueba de concurrencia. La allowlist HTTPS y limite de
   descarga existentes deben conservarse. Referencias: `services/cima_client.py:51`,
   `:94`, `services/cima_documents.py:57`, `:126`. CP2/7.
3. **Asistente/MCP [S/P].** `chat_service` une proveedor, JWT, transporte MCP,
   orquestacion, seguridad y SSE; define 4 rondas pero no presupuesto total de
   herramientas/tiempo. Acumula eventos antes de emitir, sin progreso real ni
   cancelacion al navegar. Contexto cliente entra en texto de sistema. MCP es
   implementacion JSON-RPC parcial, no se ha probado con Inspector; las herramientas
   de Ollama parten de definiciones locales. CP11: ports de modelo/tools,
   contratos MCP, contexto no confiable separado y evaluaciones negativas.
   Referencias: `services/chat_service.py:30`, `:100`, `mcp_app.py`,
   `mcp_tools.py:105`, `frontend/src/api/chat.js`, `pages/AssistantPage.jsx`.
4. **Revision de receta [S].** La API solo exige una lista no vacia al confirmar,
   pudiendo contener campos vacios. Crear tratamiento con `source=ocr` no vincula
   una receta confirmada. CIMA es opcional. La UI conserva `saved` si se edita
   despues o se inicia entrada manual; error de confirmacion vuelve a `review`,
   pero el error solo se muestra en estado `error`. CP6: estados inequivocos,
   trazabilidad de origen/revision y validaciones compartidas; no inferir pauta.
   Referencias: `api/recetas.py:43`, `schemas/receta.py`,
   `frontend/src/components/PrescriptionOcrPanel.jsx:98`, `:142`.
5. **Formularios y mutaciones [S].** TreatmentForm no recibe `isPending` y deja
   repetir submit; elegir CIMA no cancela peticiones anteriores. Quitar/estado
   de tratamiento no captura errores en la pagina. Calendar/Upcoming no muestran
   errores de mutacion ni bloquean las acciones en vuelo. Cancelar el prompt de
   omision aun omite la dosis. CP3/8: hooks de mutacion, estados y errores comunes.
   Referencias: `frontend/src/components/TreatmentForm.jsx:156`,
   `pages/TreatmentsPage.jsx:44`, `pages/CalendarPage.jsx:31`,
   `components/DailyDoseCalendar.jsx:42`.
6. **Fechas y proxima toma [S].** Helpers locales se repiten y usan zona del
   navegador frente a zona IANA de cuenta/tratamiento. Hoy calcula optimistamente
   proxima toma incluyendo `missed` del dia, pero backend solo futuras pendientes.
   Cachear todo el DTO de Hoy y todos los tratamientos no minimiza datos ni aplica
   TTL. Invalidaciones se repiten; flush no invalida `upcoming`. CP3/5/8.
   Referencias: `frontend/src/pages/TodayPage.jsx:40`, `CalendarPage.jsx:54`,
   `layout/AppShell.jsx:80`, `offline/store.js:52`.
7. **Borrado y operacion [S/P].** Solo hay solicitud de borrado; no ejecucion,
   exportacion ni retencion de borradores/backups. Health no comprueba readiness
   de BD; faltan pruebas de migracion, restauracion y cierre del pool. CLI puede
   incluir datos de entrada en errores Pydantic, y `logger.exception` requiere
   revisar redaccion de excepciones SQL/SMTP. CP10/13 sin afirmar cumplimiento
   legal certificado. Referencias: `repositories/privacy_repository.py`,
   `db/models.py`, `main.py`, `db/session.py`, `cli.py:33`.
8. **UI/CSS/accesibilidad [S/P].** Una hoja de 548 lineas mezcla tokens, componentes,
   paginas y responsive; conviven `.button` y acciones legacy. Hay tokens de
   color, `:focus-visible`, safe-area y reduced-motion, que conviene mantener.
   Faltan tokens uniformes de espacio/tipografia y asociar errores con
   `aria-describedby`. Menus sin gestion completa de foco, acciones de 40 px en
   algunos contextos y falta de limites de errores por pagina. No se certifican
   contraste ni responsive solo leyendo CSS. CP4 requiere primero capturas en
   1440/1280/1024/768/430/390/360 y aprobacion del diseno.

## 5. Mapa De Responsabilidades Y SOLID

### Backend Actual

| Pieza | Responsabilidad actual | Acoplamiento a corregir |
| --- | --- | --- |
| `api/` | HTTP, dependencias, errores; tambien agregacion Hoy, reset y confirmacion | Mover coordinacion de negocio a casos de uso, conservar contratos HTTP. |
| `schemas/` | DTO HTTP y entidades persistidas | Tratamientos/dosis Pydantic viajan por todas las capas; no separar clases sin una necesidad real. |
| `TreatmentRepository` | 15 metodos de tratamientos, dosis, preferencias e idempotencia | Viola ISP para consumidores de solo una parte; misma unidad define interfaz, memoria, SQL y mapeo. |
| `treatment_service` | CRUD, pauta, zonas, estados, notificaciones y conflictos | 442 lineas; separar por casos de uso y politicas, no por longitud. |
| `registry` | Factoria y cache global de adapters | Importa `services/receta_repository`; service locator con estado global y ciclo de vida implicito. |
| `cima_documents` | HTTP, MIME, redirect, parseo PDF/HTML, ranking, cache SQL/memoria | Servicio depende directamente de SQLAlchemy y fabrica global de sesiones. |
| `notification_worker` | Seleccion SQL, reservas, envio y actualizacion de estados | Infraestructura puede usar SQL; el problema es que tambien posee la politica de entrega sin caso de uso testeable. |
| `chat_service` / `mcp_tools` | LLM, tools, seguridad, auth interna, serializacion | Concretos httpx/config/repositorios; conversion a formato Ollama en modulo de tools. |
| Auth/recetas/privacy/push | ABC y adapters, con grados distintos de separacion | Contratos y SQL en el mismo modulo; schemas HTTP y utilidades criptograficas dentro de persistencia. |

### SOLID, Sin Aplicarlo Como Dogma

| Principio | Diagnostico | Criterio objetivo |
| --- | --- | --- |
| S | Formularios/servicios/adapters con varios motivos de cambio. | Politicas de pauta, entrega, transporte, persistencia y presentacion independientes. |
| O | Cambiar LLM, almacen documental o entrega requiere editar orquestacion. | Ports solo en fronteras sustituibles: repositorios, reloj, CIMA, OCR, push, modelo y correo. |
| L | La memoria no reproduce unicidad dosis/horario, rollback y errores SQL. No se prueba sustitucion bajo el mismo contrato. | Suite compartida de contrato y suite PostgreSQL separada para transacciones/concurrencia. |
| I | TreatmentRepository obliga a depender de 4 grupos de capacidades. | TreatmentRepository, DoseRepository, NotificationPreferencesRepository e IdempotencyRepository; UoW los coordina. |
| D | Interfaces importan SQLAlchemy/Pydantic de transporte; servicios toman settings/concretos/globales. | Aplicacion depende de ports; infraestructura implementa; composition root conecta; dominio no importa infraestructura. |

Un worker en infraestructura puede importar modelos SQLAlchemy. No es necesario
prohibir SQL fuera de una clase llamada repository si el adapter mantiene las
reglas de negocio fuera. Tampoco conviene duplicar cada DTO ni crear un framework
propio de inyeccion. La inversion de dependencias debe reducir acoplamiento real.

### Frontend Actual

| Pieza | Tamano | Separacion con sentido |
| --- | --- | --- |
| TreatmentForm | 444 lineas | Formulario, editor de pauta, seleccion CIMA, validacion/serializacion. |
| PrescriptionOcrPanel | 311 | Adquisicion/camara, transporte OCR, revision y confirmacion; maquina de estados explicita. |
| AuthPage | 274 | Ya contiene subcomponentes por flujo; extraer schemas y formularios reutilizables sin dividir arbitrariamente. |
| TodayPage | 176 | Query/offline, mutacion/invalidation, calculo temporal y presentacion. |
| AppShell | 181 | Shell/navegacion frente a coordinacion sesion, polling, sync y actualizacion PWA. |
| styles.css | 548 | Tokens, componentes compartidos, estilos por feature y responsive. |

Duplicaciones concretas: `localDate`/`todayIso`/`toLocalIso`, `formatTime`, etiquetas
de estados; horarios por defecto en Python y JS; query + cache offline en cuatro
paginas; invalidaciones distribuidas; CIMA por estado local en MedicinePage y
TreatmentForm; formularios manuales junto a Hook Form/Zod para auth; variantes
PageState/State/inline-alert. `UpcomingDoses` es un componente legacy no usado por
la pagina actual. Antes de eliminarlo, comprobar imports y usos de pruebas.

## 6. Arquitectura Objetivo Propuesta

Dependencias: presentacion -> aplicacion -> dominio/ports; infraestructura
implementa ports. `main.py`, CLI y entrada del worker son composition roots.

```text
backend/app/
  domain/          entidades, pauta/horario, estados, errores y ports
  application/     casos de uso, DTO internos y coordinacion transaccional
  infrastructure/
    persistence/sqlalchemy/   adapters, mappers y SQLAlchemyUnitOfWork
    cima/ ocr/ notifications/ auth/ email/ llm/ mcp/
  presentation/    routers, DTO HTTP, dependencias y errores HTTP
  main.py
```

No crear carpetas vacias. Empezar por tratamientos/dosis y extender el patron al
resto solo cuando se mueva comportamiento. PostgreSQL/asyncpg/Alembic siguen;
no SQLite ni migracion a Supabase. Un adapter PostgreSQL alternativo se podra
incorporar despues sin cambiar casos de uso. No se anade IA externa.

Contratos propuestos:

- `TreatmentRepository`: CRUD con propietario y control de version.
- `DoseRepository`: escritura en lote y queries por rango UTC, tratamiento,
  proximas y debidas; no devolver todas para filtrar despues.
- `NotificationPreferencesRepository`: preferencias por usuario.
- `IdempotencyRepository`: claim atomico, huella de request y resultado estable.
- `PrescriptionRepository`, `UserRepository`, `PushSubscriptionRepository` y
  `PrivacyRepository`: conservar las fronteras existentes, afinando contratos.
- `UnitOfWork`: una sesion/transaccion por caso de uso; todos los repositories
  participantes comparten esa sesion. Commit una vez; rollback al fallar.
- `Clock`, CIMA/documentos, OCR, modelo/chat, MCP, entrega push y correo: adapters
  con limites/errores propios. El usuario procede del contexto autenticado, nunca
  de argumentos de herramientas ni de propiedad elegida por el cliente.

Crear/editar calcula y valida antes de persistir; una transaccion realiza el
cambio, conserva historial marcado y guarda la respuesta idempotente. No mantener
una transaccion abierta durante Tesseract, Ollama, CIMA o Web Push. Entrega push
requiere claim/outbox y reintentos por dispositivo, no prometer exactly-once de
una red externa. Borrado necesita caso de uso, autorizacion, retencion y auditoria.

Queries e indices a validar, no aplicar a ciegas: `(user_id, scheduled_at)` para
agenda; `(user_id, treatment_id, scheduled_at)` para historial; indice parcial de
pendientes para proximas; estado/fecha de reintento para deliveries. Mantener
unicidad tratamiento+hora UTC y dosis+suscripcion. Medir con EXPLAIN en PostgreSQL.
Definir tambien coherencia propietario del tratamiento/dosis y constraints de
estados/rangos. Las sesiones SQL no deben salir de infraestructura.

```text
frontend/src/
  app/                router, providers, shell y composition
  shared/             ui, api client, fechas/zonas y hooks transversales
  features/
    auth/ medicines/ prescriptions/ treatments/ calendar/
    notifications/ privacy/ assistant/
  offline/            almacenamiento, cola y coordinacion de sesion
  pwa/                instalacion, actualizacion y service worker
```

Cada feature incorpora solo components/hooks/api/schemas/pages que necesite.
TanStack Query posee el estado remoto; forms poseen borradores, no copias
independientes del servidor. Una fabrica de query keys por usuario y una politica
de invalidacion coordinan Hoy/calendario/proximas. Hooks no deben inferir dosis:
solo transforman y validan la pauta confirmada. Centralizar fechas requiere un
contrato de zona, no solo mover funciones repetidas.

## 7. Migracion Incremental, Sin Saltar Checkpoints

| Checkpoint | Trabajo propuesto | Condicion de salida |
| --- | --- | --- |
| 2 | Characterization tests; ports de tratamientos/dosis; validacion completa; UoW; adapters separados, queries SQL y composition root. Plan de migraciones sin alterar una revision aplicada a ciegas. | Contratos HTTP vigentes, rollback real, concurrencia/idempotencia de repositorios y tests de limites entre capas. |
| 3 | Query keys por usuario, lifecycle de sesion, hooks de mutacion, features y formularios por responsabilidad. | Tests de logout fallido/cambio de cuenta, errores y navegacion; mismo comportamiento valido, build y E2E pertinente. |
| 4 | Auditar pantallas, capturas y tokens; detenerse para aprobar propuesta antes de implementar. | Responsive en siete anchos, teclado/foco/labels/contraste; sin certificacion AA solo por compilar. |
| 5 | Cola ordenada, conflictos, TTL/minimizacion, cifrado, limpieza, actualizacion e instalacion PWA. | Offline/reconexion, dos usuarios/pestanas, abortos y matriz movil/escritorio. |
| 6 | Revision OCR, limites, temporales, caducidad, campos confirmados y enlace CIMA. | Foto/camara/PDF multipagina/manual y casos de baja calidad; ninguna pauta automatica. |
| 7 | Adapter CIMA/documentos, paginacion/errores/retry/cache, fuentes diferenciadas. | Contratos HTTP mockeados y comprobacion oficial controlada; sin informacion inventada. |
| 8 | Estados, DST/zonas, historial, edicion, Hoy, locking e idempotencia funcional. | Casos temporales y varios dispositivos demostrados sin alterar la pauta del usuario. |
| 9 | Claim/retry/entregas por suscripcion, vencidas, SSRF y polling coherente. | Dos workers/dispositivos, fallos temporales, 404/410 y payload generico. |
| 10 | Recuperacion administrativa, revocacion, aislamiento, rate limit y borrado real. | Tests de autorizacion, recuperacion, cascadas, retencion y no contenido medico en logs. |
| 11 | Ports LLM/MCP, evidencia, rechazo, prompt injection, streaming y limites. | SPEC evaluado, tools read-only, ausencia de datos ajenos y respuesta sin evidencia rechazada. |
| 12 | Completar estrategia integral de tests y fixtures representativos. | PostgreSQL/API/frontend y E2E real donde se deba demostrar integracion. |
| 13 | Readiness, despliegue, shutdown, timeouts, backups/restauracion y operacion. | Arranque limpio, upgrade, recuperacion y rollback operativos en entorno desechable. |
| CI separado | GitHub Actions con tests, lint/build y reglas de importacion. | Propuesta y aprobacion propias, sin servicios/secretos reales en tests. |

No se ha adelantado ninguna implementacion. Cada fila conserva el checkpoint
del usuario: revisar -> probar -> aprobar -> commit autorizado. Los riesgos
criticos impiden declarar produccion lista mientras su checkpoint siga pendiente.

Mejoras opcionales: ADR breves para UoW, offline, entrega push y MCP; ESLint/Ruff
con reglas graduales en el checkpoint CI; tipado adicional donde aporte valor;
reglas AST/imports para impedir `domain -> sqlalchemy/fastapi/httpx` y
`application -> presentation/adapters`. No anadir event bus, microservicios,
contenedor DI complejo ni cambiar React Router/PostgreSQL por este informe.

## 8. Pruebas Ejecutadas Y Limites

| Comprobacion | Resultado observado |
| --- | --- |
| Backend `python -m pytest -q --tb=short` | 40 passed. Python 3.14 del `.venv314` existente; 1 aviso Starlette/httpx obsoleto. |
| Backend con `.venv` habitual | Python 3.12.10 disponible; 8 errores de coleccion por dependencias ausentes (`jwt`, `sqlalchemy`). No se modifico ese entorno. |
| Frontend `npm.cmd test -- --reporter=dot` | 7 passed en 5 ficheros. |
| Frontend `npm.cmd run build` | Correcto: Vite, manifest y `dist/sw.js`; 42 entradas precache, 514.79 KiB. Aviso `inlineDynamicImports` obsoleto. |
| Sondas backend sinteticas en memoria | Guardado parcial, PATCH invalido, pausa, idempotencia, DST y bypass del filtro reproducidos (ver tabla inferior). |
| Sonda offline con fake-indexeddb | Orden de acciones invertido por orden de claves reproducido. No usa IndexedDB del navegador real. |
| Lint / typecheck | No hay scripts/configuracion de lint o typecheck en el proyecto. No se afirma que hayan pasado. |
| PostgreSQL / Docker / E2E / capturas | No ejecutados: motor Docker Desktop no disponible al comprobarlo; no hay cambio funcional/visual en este checkpoint. No se usaron cuentas ni datos reales para sustituir estas pruebas. |

El intento inicial backend fallo por `email-validator` ausente en `.venv314`;
ya estaba declarado en `requirements.txt`. Al aprobar el checkpoint se completo
ese entorno mediante `pip install -r requirements.txt`, sin cambiar el fichero de
dependencias. `.venv` usa Python 3.12.10, pero no tiene todas las dependencias
actuales del proyecto. Su fallo inicial de arranque dentro del sandbox era de
permisos, no de Python ausente.
El primer intento Vitest tuvo EPERM en temporales;
repetido con permisos suficientes paso. No son fallos de tests de la aplicacion.

La suite se ejecuto con `DATABASE_URL` vacio, sin leer `.env` y con fixtures
in-memory. Las versiones del entorno local no equivalen a reconstruir la imagen
con requirements en limpio. El build y estas pruebas no prueban PostgreSQL,
entrega push, Tesseract real, SMTP, Tailscale ni Ollama en el PC.

| Sonda | Resultado |
| --- | --- |
| Fallo de `add_doses` al crear | 1 tratamiento permanece almacenado. |
| Pausar tratamiento con dos horas futuras | 2 dosis siguen en proximas. |
| PATCH `specific_times=["25:00"]` | `ValueError`, horario invalido persistido, 0 dosis restantes. |
| Reutilizar clave idempotente para otra dosis | Devuelve esa dosis como `pending`, no aplica tomada ni rechaza el uso de clave. |
| Cada 8 h, Madrid, 29-03-2026 desde 00:00 | Intervalos UTC `[7.0, 8.0]` horas. |
| Horas 02:30 y 03:30 ese dia | 2 dosis pero 1 instante UTC unico. |
| Pregunta fuera de palabras del filtro, sin fuentes | El marcador sin contenido medico atraviesa el filtro. |
| Cola tomada con clave `z-first`, pendiente con `a-second` | Reproduce `[pending, taken]`, contrario al orden de insercion. |

Cobertura actual: endpoints y servicios con memoria/mocks, dos casos de cache
offline, formulario, errores API, Hoy y navegacion. `test_push_schema` inspecciona
payload/constraint, no ejecuta el worker. Los tests de autenticacion usan memoria;
el modo test autoautentica requests sin bearer y oculta parte del comportamiento
normal. El E2E existente es un flujo manual con dos viewports y usuario creado;
no demuestra OCR real, CIMA confirmado, push, aislamiento multiusuario ni conflictos.
No se ha ejecutado contra la base personal del desarrollador.

## 9. Higiene Git Aplicada

- Se anade `.gitattributes`: texto LF, `.bat`/`.cmd` CRLF y binarios explicitos.
- Se normalizan mecanicamente 10 ficheros con CRLF/mixed. El indice ya tenia LF;
  no hay diferencias funcionales en `backend/app`, `backend/tests` o `frontend/src`.
  Se preservan UTF-8 y acentos. No se cambia la configuracion global de Git.
- `.gitignore` excluye `/.tmp/` para dependencias temporales de auditoria.
- `git rm --cached` retira solo del indice el modelo OCR duplicado
  `backend/backend/tessdata/spa.traineddata`; permanece en disco y bajo las reglas
  de ignore existentes. SHA-256 conservado:
  `6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464`.
- Docker instala `tesseract-ocr-spa` y no copia ese directorio duplicado. OCR
  nativo sigue utilizando su instalacion y `TESSDATA_DIR`. No se borra ningun
  modelo del disco ni se reescribe el historial Git. El blob historico permanece.
- `.env`, entornos virtuales, `node_modules`, builds y resultados no se incluyen.
  No se imprimen secretos ni se cambian valores privados. Skills sin cambios.
- La retirada del artefacto queda preparada en el indice; los documentos y reglas
  siguen sin commit. No se hizo push ni se cambio `main`.

Ficheros con normalizacion mecanica: `.gitignore`, `backend/app/api/doses.py`,
`notifications.py`, `treatments.py`, `backend/app/main.py`,
`backend/app/schemas/treatment.py`, `backend/tests/test_treatments.py`,
`frontend/src/components/PrescriptionOcrPanel.jsx`, `TreatmentList.jsx` y
`UpcomingDoses.jsx`. Git no mostrara estos fuentes como cambios si solo eran EOL.

## 10. Revision Manual Del Checkpoint

Desde la raiz del repositorio, sin ejecutar migraciones:

```powershell
git branch --show-current
git status --short
git diff --stat
git diff --cached --stat
git diff --ignore-space-at-eol --exit-code -- backend/app backend/tests frontend/src
git ls-files -- backend/backend/tessdata/spa.traineddata
Test-Path -LiteralPath backend/backend/tessdata/spa.traineddata
git check-ignore -v -- backend/backend/tessdata/spa.traineddata
git ls-files --eol | Select-String 'w/(mixed|crlf)'
```

Esperado: rama de refactor; reglas/documentos modificados y solo el artefacto
retirado del indice. El diff de fuentes esta vacio, `ls-files` del artefacto no
devuelve nada, `Test-Path` devuelve `True` y `check-ignore` indica la regla.
No quedan mixed/CRLF en el texto trackeado actual. No es preciso arrancar la app
para revisar este checkpoint documental.

1. Leer primero los cuatro criticos y la tabla de altos; comprobar que el orden
   de los checkpoints y las fronteras propuestas encajan con el proyecto.
2. Revisar el diff de README y docs: corrige garantias que el codigo no demuestra,
   sin presentar los fallos como ya arreglados.
3. Verificar higiene con los comandos anteriores. No usar `git add .` ni hacer
   commit hasta terminar la revision.
4. Para repetir los tests locales en este equipo, primero identifica la terminal.
   En PowerShell el prompt suele empezar por `PS`; usa:

```powershell
cd backend
.\.venv314\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = ''
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv314\Scripts\python.exe -m pytest -q --tb=short
cd ..\frontend
npm.cmd test -- --reporter=dot
npm.cmd run build
```

En el simbolo del sistema (`cmd.exe`), como en la salida
`C:\ruta\backend>`, la sintaxis `$env:...` no es valida. Usa en su lugar:

```bat
cd backend
.venv314\Scripts\python.exe -m pip install -r requirements.txt
set "DATABASE_URL="
set "PYTHONDONTWRITEBYTECODE=1"
.venv314\Scripts\python.exe -m pytest -q --tb=short
cd ..\frontend
npm.cmd test -- --reporter=dot
npm.cmd run build
```

En otro equipo usa un entorno aislado instalado desde `requirements.txt`,
`DATABASE_URL` vacio y las mismas pruebas. Cierra esa terminal despues para no
reutilizar variables de test en ejecucion normal.
La siguiente fase necesita Docker Desktop operativo y una base de tests separada
para demostrar rollback/migraciones/concurrencia; no usar el volumen personal.

Tras la revision, esperar aprobacion explicita. No hay commit ni avance automatico.
