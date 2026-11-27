# Checkpoint 4.5 - Tratamientos En Movil

Fecha: 2026-10-10.
Rama: `refactor/clean-architecture-production-readiness`.
Base: `a821e86`, cierre aprobado del checkpoint 4.

Estado: implementado, verificado y aprobado manualmente el 2026-10-10.
El usuario autoriza cerrar y commitear este checkpoint y comenzar el 5.
Este documento forma parte del commit del 4.5; no se ha solicitado push.

## Decision De Navegacion

En movil se mantienen cinco accesos: Hoy, Medicamentos, Tratamiento, Calendario
y Mas. Tratamiento sustituye a Escanear y abre la lista de tratamientos.
El nombre singular mantiene la etiqueta compacta; la pagina sigue llamandose
Tratamientos.

Desde esa pagina hay dos acciones:

- **Nuevo tratamiento**: abre directamente el formulario manual, sin pasar por OCR.
- **Escanear receta**: abre Recetas, con camara, foto/PDF y el flujo de revision existente.

Los tratamientos existentes permanecen debajo de esas acciones, con edicion y
gestion de estados. No se mezclan todos los formularios en una pantalla ni se
anade un sexto boton a la barra inferior.

Durante el escaneo, Tratamiento sigue activo en la navegacion movil, tanto
visualmente como con `aria-current="page"`. Mas no se activa simultaneamente.
Se elimina el enlace duplicado a Tratamientos desde Mas; conserva Proximas tomas,
Asistente y Preferencias.

En escritorio se conservan los accesos superiores separados a Recetas y
Tratamientos. La lista tambien incorpora los accesos de alta manual y escaneo.

## Recorridos

| Ruta | Vista |
| --- | --- |
| `/tratamientos` | Lista, nuevo tratamiento y escaneo |
| `/tratamientos?nuevo=1` | Formulario manual vacio |
| `/tratamientos?editar=<id>` | Edicion del tratamiento existente |
| `/recetas` | Entrada de receta y revision previa |

Recetas incorpora **Volver a tratamientos** y **Nuevo tratamiento manual**.
Este ultimo abre el formulario de tratamiento directamente. El boton existente
**Introducir manualmente**, dentro de Anadir receta, sigue siendo la transcripcion
de una receta con revision previa; no se cambia su contrato.

Tras confirmar una receta, **Crear tratamiento con medicamento 1** conserva la
precarga existente: nombre, dosis e instrucciones revisadas. Se completa la pauta
estructurada antes de guardar; no se crean recordatorios por el mero escaneo.

La apertura del formulario se deriva de la navegacion, no de un `useState` que
solo se inicializaba al montar la pagina. Funcionan atras/adelante, cancelar,
volver a la lista desde la barra inferior y abrir el alta desde otra pagina.

La edicion lleva solo el identificador en la URL y lee los datos desde la query
autenticada existente. No se anaden campos medicos al historial del navegador.
Una recarga mantiene la edicion; un ID no disponible muestra un error y un enlace
de vuelta, nunca un formulario vacio para crear accidentalmente otro tratamiento.

Al navegar tambien se restablecen desplazamiento y foco del contenido, aunque
solo cambie la query de la misma pagina. La barra inferior reserva anchuras minimas
para sus etiquetas y mantiene letra fija de 12 px y areas tactiles de al menos
44 px, incluidas pantallas de 320 px.

## Archivos

- `frontend/src/app/layout/AppShell.jsx`: acceso movil, estado activo y foco.
- `frontend/src/app/pages/MorePage.jsx`: eliminar el acceso duplicado.
- `frontend/src/app/styles.css`: acciones responsive y espacio para etiquetas.
- `frontend/src/features/treatments/pages/TreatmentsPage.jsx`: lista, accesos y editor por navegacion.
- `frontend/src/features/prescriptions/pages/PrescriptionsPage.jsx`: retorno y alta manual directa.
- `frontend/src/app/App.test.jsx`: navegacion, historial, edicion y ID no disponible.
- `frontend/e2e/core-flow.spec.js`: recorridos reales y ajuste de textos a sus areas tactiles.
- README, roadmap y este informe: cierre del 4 y revision del 4.5.

