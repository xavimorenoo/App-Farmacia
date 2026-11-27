# Checkpoint 8 - Tratamientos, Dosis Y Calendario

Fecha: 2026-10-16. Estado: implementado, verificado y aprobado manualmente.
Rama: `refactor/clean-architecture-production-readiness`.
Checkpoint 7 cerrado en `ff0eb52`, sin push. El usuario aprueba el cierre y commit
del 8 el 2026-10-16 y autoriza comenzar exclusivamente el checkpoint 9.
Decision tecnica: [ADR 0002](adr/0002-calendar-time-history-concurrency.md).

## Caracterizacion

Antes de cambiar la implementacion se ejecutaron once casos de regresion sobre
el codigo anterior. Fallaron los once:

- Cada 8 horas producia intervalos de 7/9 horas reales durante DST.
- Una hora fija inexistente o repetida se aceptaba sin revision.
- Pausar regeneraba dosis futuras pendientes.
- Editar solo instrucciones sustituia IDs de pendientes.
- Crear tratamientos pausados/completados/cancelados generaba tomas.
- Horas equivalentes no canonicas podian duplicarse (`08:00` y `8:00`).
- Un tratamiento pausado seguia apareciendo en recordatorios debidos atrasados.

La revision adicional detecto formulario que se reiniciaba al recibir datos nuevos,
version original reemplazada por la remota, cancelacion de nota que omitia la toma,
y diferencias entre la zona del navegador y la usada por la API.

## Cambios Y Reglas

### Fechas

- `every_hours`: primera toma en la zona de la pauta, despues intervalos en UTC.
  El intervalo cuenta horas reales; la hora local puede cambiar al cambiar DST.
- `specific_times` y `times_per_day`: horas fijas locales de la pauta, sin desplazar
  la hora al cambiar DST. El formato nuevo debe ser `HH:MM` y no repetirse.
- Una hora fija inexistente o ambigua devuelve `422`, con fecha, hora y zona.
  Se pide revision con medico/farmaceutico y no se guarda parcialmente. No se
  elige una repeticion, se duplica ni se desplaza por decision de la app.
- El calendario usa `[medianoche, siguiente medianoche)` de la cuenta, convertido
  a UTC. Los dias DST de Madrid tienen 23/25 horas, no se fuerzan a 24.
- La zona de una pauta se cambia solo desde el selector explicito. Hoy/calendario/
  proximas muestran la zona IANA de la cuenta, incluso en otro huso del dispositivo.
- Maximo de 10000 dosis en un plan generado; error controlado, nunca truncado.
  No se limita un intervalo a 24 horas ni se altera la pauta para ajustarla.

### Historial Y Edicion

- Pausado/completado/cancelado: sin generacion nueva, se retiran solo pendientes
  futuras. Tomadas, omitidas y pendientes pasadas se conservan.
- Reactivar: genera a partir de ahora; no rellena artificialmente dias de pausa.
- Edicion de pauta: reconcilia por instante UTC. Mantiene IDs de pendientes
  coincidentes, elimina solo pendientes futuras que dejan de corresponder y anade
  las nuevas. Las tomadas/omitidas conservan datos, notas, IDs y timestamps.
- Editar nombre/dosis/instrucciones/recordatorio actualiza solo pendientes futuras,
  sin reemplazar sus IDs. Una dosis sin cambio real conserva su version.
- `missed` sigue siendo una proyeccion de lectura de `pending` pasada, no una
  escritura automatica. Offline se aplica la misma regla sin modificar el snapshot.
- Proxima toma significa pendiente futura. Las atrasadas siguen en su dia de agenda.
- El borrado explicito confirmado del tratamiento sigue borrando todo su historico.
  No equivale a pausar ni completar. La app envia version tambien al eliminar.

### Concurrencia Y Frontend

- SQLAlchemy aplica lock padre del tratamiento antes de edicion, borrado y accion
  de dosis, en una sola transaccion. Relee dosis/version despues de esperar.
- `expected_version` obsoleta devuelve `409`; no se sobrescribe automaticamente.
  Sigue siendo opcional en API por compatibilidad; el frontend siempre la envia.
- Idempotencia se vuelve a comprobar tras el lock. INSERT ON CONFLICT detecta
  colisiones entre tratamientos; dosis+registro hacen rollback juntos. Un reintento
  identico devuelve su primera respuesta, sin volver a incrementar la version.
- El adaptador de memoria serializa Unit of Work solo para tests. PostgreSQL
  sigue siendo obligatorio en ejecucion normal. No se anade SQLite ni migracion.
- El formulario conserva el texto y version inicial al refrescar. Tras conflicto
  ofrece Cargar version actual con confirmacion de descarte de la edicion local.
- Hoy/calendario/proximas/tratamientos consultan cada 30 s con la pagina visible.
  Hoy avanza de fecha al pasar medianoche. Las mutaciones invalidan vistas relacionadas
  al guardar y en conflicto, sin recargar la pagina.
