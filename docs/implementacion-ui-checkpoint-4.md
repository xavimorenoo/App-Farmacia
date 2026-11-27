# Checkpoint 4 - Diseno Implementado

Fecha: 2026-10-10.

Estado: implementacion verificada y aprobada manualmente el 2026-10-10.
El usuario autoriza cerrar y commitear el checkpoint 4. Antes del checkpoint 5
se incorpora un checkpoint 4.5 para reunir tratamientos y escaneo en la navegacion movil.

Rama: `refactor/clean-architecture-production-readiness`.
Base: `dde0416`, checkpoint 3. Este informe forma parte del commit del checkpoint 4;
no se ha solicitado push en este cierre.

## Abrir La App Real

La version actualizada esta en [App Medica local](http://localhost:8080/hoy),
servida por el contenedor frontend. Ya se ha reconstruido solo ese servicio.
El backend, PostgreSQL, MCP y scheduler no se han reiniciado ni modificado.
No hacen falta migraciones ni variables de entorno nuevas para este checkpoint.

Para reconstruir de nuevo desde la raiz del proyecto:

```powershell
docker compose --env-file .env up -d --build --no-deps frontend
docker compose ps
```

Si tienes la PWA o una pestana antigua abierta, pulsa **Actualizar ahora** cuando
aparezca el aviso de nueva version y recarga. Sincroniza antes las acciones offline
pendientes. No borres IndexedDB ni el almacenamiento del sitio para probar el
diseno. La maqueta HTML sigue siendo solo una referencia, no la app real.

## Hallazgos Y Correcciones

1. Nuevo tratamiento manual se quedaba en blanco porque el hidratador recibia
   `null`. Se reprodujo con tests de modelo y componente antes de corregirlo.
2. Al aumentar de tres a cuatro tomas se repetia `22:00`; el backend rechazaba
   correctamente la pauta. El E2E lo detecto y dos tests unitarios reprodujeron
   las colisiones al ampliar horas y al pasar por medianoche. Ahora se conserva
   cada hora existente y solo el nuevo campo recibe una hora libre editable.
   No se deduplican ni modifican silenciosamente horas introducidas por el usuario.
3. La prueba de contraste detecto 4,45:1 para enlaces turquesa sobre el fondo gris.
   El token paso de `#087f8c` a `#087c89`, manteniendo el aspecto de la maqueta y
   superando 4,5:1 en ese fondo. No se afirma certificacion WCAG completa.
4. El contexto de build Docker incluia informes Playwright; una escritura
   concurrente hizo fallar el build. `frontend/.dockerignore` ahora excluye
   `test-results` y `playwright-report`, tambien por minimizacion de datos.
5. Se corrigio durante la verificacion la conversion de ISO a `Date` necesaria
   para mostrar el dia de la proxima toma. Los tests de Hoy cubren su renderizado
   y que omitir una toma muestre la siguiente sin recargar.

La app sigue registrando solo la pauta introducida o confirmada por el usuario.
Seleccionar un medicamento CIMA no rellena ni cambia dosis, frecuencia o duracion.

## Cambios Y Arquitectura

- Tokens compartidos de color, tipografia, espaciado, bordes y estados; CSS global
  organizado por superficies, sin una biblioteca nueva ni dependencias nuevas.
- Cabecera compacta y ocho destinos en escritorio amplio. A 1280/1024 px los
  destinos secundarios se agrupan en Mas. En movil hay cinco accesos inferiores
  iguales, con espacio para safe-area y contenido al final de pagina.
- Hoy conserva la proxima toma, agenda, tratamientos activos y acciones rapidas.
  Dos columnas en PC, una en movil, sin paneles decorativos anidados.
- Formularios de tratamiento por Medicamento, Pauta y Recordatorios. Cada modo
  muestra sus campos pertinentes, las horas se editan individualmente y los
  botones de guardar se bloquean durante la mutacion.
- Recetas conserva camara, archivo y entrada manual. La revision editable y
  confirmacion siguen siendo necesarias antes de crear un tratamiento.
- Medicamentos conserva buscador, filtros, detalle, presentaciones y documentos
  oficiales. No se ocultan nombres largos con puntos suspensivos.
- Calendario y proximas tomas usan icono y texto para cada estado, ademas del color.
- Asistente conserva SSE, fuentes y consulta de solo lectura. Se simplifica su
  presentacion, sin cambiar Ollama, MCP ni sus limites de seguridad.
- Preferencias organiza cuenta, avisos, conexion/instalacion, privacidad y
  recuperacion; las opciones tecnicas de notificacion estan en un disclosure.
- Login, registro y recuperacion mantienen sus contratos y validaciones.
- `ActionMenu` es un disclosure compartido: foco inicial, Escape, cierre externo
  y retorno al disparador tras ejecutar una accion. No simula un menu ARIA cuyo
  comportamiento de flechas no se haya implementado.
- Se conserva React Router, TanStack Query, query keys por usuario, hooks de
  mutacion y almacenamiento existentes. `DoseStatus` unifica solo presentacion.

## Archivos Afectados

| Area | Archivos |
| --- | --- |
| Sistema visual | `frontend/src/shared/ui/tokens.css`, `frontend/src/app/styles.css` |
| UI comun | `shared/ui/ActionMenu.jsx`, `ActionMenu.test.jsx`, `SafetyBanner.jsx` |
| Shell y paginas | `app/layout/AppShell.jsx`, `app/pages/MorePage.jsx` |
| Hoy y dosis | `features/today/pages/TodayPage.jsx`, `features/doses/components/DoseStatus.jsx`, `DoseCard.jsx`, `DailyDoseCalendar.jsx`, `features/calendar/pages/CalendarPage.jsx`, `features/doses/pages/UpcomingPage.jsx` |
| Tratamientos | `features/treatments/components/TreatmentForm.jsx`, `TreatmentScheduleFields.jsx`, `TreatmentList.jsx`, `CimaMedicineConfirmation.jsx`, `pages/TreatmentsPage.jsx`, `model/treatmentForm.js` y sus tests |
| Medicamentos | `features/medicines/pages/MedicinesPage.jsx`, `components/SearchBar.jsx`, `MedicineCard.jsx`, `MedicineDetail.jsx` |
| Recetas | `features/prescriptions/pages/PrescriptionsPage.jsx`, `components/PrescriptionOcrPanel.jsx`, `PrescriptionCamera.jsx`, `PrescriptionReview.jsx` |
| Asistente | `features/assistant/pages/AssistantPage.jsx` |
| Preferencias | `features/settings/pages/SettingsPage.jsx`, `features/notifications/components/NotificationPreferences.jsx`, `features/privacy/components/PrivacySettings.jsx` |
| Acceso | `features/auth/components/AccessPanel.jsx`, `AuthFormFields.jsx`, `RecoveryFlow.jsx` |
| Pruebas/build | `frontend/e2e/core-flow.spec.js`, `frontend/.dockerignore` |
| Documentacion | `README.md`, `docs/roadmap.md`, propuesta, este informe, scripts y evidencia visual en `docs/assets/checkpoint-4/` |

Las rutas abreviadas de la tabla estan bajo `frontend/src/`. Backend, esquema SQL,
API, service worker y contratos de persistencia no cambian.

## Pruebas Ejecutadas

| Comprobacion | Resultado |
| --- | --- |
| Vitest | 11 archivos, 24 tests aprobados |
| Build Vite/PWA | Aprobado en local y Docker; service worker generado |
| E2E real | 2 pruebas, escritorio 1440x900 y movil 390x844, contra Docker |
| Matriz visual mockeada | 27 pantallas/estados en 7 anchos: 189 combinaciones |
| Geometria | Sin overflow horizontal, acciones visibles menores de 44x44, campos de texto menores de 16 px ni acciones finales tapadas |
| Runtime visual | Sin errores JavaScript |
| Teclado y navegacion | Skip link, foco principal, Escape del menu y vuelta desde una respuesta del asistente, en PC/movil |
| Contraste de tokens | 10 pares de texto, botones, estados y borde de campo comprobados |
| Texto de referencia | 26 comparaciones del primer viewport, PC/movil, con diferencias explicadas abajo |
| Git | `git diff --check` sin errores; backend sin cambios |

El E2E utiliza cuentas `visual-...@example.com` y datos sinteticos en la base local:
registro, codigos de recuperacion, receta manual confirmada, prefill, tratamiento
manual con cuatro horas, calendario, rutas, navegacion del asistente y recarga de
Hoy offline. No se ha accedido a cuentas ni pautas reales del usuario.

La matriz visual intercepta todas las APIs y simula camara/OCR/CIMA/chat, sin
escribir en PostgreSQL ni invocar Ollama. Incluye formulario nuevo y edicion,
recuperacion, menu de cuenta, vacios y errores de busqueda. No certifica esos
servicios por usar fixtures. Se usa Playwright con Edge headless; no se han
probado dispositivos fisicos en esta fase.

La fecha `2026-10-03` de las capturas es una fixture estable para comparar con
la maqueta. `auditedAt` identifica la ejecucion real del 2026-10-10.

Se mantiene el aviso de Workbox/Rollup sobre `inlineDynamicImports`; no impide el
build y no se ha modificado la configuracion PWA en este checkpoint.
No existen scripts de lint o typecheck en `package.json`; no se reportan ejecutados.
No se ha repetido la suite backend porque su codigo no cambia.

## Fidelidad A La Maqueta

Se inspeccionaron las capturas nativas de referencia y de implementacion, no
solo la salida de un build. La maqueta navegable aprobada es la referencia;
las imagenes conceptuales generadas no sustituyen esa composicion.

| Punto comparado | Resultado / desviacion deliberada |
| --- | --- |
| Cabecera y navegacion | Identidad, barra blanca, seleccion turquesa y cinco accesos inferiores conservados. NavLink real puede tener unos pixeles distintos de ancho por peso de fuente. |
| Hoy | Mismo ancho 1248 px, columnas 2:1, proxima toma enmarcada y listas abiertas. Se muestra el dia real de la proxima toma, no siempre Hoy. |
| Tipografia y densidad | H1 28 px en PC / 24 px en movil, H2 20 px, campos 16 px, metadatos 14 px. Nombres completos y controles estables. |
| Tratamiento | Formulario centrado de 920 px y mismos tres grupos. La app empieza vacia en creacion manual; no copia el medicamento ni las fechas ficticias de la maqueta. Mantiene ayuda de dosis y botones para quitar horas. |
| Recetas | Orden camara, archivo, manual y revision antes de guardar. Texto detectado, confianza, advertencias y varios medicamentos se conservan; la maqueta simplificaba esos estados. |
| Calendario | Misma estructura de dia/semana y filas abiertas. Se mantienen instrucciones, recordatorio y ano completo para no perder informacion existente. |
| Asistente | Mismos avisos, burbujas, sugerencias y compositor. Una respuesta real o mockeada incluye fuentes cuando existen; no usa texto medico prefabricado. |
| Preferencias | Mismos bloques y controles de aviso alineados en PC. Se conservan rol, compatibilidad Web Push y datos de sincronizacion reales, no valores inventados. |
| Color y estados | Misma paleta con ajuste minimo del turquesa por contraste; estado expresado con texto/icono, sin depender del color. |

El [diff de texto del primer viewport](assets/checkpoint-4/implementation/fidelity-copy-and-contrast.json)
conserva las diferencias: datos vacios frente a ejemplos, avisos de baja confianza,
ayuda de dosis, estado de permiso/suscripcion, detalle oficial mas completo y
orden de opciones nativas de select. No se afirma igualdad pixel a pixel.

Evidencia: [mediciones](assets/checkpoint-4/implementation/measurements.json),
[Hoy PC](assets/checkpoint-4/implementation/hoy-1440-viewport.png),
[Hoy movil](assets/checkpoint-4/implementation/hoy-390-viewport.png),
[formulario movil completo](assets/checkpoint-4/implementation/tratamiento-formulario-390.png),
[final del formulario](assets/checkpoint-4/implementation/tratamiento-formulario-390-bottom.png),
[asistente movil](assets/checkpoint-4/implementation/asistente-390-viewport.png).

## Reproducir Las Pruebas

Desde `frontend/`, con dependencias instaladas y la app Docker disponible:

```powershell
npm.cmd test -- --run
npm.cmd run build
npm.cmd run test:e2e
```

Desde la raiz, con Edge instalado:

```powershell
$env:AUDIT_OUTPUT_DIR='docs/assets/checkpoint-4/implementation'
$env:AUDIT_STRICT='1'
node docs/auditoria-visual-checkpoint-4.mjs
node docs/verificar-fidelidad-checkpoint-4.mjs
```

El E2E real crea datos de prueba en la base local. La auditoria visual no.
No ejecutar el comando sin `AUDIT_OUTPUT_DIR` sobre la evidencia original si
se desea conservar la comparacion previa.

## Revision Manual Solicitada

Usa una cuenta de prueba y textos sinteticos; no alteres una pauta real para probar.

1. Abre `http://localhost:8080/hoy`, inicia sesion y revisa cabecera, aviso medico,
   agenda y accesos. Comprueba que cada destino muestra solo su apartado.
2. En Tratamientos, abre Nuevo tratamiento. Debe verse el formulario, sin blanco.
   Alterna los tres modos y aumenta de tres a cuatro tomas. Edita sus horas;
   las existentes deben conservarse y no debe repetirse la nueva.
3. Busca una coincidencia CIMA en el formulario. Confirma identidad/registro y
   documentos disponibles; tu dosis y pauta no deben cambiar automaticamente.
4. En Recetas, prueba entrada manual y, con un archivo de prueba, foto/PDF.
   Revisa los cinco campos y confirma antes de crear tratamiento con esos datos.
5. En Calendario, cambia de dia y marca una dosis de prueba tomada/omitida/pendiente.
   Vuelve a Hoy y Proximas tomas: deben reflejar el cambio sin recargar.
6. En Asistente, revisa textos, fuentes y compositor. Cambia a Hoy desde la
   navegacion sin recargar. Su modelo local debe estar disponible para una consulta
   real; los tests visuales no demuestran la disponibilidad de Ollama.
7. En Preferencias, revisa cuenta, permisos, opciones avanzadas, privacidad y
   recuperacion. No solicites un borrado ni regeneres codigos de tu cuenta real
   solo para validar la apariencia.
8. En DevTools revisa 1440, 1280, 1024, 768, 430, 390 y 360 px. En movil usa Mas
   y desplaza al final del formulario/chat: ninguna accion debe quedar tapada.
   Usa Tab/Escape y zoom 200%. El telefono real requiere el HTTPS privado ya
   configurado; este checkpoint no cambia Tailscale ni expone puertos a la red.

## Riesgos Y Limites

- Revision manual aprobada. El checkpoint 5 no comienza: primero se realizara el 4.5.
- No se certifica WCAG AA; faltan lector de pantalla, zoom manual, teclado virtual,
  iOS/Android fisicos y validacion de permisos/camara en esos dispositivos.
- Se conservan los dialogos nativos de omision/eliminacion y los limites anteriores
  de PWA, push, privacidad, DST y evidencia del asistente. No se ocultan ni se
  consideran resueltos por un rediseño. Siguen en sus checkpoints correspondientes.
- El E2E no evalua OCR real, CIMA real, calidad de Ollama ni envio Web Push.
- No hay claves nuevas, migraciones, autenticacion nueva ni cambios de pauta
  decididos por la app. No se ha empezado la auditoria PWA del checkpoint 5.
