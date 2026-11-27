# Roadmap

## Estado Actual

El plan de checkpoints 0 a 14, incluido el 4.5, esta completado, aprobado e
integrado en main desde el 2026-11-01, en
`982f19940b14c2f00affad25c3fd0ae05fd84f80`.
CI de main correcto:
360 backend, 123 frontend y 42 E2E core, build y operacion aislada.
La instalacion/aceptacion en el HP y las pruebas fisicas no se dan por ejecutadas.

## Historial Del Plan Aprobado

Los estados, recuentos y menciones a "sin push" de las entradas siguientes son
historicos. No indican trabajo de desarrollo pendiente en la version actual.

- Checkpoint 0: auditoria Git aprobada; rama de trabajo
  `refactor/clean-architecture-production-readiness`.
- Checkpoint 1: auditoria de arquitectura aprobada y committeada.
  Ver [hallazgos, evidencias y plan incremental](auditoria-arquitectura-checkpoint-1.md).
- Checkpoint 2: refactor Clean Architecture de tratamientos/dosis aprobado,
  verificado y committeado en `1ad4346`.
- Checkpoint 3: refactor frontend por funcionalidades, query keys por usuario,
  lifecycle de sesion y hooks de mutacion implementado, verificado y aprobado
  tras revision manual el 2026-10-03, commit `dde0416`.
- Checkpoint 4: [maqueta aprobada](propuesta-ui-checkpoint-4.md) el 2026-10-10,
  diseño implementado en las paginas reales y dos bugs del formulario corregidos:
  valores iniciales `null` y horas nuevas duplicadas. Tokens, responsive, foco,
  contraste y pruebas del flujo de receta/tratamiento actualizados.
  [Informe y revision manual de la app real](implementacion-ui-checkpoint-4.md).
  Revision manual aprobada el 2026-10-10; cerrado en `a821e86`, sin push.
- Checkpoint 4.5: acceso movil a Tratamientos, con lista, alta manual y acceso
  al escaneo existente. [Implementacion y pruebas](checkpoint-4.5-tratamientos-movil.md)
  terminadas y aprobadas manualmente el 2026-10-10; cerrado en `99c1f6c`, sin push.
- Checkpoint 5: auditoria de la PWA real, offline, aislamiento del almacenamiento,
  actualizacion y sincronizacion. [Informe y revision manual](checkpoint-5-pwa.md).
  Implementado y verificado (52 tests frontend, 51 backend PostgreSQL, 12 E2E),
  aprobado manualmente el 2026-10-12; cerrado en `0aa03e0`, sin push.
  Pruebas fisicas y Web Push pendientes.
- Checkpoint 6: [recetas/OCR y revision manual](checkpoint-6-recetas-ocr.md),
  implementado y verificado el 2026-10-15 (79 tests backend con PostgreSQL y OCR
  reales, 69 frontend, 22 E2E y build). Aprobado condicionalmente el 2026-10-15
  tras corregir los errores de camara y verificar regresiones; cerrado en
  `9f2ee54`, sin push. Camara fisica sujeta a permisos y comprobacion del PC.
- Checkpoint 7: [CIMA/AEMPS](checkpoint-7-cima-aemps.md), implementado y verificado
  con 114 tests backend, 72 frontend, 24 E2E, build y consulta publica controlada.
  Aprobado por el usuario el 2026-10-15 con retirada de codigos del aviso de
  camara; cerrado en `ff0eb52`, sin push.
- Checkpoint 8: [tratamientos, dosis y calendario](checkpoint-8-calendario.md),
  implementado y aprobado manualmente el 2026-10-16. Corrige DST, pausa y edicion,
  conserva historico, reconcilia pendientes y verifica concurrencia PostgreSQL
  y dos sesiones de navegador. Cerrado en `ad32219`, sin push.
- Checkpoint 9: [notificaciones por suscripcion y dispositivo](checkpoint-9-notificaciones.md).
  Implementado: leases, retry acotado, caducidad, endpoints push permitidos,
  reservas locales entre pestanas y controles de cuenta/dispositivo separados.
  Revision manual y cierre aprobados el 2026-10-16; cerrado en `531fc59`, sin push.
- Checkpoint 10: [usuarios, autenticacion y privacidad](checkpoint-10-usuarios-privacidad.md)
  implementado: sesiones revocables, recuperacion administrativa al titular,
  limites compartidos y borrado confirmado transaccional. Validacion manual y
  cierre aprobados el 2026-10-19, sin push.
