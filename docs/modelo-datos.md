# Modelo De Datos PostgreSQL

La migracion inicial esta en `backend/alembic/versions/20260720_0001_initial.py`.
La [auditoria del checkpoint 1](auditoria-arquitectura-checkpoint-1.md) detecta que
esa revision importa los modelos actuales y llama a `create_all`/`drop_all`.
Por ello no es aun una instantanea reproducible del esquema historico. El
checkpoint 2 anade la revision explicita y reversible `20260916_0003`, probada
sobre PostgreSQL local. CP13 evita ejecutar esa inicializacion historica sobre
bases nuevas: usa `backend/alembic/baselines/20261019_0006.sql` congelado, stamp
fijo y upgrades posteriores en una transaccion. No se reescriben revisiones
aplicadas, no hay columnas/tablas nuevas ni se regenera el snapshot con los modelos.
[Decision y limites](adr/0006-operational-bootstrap-and-recovery.md).

## Tablas

- `users`: correo unico, nombre visible, rol, zona IANA, hash Argon2id y estado.
- `refresh_sessions`: id estable de sesion (sid), hash rotatorio del `jti`, caducidad absoluta y revocacion.
- `auth_attempts`: presupuesto compartido de intentos con clave HMAC, bucket, contador y caducidad.
- `recovery_codes`: hashes de codigos de un solo uso.
- `password_reset_codes`: hashes de codigos enviados por correo, con caducidad y consumo unico.
- `prescription_scans`: origen, confianza y estado de revision; no conserva el original.
- `prescription_items`: campos de borrador, reemplazados por los revisados al confirmar.
- `treatments`: pauta, origen, recordatorio, zona horaria y version.
- `doses`: fecha UTC, estado, version y marcas de notificacion.
- `notification_preferences`: preferencias por usuario.
- `push_subscriptions`: suscripcion por navegador/dispositivo.
- `notification_deliveries`: entrega por dosis y suscripcion, con unicidad anti-duplicado.
- `notification_local_receipts`: reserva/acuse local por usuario, dosis y dispositivo.
- `idempotency_keys`: mutaciones offline por usuario, accion, recurso, hash de request y respuesta estable.
- `privacy_preferences`: reserva del contrato de privacidad; los originales y chat permanecen desactivados.
- `data_deletion_requests`: solicitudes idempotentes; la eliminacion confirmada de cuenta es una accion separada.
- `audit_events`: eventos tecnicos minimos sin contenido medico.
- `cima_documents`: cache local compartida de texto oficial AEMPS y hash de contenido.

Desde el checkpoint 7, `cima_documents` se escribe mediante UPSERT sobre la
restriccion existente `uq_cima_document` (`nregistro`, `document_type`). Una
descarga mas antigua no sobrescribe una nueva. `fetched_at` describe descarga,
no revision oficial; texto de mas de 24 h o de otra URL no se reutiliza. La
expiracion es de lectura, sin nueva tarea de purga SQL. No hay migracion ni
columnas nuevas en este checkpoint. Cache del catalogo: solo memoria del servidor.

## Propiedad Y Borrado

Tratamientos, dosis, recetas, sesiones, preferencias y suscripciones tienen `user_id` con borrado en cascada. El cliente nunca envia ese campo. La cache CIMA no es personal y no contiene calendario ni recetas.

El checkpoint 10 incorpora borrado propio confirmado por clave + ELIMINAR en
una transaccion y verifica cascadas/rollback en PostgreSQL. Elimina tambien
eventos identificables de auditoria que no tienen FK. No conserva un registro
completed con el id del usuario borrado. La solicitud sola no borra. La politica
operativa de retencion/cifrado de backups sigue pendiente; CP13 anade copia binaria
y verificacion en otra base, sin promover datos antiguos automaticamente.
Desde el checkpoint 6, los
borradores OCR caducan a las 24 horas y se limpian al inicio/cada 15 minutos con
el backend encendido. Tras confirmar se elimina el texto OCR y solo se conservan
campos revisados; una confirmacion distinta posterior devuelve `409`. La propiedad de los items
de receta se deriva del scan, no de un `user_id` propio. Las cascadas no sustituyen
el proceso de borrado ni su verificacion.

La revision `20261012_0004` incorpora `ix_prescription_drafts_created_at`, un
indice parcial de `prescription_scans.created_at` para filas en estado `draft`.
Su rollback retira solo el indice. La creacion de tratamiento admite
`prescription_draft_id` como referencia HTTP de validacion por usuario; no se
ha anadido una columna de relacion historica en `treatments`.

## Concurrencia

`treatments.version` y `doses.version` aplican control optimista. La cola offline envia `expected_version` e `Idempotency-Key`. Un dato obsoleto produce `409` y queda pendiente de revision en el dispositivo.