- Cancelar la nota de omision no omite la dosis. Las acciones se desactivan mientras
  se guarda. Los dias del selector mantienen al menos 44 px incluso a 320 px.
- La prueba de eliminacion encontro el menu tapado por la barra inferior en movil.
  `ActionMenu` elige arriba/abajo segun espacio disponible, limita altura con scroll
  y mantiene foco/Escape. No se fuerza el click en tests para ocultar el fallo.

## Verificacion

Los tests usan solo datos sinteticos. Resultados ejecutados sobre codigo actual:

| Comprobacion | Resultado |
| --- | --- |
| Backend completo, PostgreSQL y OCR reales | 147 aprobados |
| Vitest / Testing Library, dos workers | 81 aprobados |
| Vite + Workbox | Correcto, 40 entradas, 529,36 KiB |
| E2E Edge, escritorio 1440x900 y movil 390x844 | 28 aprobados en la pasada completa final |
| Visual: Hoy, editor, menu de tratamiento, calendario y proximas | 40 casos, ocho anchos 320-1440, sin overflow ni botones menores de 44 px |
| Alembic | `20261012_0004 (head)`, sin nueva migracion |
| Docker | Backend, frontend y PostgreSQL saludables; MCP y scheduler arrancados |
| `git diff --check` | Correcto |

E2E completo se ejecuto de nuevo tras corregir el menu movil: 28/28. La primera pasada
de 28 casos encontro ese fallo y un timeout puntual de 5 s de la camara sintetica
movil; los cuatro tests de acceso/permiso de camara pasaron en repeticion aislada,
sin tocar OCR, aumentar timeouts ni ocultar la asercion. Esto no certifica hardware.
No hay scripts de lint/typecheck configurados; no se afirma haberlos ejecutado.

Capturas/mediciones sinteticas fuera del repo:
`%TEMP%/app-medica-checkpoint-8`.
Se revisaron capturas de movil y escritorio; las comprobaciones visuales simulan
la API y separan layout de los E2E que usan PostgreSQL y autenticacion reales.

Comandos desde la raiz:

```powershell
docker compose up -d --build backend frontend mcp scheduler
docker compose run --rm --no-deps -e RUN_REAL_OCR=1 -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os,pytest; os.environ['TEST_DATABASE_URL']=os.environ.pop('DATABASE_URL'); os.environ.pop('MCP_INTERNAL_URL', None); raise SystemExit(pytest.main(['-q','--tb=short']))"
```

Desde `frontend`:

```powershell
npm.cmd test -- --maxWorkers=2
npm.cmd run build
npm.cmd run test:e2e -- --workers=1 --reporter=list
```

Las pruebas PostgreSQL de calendario crean usuarios sinteticos propios y eliminan
solo esos usuarios al terminar; no vacian tablas existentes. E2E registra cuentas
de prueba `calendar-...@example.com`; no representan personas ni envian correo.
Browser plugin not available: se usa Playwright con Edge instalado, no camara fisica.

## Revision Manual