- Checkpoint 11: [asistente Ollama/MCP basado en evidencias](checkpoint-11-asistente-auditoria.md).
  Opcion A aprobada el 2026-10-20: ports LLM/tools, seleccion de IDs efimeros,
  renderizado por el host, scope, presupuestos y cancelacion. Sin prosa clinica
  libre. Verificado: 304 backend completos + 80 focalizados finales, 119 frontend,
  40 E2E de regresion + 4 del asistente, build y Docker. Validacion manual y
  cierre/commit aprobados el 2026-10-20, cerrado en `da5d09f`, sin push.
  Checkpoint 10 cerrado en `7a0195b`.
- Checkpoint 12: [estrategia de pruebas](testing.md) y [verificacion aislada](checkpoint-12-testing.md)
  implementadas y verificadas: 319 backend, 119 frontend, 48 E2E sin skips,
  build y compileall. PostgreSQL tmpfs con bases migradas separadas, protecciones
  de entorno, recorrido OCR/CIMA real hasta tomada y aislamiento entre navegadores.
  Validado por el usuario el 2026-10-21: su perfil full tambien pasa todas las
  etapas. Ajuste menor act solo en tests, 119 frontend y build repetidos correctos.
  Cerrado en `b54a4d7`, sin push. Sin cambios medicos.
- Checkpoint 13: [operacion y recuperacion](checkpoint-13-operacion.md), implementado
  y verificado: 341 backend, 119 frontend, 50 E2E y build. Validacion de cierre
  delegada al agente y commit autorizados por el usuario el 2026-10-21.
  Liveness/readiness,
  migracion atomica desde snapshot fijo, pools/cierre, limites, logs privados,
  headers y copias binarias con restauracion separada. No modifica datos reales
  durante sus pruebas. Incluye fallo/recuperacion real de PostgreSQL, rotacion de
  claves sinteticas y cambio forzado de IP del backend sin reiniciar Nginx.
  Cerrado en `3991c34`, revalidado y publicado el 2026-10-26. Informes y limites
  revisados por delegacion el 2026-10-31, sin tocar datos habituales.
- Los commits de los checkpoints anteriores estan publicados desde el 2026-10-26
  en `refactor/clean-architecture-production-readiness`; las menciones historicas
  a "sin push" describen su estado en la fecha original, no el estado actual.
- Checkpoint 14 / CI: inicio autorizado por el usuario el 2026-10-31. Ultimo
  checkpoint del plan incremental actual; no implica certificacion de produccion.
  Implementado y verificado localmente el 2026-11-01: [informe](checkpoint-14-ci.md)
  y [guia CI](ci.md). Ruff/ESLint, imports del nucleo y Actions con PostgreSQL tmpfs.
  Pasada final: 355 backend, 123 frontend, 42 E2E Chromium y 30 etapas correctas;
  full previo: 50 E2E Edge con CIMA/Ollama reales. Corrige preparacion de permisos,
  presupuesto de credenciales y reloj de tests, sin cambiar pautas ni limites.
  No se despliega ni se conecta el runner al PC. Aprobado el 2026-11-01, con
  validacion delegada y commit/push autorizados a la rama de refactor. Cerrado y
  publicado en `9ffbf2a`, con ambos jobs de
  Actions #1
  correctos: 355 backend, 123 frontend, 42 E2E, build y operacion aislada. Sin
  fusionar main ni modificar sus reglas de proteccion.
  La segunda ejecucion (`f32317d`) detecta un E2E de captura sintetica intermitente
  (41/42). Se sincroniza la prueba con la respuesta OCR y se anaden diagnosticos
  seguros. El cierre requiere tambien CI correcto en el ultimo commit.
  La repeticion local pasa 357 backend/123 frontend/42 E2E. CI #3 acredita camara
  pero descubre una carrera de la prueba de actualizacion PWA: se espera su recarga
  antes de consultar el worker, sin cambiar el runtime. Ver seguimiento del informe.

No hay un checkpoint 15 definido o autorizado. La integracion en main ya fue
autorizada y realizada. Quedan las pruebas fisicas y la deuda operativa declaradas;
no se considera produccion certificada por terminar este plan ni se abren fases
nuevas automaticamente.