`expected_version` sigue siendo opcional para compatibilidad. Una clave idempotente
nueva queda ligada a accion, recurso y contenido; un reintento identico recibe la
respuesta original y una reutilizacion distinta produce `409`. Dosis e idempotencia
se guardan en la misma transaccion.

Crear tratamiento+dosis y editar pauta+reconciliar dosis son atomicos mediante Unit
of Work. Hay pruebas de rollback in-memory y PostgreSQL. Orden de cola, resolucion
de conflictos en interfaz y orden de cola se corrigen en el
[checkpoint 5](checkpoint-5-pwa.md). El [checkpoint 8](checkpoint-8-calendario.md)
anade lock de fila del tratamiento, reconciliacion de pendientes por instante UTC
y pruebas concurrentes PostgreSQL. No requiere Alembic nuevo: se conserva
`uq_dose_schedule` y la PK compuesta de idempotencia (`user_id`, `key`).

Las tomadas/omitidas conservan IDs, contenido, notas y timestamps al editar o
cambiar estado de la pauta. Las pendientes futuras coincidentes conservan su ID;
si cambia su contenido confirmado o el recordatorio, aumenta `doses.version`.
Una edicion sin cambio real de la dosis no cambia su version. Pausa/completado/
cancelado elimina solo pendientes futuras; las atrasadas son proyeccion de lectura.
Un borrado explicito del tratamiento, confirmado por el usuario, si borra todo su
historico en cascada. `DELETE /api/treatments/{id}?expected_version=N` evita borrar
una version distinta; el parametro sigue siendo opcional para clientes anteriores.

Las mutaciones esperan el mismo lock padre antes de validar version o editar dosis.
Dos peticiones simultaneas con la misma clave y cuerpo se reproducen una sola vez;
reutilizar la clave con otra dosis/accion produce `409`, sin mutacion parcial ni
error SQL sin controlar. El adaptador in-memory serializa transacciones solo para
tests; la ejecucion normal sigue requiriendo PostgreSQL.

El PATCH de dosis admite `occurred_at` opcional con zona horaria. Para tomadas se
guarda en `taken_at`, convertido a UTC; `updated_at` sigue siendo la hora del
servidor. Se incorpora al hash idempotente solo cuando aparece, conservando los
contratos y hashes de clientes anteriores. No requiere migracion. Una captura
mas de cinco minutos en el futuro produce conflicto sin persistencia parcial.

IndexedDB v2 no es una base definitiva: guarda snapshots minimizados cifrados
con caducidad y una cola por generacion de sesion. Las acciones de v1 requieren
revision antes de descartarlas o registrarlas de nuevo; no se reproducen
automaticamente. Logout limpia el almacen local, no borra datos de PostgreSQL.

## Indices De Dosis

La revision `20260916_0003` incorpora:

- `(user_id, scheduled_at)` para calendario por fecha.
- `(user_id, scheduled_at) WHERE status = 'pending'` para proximas tomas.
- `(user_id, scheduled_at) WHERE status = 'pending' AND notification_scheduled AND NOT notification_sent` para recordatorios debidos.

Se mantienen los indices simples y la unicidad `(treatment_id, scheduled_at)`;
su posible consolidacion debe basarse en planes `EXPLAIN` con carga representativa.

## Evolucion

### Notificaciones - Revision 20261016_0005

Migracion aditiva y reversible del checkpoint 9:

- `notification_deliveries`: anade `attempt_count`, `next_attempt_at`,
  `lease_token`, `lease_expires_at` y `sent_at`. Conserva la unicidad
  `(dose_id, subscription_id)` y los FKs con cascada.
- Estados operativos: `queued`, `sending`, `retry`, `sent`, `failed`, `expired`,
  `cancelled`; `pending` se admite como legado. `sent` significa aceptado por
  el proveedor, no recibido/leido. `gone` transitorio elimina la suscripcion y
  sus entregas en cascada; no se conserva un historial de endpoints invalidados.
- Los antiguos `pending`/`failed` pasan a retry, sin conservar errores crudos;
  los `sent` reciben fecha desde `attempted_at`. Solo se reintenta si sigue
  pendiente, habilitada y dentro de la ventana. No se borra historial clinico.
- Indice parcial `ix_notification_delivery_ready(next_attempt_at, lease_expires_at)`
  para estados activos. La consulta de dosis ya no depende del indice legado con
  `NOT notification_sent`: usa filtros de pendiente/fecha/recordatorio y los
  indices existentes; revisar EXPLAIN con volumen real antes de consolidarlos.