App reconstruida: [Hoy](http://localhost:8080/hoy). No cambies `.env` ni borres volumen.

1. Acepta Actualizar ahora para cargar el nuevo shell PWA.
2. Crea un tratamiento de prueba para manana, horas `08:00` y `20:00`, en Madrid.
   Comprueba zona, nombre, dosis e instrucciones introducidos por ti.
3. En Hoy, omite la primera: debe aparecer la siguiente sin recargar. En calendario,
   comprueba Omitida, vuelve a Pendiente y marca Tomada. Cancelar la nota de una
   omision no debe cambiar el estado.
4. Edita instrucciones, luego la pauta: las tomas ya marcadas deben conservarse.
   Pausa: desaparecen pendientes futuras, no el historico marcado. Reactiva y
   comprueba que solo se generan pendientes futuras. Prueba Completar y Cancelar.
5. En otra sesion del navegador inicia la misma cuenta. Abre el mismo tratamiento
   en ambas, edita en una y guarda en la otra. Guardar la version vieja debe mostrar
   conflicto sin descartar tu texto. Cargar version actual pide confirmacion.
6. Cambia solo la zona del dispositivo y verifica la hora de la cuenta. Si cambias
   explicitamente la zona de la pauta, revisa las futuras, no el historico marcado.
7. En datos de prueba, pauta fija `02:30`, Madrid, `2027-03-28` o `2027-10-31`:
   debe rechazarla y explicar el cambio horario, sin crear tratamiento ni dosis.
   Para una pauta cada 8 horas, comprueba intervalos UTC de 8 horas durante DST.
8. En movil, revisa selector de dias, acciones y desplazamiento sin quedar bajo la
   barra inferior. Prueba offline solo con agenda descargada y reconexion con revision.

## Limites Y Siguiente Checkpoint

- No hay migracion correctora automatica de dosis creadas por versiones antiguas:
  no se reescribe historico ni se infiere una pauta medica. Revisa esas pautas.
- Horas ambiguas no tienen aun excepciones por fecha ni selector de fold. Requieren
  aclaracion profesional y una pauta explicita compatible, no una eleccion automatica.
- Si una toma futura ya se marco, una edicion no la borra, aunque deje de coincidir
  con la nueva pauta. El usuario debe revisar su historial; la app no deduce dosis.
- Una cola offline referida a una pendiente retirada por edicion/pausa recibe `404`
  y exige revision, no se reasigna a una nueva dosis. No se inventa agenda offline
  para dias que no se descargaron.
- La sincronizacion entre dispositivos usa polling/foco, no WebSocket. Un navegador
  suspendido no garantiza refresco a los 30 s. Se requiere reloj del servidor correcto.
- Las pendientes atrasadas conservadas pueden ser elegibles de nuevo al reactivar;
  la politica de caducidad/ventana de entrega se revisara en el checkpoint 9.
- El scheduler solo recibe el filtro de tratamiento activo. Auditoria de entregas,
  reintentos y carrera pausa/envio permanece para el 9; no se valida push aqui.
  La antelacion por tratamiento aun no se aplica: due/worker siguen usando la
  preferencia global. Se unificara con la politica de canales/dispositivos del 9.
- Android/iOS fisicos, carga representativa, soporte clinico y produccion siguen
  pendientes. Persisten avisos heredados Starlette/httpx y Workbox/Vite.
- No se rehace OCR/CIMA, no se modifica IA, autenticacion ni configuracion privada.

## Archivos

- Backend: dominio/reglas, servicio y puertos de tratamientos, adapters memory y
  SQLAlchemy, router de tratamientos y filtro minimo del scheduler.
- Frontend: Hoy, calendario, proximas tomas, formulario/lista/API/hooks de tratamientos,
  acciones/proyeccion offline de dosis, fechas, reloj, menu compartido y CSS del selector semanal.
- Tests: regresiones de calendario, concurrencia PostgreSQL, formulario, fechas,
  reloj, dosis/offline y E2E `calendar.spec.js`.
- Documentacion: README, arquitectura, modelo de datos, instalacion y roadmap.
  ADR 0002 registra el contrato temporal, historial y concurrencia.

Lista de codigo y tests para revisar el diff (rutas relativas al repositorio):

```text
backend/app/api/treatments.py
backend/app/application/treatments/ports.py
backend/app/application/treatments/service.py
backend/app/domain/treatments/rules.py
backend/app/infrastructure/persistence/memory/treatments.py
backend/app/infrastructure/persistence/sqlalchemy/treatments.py
backend/app/workers/notification_worker.py
backend/tests/test_treatments.py
backend/tests/test_calendar_regressions.py
backend/tests/test_calendar_postgres_concurrency.py
frontend/e2e/calendar.spec.js
frontend/src/app/styles.css
frontend/src/features/calendar/pages/CalendarPage.jsx
frontend/src/features/doses/components/DailyDoseCalendar.jsx
frontend/src/features/doses/components/DoseCard.jsx
frontend/src/features/doses/components/DoseCard.test.jsx
frontend/src/features/doses/hooks/useDoseMutation.js
frontend/src/features/doses/model/doseStatus.js
frontend/src/features/doses/model/offlineDoseState.js
frontend/src/features/doses/model/offlineDoseState.test.js
frontend/src/features/doses/pages/UpcomingPage.jsx
frontend/src/features/today/pages/TodayPage.jsx
frontend/src/features/treatments/api/treatments.js
frontend/src/features/treatments/components/TreatmentForm.jsx
frontend/src/features/treatments/components/TreatmentForm.test.jsx
frontend/src/features/treatments/components/TreatmentList.jsx
frontend/src/features/treatments/components/TreatmentScheduleFields.jsx
frontend/src/features/treatments/hooks/useTreatmentMutations.js
frontend/src/features/treatments/model/treatmentForm.js
frontend/src/features/treatments/pages/TreatmentsPage.jsx
frontend/src/shared/hooks/useClock.js
frontend/src/shared/hooks/useClock.test.js
frontend/src/shared/ui/ActionMenu.jsx
frontend/src/shared/ui/ActionMenu.test.jsx
frontend/src/shared/utils/dateTime.js
frontend/src/shared/utils/dateTime.test.js
```

Git: cierre mediante commit propio autorizado el 2026-10-16, sin push. El hash se
registra en el roadmap durante el checkpoint siguiente. El 9 requiere una nueva
revision y aprobacion antes de su propio commit.

Referencia tecnica: [ZoneInfo y fold (Python)](https://docs.python.org/3/library/zoneinfo.html).