La lista de fases historicas describe funcionalidades incorporadas, no garantiza
que sean aptas para produccion. La auditoria identifica bugs reproducidos y
limites que siguen abiertos. No se avanza ni se hace commit sin aprobacion.

## Fase 1 - CIMA Y Base Tecnica

Estado: completada.

- FastAPI y React/Vite.
- Busqueda y detalle CIMA/AEMPS.
- Tests y contratos normalizados.

## Fase 2 - Recetas Y Revision

Estado: completada.

- Camara, imagen, PDF y entrada manual.
- OCR Tesseract `spa` con preprocesado.
- Extraccion determinista de medicamento, dosis, frecuencia, duracion e instrucciones.
- Revision manual explicita. Desde receta confirmada, busqueda CIMA y seleccion
  o aceptacion expresa de no vincular; fechas y pauta requieren entrada manual
  y confirmacion final antes de crear el tratamiento.

## Fase 3 - Usuarios Y Recordatorios

Estado: completada en local.

- Autenticacion.
- Recordatorios configurables por usuario.
- Preferencias de privacidad y borrado de datos.
- PostgreSQL, aislamiento por usuario, sesiones rotatorias y recuperacion.
- Web Push generico y polling de respaldo.

Implementado y aprobado en checkpoint 10: borrado propio con clave,
retencion acotada de metadata, recuperacion sin suplantacion y sesiones compartidas.
CP13 incorpora herramientas de copia/restauracion verificadas con datos sinteticos.
Quedan su politica de cifrado/retencion/operacion, plazos de altas heredadas, verificacion de email,
exportacion/portal de derechos y validacion fisica multibrowser de Web Push.

## Fase 4 - Calendario Y Sincronizacion

Estado: completada en local.

- Tratamientos y dosis estructuradas.
- Pantalla Hoy, calendario y proximas tomas.
- UTC, zonas IANA, control de versiones e idempotencia.
- PWA responsive con resumen offline cifrado y cola de mutaciones.

Corregido en checkpoint 2: PATCH invalido sin persistencia parcial, atomicidad e
idempotencia vinculada a request/recurso, con rollback real en PostgreSQL.

Corregido en checkpoint 3: estructura frontend por funcionalidades, formularios
divididos por responsabilidad, utilidades de fecha/estado unificadas, cache remota
aislada por usuario y limpieza local ante logout fallido o cambio de cuenta.

Corregido en checkpoint 8: DST, pausa/completado/cancelado, historial, identidad
de pendientes, cambio explicito de zona de pauta, medianoche y conflictos entre
dispositivos. Ver informe para limites, revisiones y pruebas. No se recalculan
automaticamente las dosis historicas de versiones anteriores.

Pendiente: dispositivos/navegadores fisicos. Checkpoint 9 de entregas push por
suscripcion aprobado manualmente el 2026-10-16.

## Fase 5 - Asistente Local

Estado: opcion A implementada en CP11, validada manualmente y cierre aprobado.

- Ollama `qwen3:8b` configurable.
- MCP interno con herramientas de calendario y CIMA de solo lectura.
- SSE con progreso previo a las tools; tres rondas de planificacion + una seleccion.
- IDs efimeros y renderizado de datos/citas por el host; no prosa clinica del LLM.
- Historial efimero, sin persistencia ni logs.

Los ocho fallos adversarios inicialmente reproducidos pasan ahora sin xfail.
Probado el modelo local configurado lfm2.5-thinking:latest, calendario sintetico y
documento CIMA real. No se ha cambiado el modelo, env privado o esquema SQL.
Pendiente: pertinencia y calidad documental, carga/hardware, modelos adicionales,
MCP Inspector y evaluacion independiente. No se certifica seguridad clinica.

Posible futuro, fuera de CP11: estudiar un MCP web con fuentes sanitarias permitidas,
privacidad y procedencia por fragmento. No se anade busqueda general ni se considera
una cita por si sola prueba de verdad o aplicabilidad.
La consulta publica debera separarse de recetas, identidad e historial: no se
enviarian esos datos al buscador ni se permitiria acceso web arbitrario al modelo.

## Fase 6 - Endurecimiento

- Automatizar backups cifrados y pruebas de restauracion.
- Monitorizacion local sin contenido medico.
- Operacion de derechos y reaplicacion de supresiones tras restaurar backups.
- Pruebas E2E continuas en Chrome, Edge, Android e iOS instalado.
- Rotacion guiada de JWT, VAPID y credenciales PostgreSQL.