- `notification_local_receipts`: PK `(user_id, dose_id, device_id)`, token de
  reserva, caducidad y `sent_at`. Usuario/dosis borran recibos en cascada. El UUID
  identifica un perfil navegador/cuenta para deduplicar, no autentica al usuario.
- El agregado `doses.notification_sent` solo se considera positivo cuando las
  suscripciones activas tienen entrega aceptada. Puede quedar conservadoramente
  desactualizado al eliminar una suscripcion; nunca decide el envio. Un acuse
  local no lo cambia. Notificacion y version clinica de dosis son independientes.

Rollback retira solo campos, indice y recibos nuevos; convierte entregas no
enviadas a `failed`. Pierde metadata de retry/local, no tratamientos/dosis.
Probado upgrade fresco, downgrade a `0004` y upgrade a `0005` con datos sinteticos
en una base aislada. No ejecutar downgrade sobre la base habitual para probar.
La deuda historica de `create_all` en la revision inicial sigue abierta.

Cada cambio se entrega como una nueva revision Alembic. No se debe usar `Base.metadata.create_all` en produccion; `AUTO_CREATE_TABLES` permanece desactivado en Docker.

### Cuentas - Revision 20261019_0006

- Anade `push_subscriptions.session_id` nullable e indice; las filas heredadas se
  conservan con NULL y quedan inactivas hasta reenlace explicito. El worker
  comprueba sesion vigente/cuenta activa. El cliente nunca elige el sid.
- Crea `auth_attempts(key, bucket)` con contador e indice de caducidad. La clave
  es HMAC, no email/IP en claro. Los presupuestos se confirman aunque falle auth.
- `refresh_sessions` conserva esquema: el id se reutiliza como sid y el hash se
  sustituye con CAS; expiracion no se prolonga. Leer/rotar/borrar identidad es un
  agregado transaccional, con lock de usuario anterior al resto de operaciones.
- No borra usuarios, suscripciones ni datos clinicos. Rollback retira metadata
  nueva y requiere desplegar codigo compatible; no recrea credenciales revocadas.
  Probado upgrade/downgrade/upgrade en base UUID, conservando dosis y altas viejas.
- Retencion horaria acotada de contadores, codigos caducados, sesiones revocadas,
  entregas/recibos y auditoria: [tabla de plazos](privacy.md#datos-y-retencion).
  El borrado de cuenta no depende de esperar esos plazos.

### Asistente - Checkpoint 11

No hay cambios de tablas ni migraciones en esta fase. No se guardan chats,
prompts, respuestas del modelo o fixtures adversarios en PostgreSQL. La cache de
documentos CIMA no es historial de conversaciones. Se propone un contrato de
evidencias efimero por turno, implementado en la [opcion A](checkpoint-11-asistente-auditoria.md). El modelo nunca
elige el usuario propietario y no tendra herramientas de escritura.

Los presupuestos del chat reutilizan auth_attempts, con clave HMAC por usuario
y ventana de un minuto; no guardan preguntas ni email. CimaDocumentRow.content_hash
incluye la version paragraphs-v2 para renovar extracciones antiguas sin conservar
un segundo catalogo de tipos. No es firma del organismo ni validacion semantica.

### Datos De Pruebas - Checkpoint 12

No hay nuevas tablas ni migraciones. La suite completa usa
`app_medica_verification` en un PostgreSQL 16 tmpfs exclusivo del proyecto
generado `app-medica-test-<id>`. Las pruebas de migracion crean/borran bases hijas
con identificadores de prueba. No se reutiliza `app_medica` ni su volumen Docker.
Las fixtures SQL se ejecutan en otra base `app_medica_test_repositories`, para
mantener el esquema y los datos del navegador independientes de las suites
backend. Ambas bases arrancan con Alembic y sus revisiones existentes.
El ejecutor no anade un create_all alternativo: sigue las revisiones. La deuda
de la revision inicial que importa metadata actual sigue descrita al inicio de
este documento y no se resuelve en CP12.

Solo se crean cuentas y pautas sinteticas; el registro de medicamento/documento
del recorrido oficial se obtiene de CIMA vivo, sin inventarlo. El nuevo flujo
comprueba que revisar una receta no crea tratamiento automaticamente y que
marcar tomada se conserva tras recargar desde PostgreSQL.
El escenario de dos cuentas rechaza lectura y mutacion de recursos ajenos.

Las cuentas temporales nuevas se borran al terminar cada recorrido; el resto del
estado de pruebas desaparece con el contenedor tmpfs, incluso tras un test fallido
si la limpieza final puede ejecutarse. Logs/trazas fuera del repo pueden conservar
datos sinteticos y tokens efimeros: no publicarlos indiscriminadamente.
[Estrategia, protecciones y limites](testing.md).