No hay cambios en backend, API, PostgreSQL, generacion de dosis, OCR, CIMA,
Ollama, MCP, autenticacion ni logica del service worker. No hay migraciones,
dependencias ni variables de entorno nuevas.

## Verificacion

Se utiliza Playwright con Edge instalado: Browser plugin not available.
URL de pruebas: `http://127.0.0.1:8080`.

| Comprobacion | Resultado |
| --- | --- |
| Vitest | 11 archivos, 29 tests aprobados |
| Build local y Docker frontend | Correctos |
| E2E | 2 recorridos aprobados: 1440x900 y 390x844 |
| Etiquetas y areas tactiles de navegacion | Dentro de sus botones a 320, 360 y 390 px |
| Matriz visual | 9 estados x 7 anchos: 63 comprobaciones |
| Anchos de la matriz | 1440, 1280, 1024, 768, 430, 390 y 360 px |
| Desbordamientos, controles inferiores a 44 px, campos inferiores a 16 px | Ninguno detectado |
| Controles tapados por navegacion inferior | Ninguno detectado |
| Teclado | Skip link, foco del contenido, Escape y regreso Asistente -> Hoy correctos |
| Consola y runtime | Sin errores relevantes en el E2E; sin errores de pagina en la matriz |
| `git diff --check` | Correcto |

El E2E registra cuentas y tratamientos sinteticos en la base local de desarrollo.
Comprueba tratamiento manual, receta transcrita/revisada, precarga, recarga del
alta y de la edicion, calendario, navegacion y shell offline. No modifica cuentas
personales existentes ni prueba OCR real, calidad de Ollama o envios Web Push.
La matriz visual simula las API y no accede a datos personales.

Comandos desde `frontend/`:

```powershell
npm.cmd test -- --run
npm.cmd run build
npm.cmd run test:e2e
```

Para repetir la matriz desde la raiz sin sobrescribir evidencias del checkpoint 4:

```powershell
$env:AUDIT_OUTPUT_DIR = Join-Path $env:TEMP 'app-medica-checkpoint-4.5'
$env:AUDIT_STRICT = '1'
node docs/auditoria-visual-checkpoint-4.mjs tratamientos,tratamientos-vacio,tratamiento-formulario,tratamiento-tomas-dia,tratamiento-edicion,recetas,recetas-manual,recetas-ocr,mas
```

Las capturas y mediciones nuevas son temporales, fuera del repositorio. Se reutiliza
el runner del 4; su campo historico `sourceCommit` no identifica esta implementacion.
La base del 4.5 es `a821e86` con los cambios descritos aqui.
Se conserva el aviso previo de Workbox/Vite sobre `inlineDynamicImports` obsoleto;
el build termina correctamente y no se cambia tooling en este checkpoint.

## Revision Manual

La app real ya esta actualizada en [Tratamientos](http://localhost:8080/tratamientos).
Solo se ha reconstruido el frontend. No reinicies ni borres la base de datos.

1. En movil o DevTools a 390 px, pulsa Tratamiento en la barra inferior.
2. Comprueba la lista y los botones Nuevo tratamiento / Escanear receta.
3. Abre Nuevo tratamiento: debe mostrar el formulario vacio, sin ejecutar OCR.
   Cancela y vuelve a la lista. Prueba tambien atras/adelante del navegador.
4. Abre Escanear receta: debe mantener Tratamiento activo, permitir foto/PDF/camara
   y ofrecer Volver a tratamientos y Nuevo tratamiento manual.
5. Con datos ficticios, revisa y confirma una receta. Crea el tratamiento desde
   el medicamento revisado y comprueba la precarga antes de guardar.
6. Edita un tratamiento de prueba, recarga su URL y vuelve a la lista desde la
   barra inferior. El siguiente alta manual no debe conservar sus valores.
7. Revisa a 320/360 px y desplaza hasta el final de los formularios. En escritorio,
   confirma que Recetas y Tratamientos siguen siendo paginas separadas.

Si ves la version anterior de la PWA, sincroniza antes cualquier accion offline,
usa **Actualizar ahora** cuando aparezca y recarga. No borres IndexedDB ni el
almacenamiento del sitio para revisar este cambio.

La validacion manual ha sido aprobada. Siguen pendientes pruebas en iOS/Android
fisicos con teclado virtual; se revisaran los aspectos PWA en el checkpoint 5.
