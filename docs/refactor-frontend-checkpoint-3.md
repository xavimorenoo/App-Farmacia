# Checkpoint 3 - Refactor Frontend

Estado: IMPLEMENTADO, VERIFICADO Y APROBADO TRAS REVISION MANUAL EL 2026-10-03.

## Objetivo

Reorganizar React por funcionalidades y separar responsabilidades sin redisenar
la interfaz, cambiar contratos HTTP ni alterar la pauta medica. El rediseño visual
y su auditoria responsive pertenecen al checkpoint 4.

## Cambios

- `app/` contiene router, shell, composicion y efectos globales pequenos.
- `features/` agrupa paginas, componentes, hooks, modelo y API por caso de uso.
- `shared/` contiene cliente HTTP, query keys, UI comun, PWA, IndexedDB y fechas.
- Las paginas continúan cargandose con `React.lazy` mediante imports directos.
- `AppShell` delega sincronizacion, actualizacion PWA y polling de avisos en hooks.
- Dosis y tratamientos usan hooks de mutacion compartidos.
- Todas las query keys medicas incluyen el identificador del usuario.
- Logout y cambio de cuenta eliminan cache remota y datos offline de la cuenta
  anterior, incluso cuando falla la revocacion remota.
- Tratamientos, OCR y autenticacion se dividieron por responsabilidades reales.
- Fecha local, formato horario, tiempo relativo y estado de dosis tienen una unica
  implementacion.
- Una prueba arquitectonica protege `app/features/shared` y la independencia de
  `shared`.
- La imagen backend declara el extra `SQLAlchemy[asyncio]`, necesario para que el
  runtime asincrono incluya `greenlet` al reconstruir los contenedores desde cero.

## Verificacion Automatica

Ejecutada desde `frontend/`:

```powershell
npm.cmd test -- --run
npm.cmd run build
npm.cmd run test:e2e
```

Resultados:

- Vitest: 10 ficheros y 16 tests superados.
- Vite/Workbox: build de produccion y service worker generados correctamente.
- Playwright: 2 recorridos completos superados, escritorio y movil.
- Pytest aislado, sin PostgreSQL ni MCP externos: 48 tests superados y 1 omitido.
- Integracion real de tratamientos con PostgreSQL: 1 test superado.
- Docker Compose: PostgreSQL, backend y frontend en estado `healthy`; scheduler,
  MCP y Adminer en ejecucion.

La prueba visual se realizo con Playwright porque el navegador integrado de Codex
no pudo iniciar su proceso Node en esta sesion. Se revisaron las capturas de Hoy y
Calendario en escritorio y movil; el recorrido comprueba tambien desbordamiento
horizontal, solapamiento con la navegacion inferior, rutas y errores de consola.

## Revision Manual

1. Arrancar la aplicacion integrada con Docker.
2. Iniciar sesion y navegar por Hoy, Medicamentos, Recetas, Tratamientos,
   Calendario, Proximas tomas, Asistente y Preferencias.
3. Crear o editar un tratamiento y alternar los tres tipos de frecuencia.
4. Buscar una coincidencia CIMA desde el formulario y confirmar que completa el
   nombre, numero de registro y documentos disponibles.
5. Abrir Recetas, comprobar entrada manual y, con un archivo de prueba sin datos
   reales, la revision OCR antes de crear un tratamiento.
6. Marcar u omitir una dosis y confirmar la actualizacion de Hoy, Calendario y
   Proximas tomas sin recargar.
7. Cerrar sesion sin conexion y comprobar que se vuelve a Login sin mostrar datos
   de la cuenta anterior.

## Limites Pendientes

- No se modifica el diseño visual en este checkpoint.
- La cola offline, concurrencia entre pestanas y resolucion de conflictos siguen
  reservadas al checkpoint 5.
- La validacion visual completa en los anchos acordados pertenece al checkpoint 4.
- Los riesgos backend, OCR, CIMA, push y asistente conservan sus checkpoints
  posteriores.
