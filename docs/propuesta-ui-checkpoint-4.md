# Checkpoint 4 - Auditoria UI Y Propuesta Visual

Fecha: 2026-10-03.

Estado: MAQUETA E IMPLEMENTACION APROBADAS MANUALMENTE EL 2026-10-10.
Este documento conserva la auditoria previa y la propuesta aprobada.
Ver [implementacion, pruebas y revision manual de la app real](implementacion-ui-checkpoint-4.md).
El usuario autoriza el commit del checkpoint 4 y solicita un checkpoint 4.5 de
navegacion movil antes de iniciar el 5.

Checkpoint 3 cerrado tras aprobacion manual en `dde0416`:
`refactor: organize frontend features and isolate user sessions`.
Rama actual: `refactor/clean-architecture-production-readiness`.

## Revisar La Propuesta

Abre [la maqueta navegable](propuesta-visual-checkpoint-4.html) en el navegador.
Es un HTML local, sin servidor, APIs, credenciales ni persistencia. Los nombres,
fechas y pautas son datos sinteticos, no informacion medica ni recomendaciones.
No sustituye la app de Docker y no requiere reiniciar contenedores.

Incluye Hoy, Medicamentos, Recetas, Tratamientos, formulario de tratamiento,
Calendario, Proximas tomas, Asistente, Preferencias, Mas, login, registro y
recuperacion. Su navegacion por hash solo sirve para revisar la maqueta; la app
seguira usando React Router y sus rutas existentes.

Los [conceptos de escritorio](assets/checkpoint-4/proposal/direction-desktop.png)
y [movil](assets/checkpoint-4/proposal/direction-mobile.png) son referencias de
direccion visual generadas con Image Gen. No son capturas de una implementacion
terminada. La maqueta define con mas precision la distribucion propuesta: las
secciones son listas abiertas, no paneles decorativos dentro de otros paneles.
La aprobacion solicitada es de esa maqueta y de este documento; las imagenes
conceptuales pueden tener diferencias de composicion y texto.

## Alcance Y Evidencia

- Se inspeccionaron las paginas actuales, sus componentes y estilos.
- Se capturaron 27 pantallas/estados con fixtures de navegador en siete anchos:
  1440, 1280, 1024, 768, 430, 390 y 360 px: 189 combinaciones.
- La app se sirvio desde `http://127.0.0.1:8080`, con las APIs interceptadas.
- No se crearon usuarios, enviaron correos, guardaron tratamientos, procesaron
  recetas reales ni invocaron Ollama. La camara fue un MediaStream de prueba.
- De las 189 combinaciones, 175 renderizaron; 14 quedaron en blanco por el mismo
  fallo del formulario manual descrito abajo. Las renderizadas no produjeron
  overflow horizontal en los anchos comprobados.
- Se guardaron capturas de pagina completa a 1440 y 390 px. La propuesta tambien
  tiene capturas del primer viewport a 1440x900 y 390x844.
- La maqueta se reviso en 13 vistas y siete anchos: 91 combinaciones sin overflow,
  errores JavaScript, iconos ausentes ni areas de accion efectivas menores de
  44x44 px. En checkboxes se mide el label completo, no solo el cuadrado.
- Se probaron el cambio de modos de frecuencia y un foco visible por teclado.
  Esto no equivale a una auditoria completa de accesibilidad.

El Browser integrado no arranco por un modulo de su runtime ausente. Se uso
Playwright con Edge headless como alternativa. Estas comprobaciones visuales
mockeadas no demuestran integracion real con PostgreSQL, CIMA, OCR, push o IA.

Mediciones: [app actual](assets/checkpoint-4/current/measurements.json),
[recuperacion y menu](assets/checkpoint-4/current/measurements-extra.json) y
[maqueta](assets/checkpoint-4/proposal/measurements.json).

Las capturas completas pueden dibujar la barra fija movil a la altura del primer
viewport, sobre contenido situado mas abajo. Eso no demuestra por si solo que el
final de la pagina quede tapado: hay que comprobarlo desplazandose hasta el final.
La propuesta reserva espacio inferior y safe-area: al desplazar hasta el final,
la ultima accion queda por encima de la barra en las 91 combinaciones. Tambien
hay capturas `*-390-bottom.png` de formulario, receta, chat y preferencias.
Falta validarlo con contenido real y teclado virtual en la app implementada.

## Hallazgos Priorizados

| Prioridad | Hallazgo | Evidencia / siguiente accion |
| --- | --- | --- |
| P1 | Nuevo tratamiento manual puede dejar la app en blanco | Abrir `/tratamientos?nuevo=1` sin datos precargados. `TreatmentForm.jsx:19` pasa `null` a `hydrateTreatmentForm`; `treatmentForm.js:25` lee `values.specific_times`. El parametro por defecto no protege de `null`. Reproducido en los siete anchos, en dos escenarios por ancho. |
| P2 | Campos y texto secundario demasiado pequenos | Inputs heredan 12,32 px de los labels; metadatos y navegacion movil bajan aproximadamente a 10-12 px. Proponer inputs de 16 px y textos secundarios de 14 px. |
| P2 | Nombres de medicamentos truncados | Hoy, calendario, proximas tomas y coincidencias CIMA usan ellipsis. Permitir varias lineas sin confundir medicamentos con nombres parecidos. |
| P2 | Acciones tactiles inconsistentes | Cuenta 39x40, mostrar contraseña 38x38, limpiar/Hoy 34 px de alto, sugerencias del asistente 36 px; algunos enlaces solo unos 16 px de alto. Unificar area efectiva de 44x44. |
| P2 | Contrastes secundarios insuficientes | `#66778a` sobre `#f5f8fa`: 4,31:1; pendiente `#b96b00` sobre `#fff5df`: 3,75:1. Son textos pequenos, no titulares grandes. |
| P2 | Conectividad presentada como sincronizacion | AppShell muestra "Sincronizado" a partir de `navigator.onLine`. No demuestra que las acciones se hayan sincronizado. Proponer "Con conexion"; la semantica real se auditara en checkpoint 5. |
| P2 | Menu de cuenta poco identificable y gestion de foco incompleta | El trigger se anuncia con iniciales. Añadir nombre accesible, cierre con Escape, cierre al navegar y devolver foco. |
| P3 | Exceso de cajas y jerarquia poco uniforme | Listas dentro de paneles, bloques introductorios repetidos, densidad y anchos variables. Mantener marcos solo en herramientas, detalles, proximas acciones y dialogos. |
| P3 | Preferencias mezcla uso cotidiano con detalles tecnicos | Separar cuenta, recordatorios, dispositivo y privacidad. Ocultar parametros avanzados tras una expansion, manteniendo todas las funciones. |
| P3 | Asistente y formularios largos consumen mucho espacio movil | Reducir introducciones repetidas y mantener campo de escritura/acciones alcanzables; probar con teclado virtual real tras implementar. |

El fallo P1 no esta corregido en esta propuesta: primero se normalizaran valores
iniciales `null` y se añadiran tests de creacion manual sin prefill. Los E2E
anteriores comprobaron el formulario precargado desde una receta, no ese caso
vacio; que los 16 tests actuales pasen no elimina el fallo observado.

## Sistema Visual Propuesto

Se mantiene App Medica, su identidad blanca/teal, el aviso medico, las paginas
separadas, CIMA, OCR y todos los contratos existentes. No se añaden metricas
clinicas, consejos de dosis, autenticacion alternativa ni servicios externos.

### Tokens

| Uso | Valor propuesto |
| --- | --- |
| Lienzo / superficie | `#f5f8fa` / `#ffffff` |
| Texto principal / secundario | `#22313d` / `#526371` |
| Accion / hover / fondo de acento | `#087f8c` / `#066974` / `#eaf6f7` |
| Tomada / fondo | `#16764b` / `#eaf6ed` |
| Pendiente / fondo | `#925600` / `#fff4db` |
| Atrasada / fondo | `#b42332` / `#fff0f1` |
| Omitida / fondo | `#526371` / `#edf1f4` |
| Separador / borde de campo | `#d4dde3` / `#8294a2` |
| Radio | 8 px herramientas/dialogos; 6 px controles; 4 px estados |
| Espaciado | 4, 8, 12, 16, 20, 24, 32, 40 px |
| Tipografia | Familia existente Inter/system-ui; letter-spacing 0 |
| Escala | H1 28 px PC / 24 px movil; H2 20; texto e inputs 16; labels 14; navegacion movil 12 |
| Pesos | 400 lectura/campos; 600 labels/acciones; 700 titulos |
| Contenido | Maximo 1248 px; formulario 920 px; margenes laterales 24 PC / 16 movil |
| Controles | Altura/area de accion minima 44 px; iconos Lucide 20-24 px |
| Foco | Outline visible de 3 px con separacion de 3 px |
| Elevacion | Solo popovers/dialogos; listas y secciones sin sombra |

Contrastes calculados: texto secundario sobre lienzo 5,82:1; blanco sobre teal
4,75:1; tomada 5,07:1; pendiente 5,41:1; atrasada 5,88:1; borde de campo sobre
blanco 3,13:1. Son pares concretos, no una certificacion de toda la interfaz.

WCAG AA exige al menos 4,5:1 para texto normal y 3:1 para texto grande, con sus
excepciones: [W3C - Contrast Minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html).
El minimo AA de objetivos tactiles es 24x24 CSS px con excepciones; aqui se
propone 44x44 por ergonomia movil, no como definicion del umbral AA:
[W3C - Target Size Minimum](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html).

### Componentes Y Estados

- Botones: primario, secundario, accion destructiva e icono con tooltip/nombre
  accesible. Etiqueta estable durante carga; ancho no cambia al aparecer spinner.
- Campos: label persistente, valor legible, ayuda/error asociado, required y
  disabled identificables. Nada se valida solo por color.
- Estados de dosis: palabra e icono ademas del color. Nombre completo y hora
  legible, sin ocultar datos relevantes por ahorrar una linea.
- Listas: divisores y jerarquia tipografica; una tarjeta no envuelve otra tarjeta.
- Dialogos/popovers: Escape, foco inicial y retorno, cierre al cambiar de ruta.
- Carga: placeholder estable; errores con reintentar; vacios con una accion
  relevante. Confirmacion y errores anunciados sin mover el foco arbitrariamente.
- Movimiento: minimo, sin decoracion; respetar `prefers-reduced-motion`.
- Diferenciar informacion oficial CIMA, pauta confirmada, borrador OCR y respuesta
  del asistente. Un dato no disponible nunca se sustituye por uno inventado.

### Navegacion Y Responsive

| Ancho | Composicion propuesta |
| --- | --- |
| 1440 | Cabecera con todas las paginas; Hoy en dos columnas; contenido centrado |
| 1280 / 1024 | Cabecera compacta con Mas para accesos secundarios; sin comprimir labels |
| 768 | Navegacion inferior; Hoy y formularios pasan a una columna |
| 430 / 390 / 360 | Cinco destinos inferiores iguales; lectura vertical; controles >=44; safe-area |

Destinos inferiores: Hoy, Medicamentos, Escanear, Calendario, Mas. Mas agrupa
Tratamientos, Proximas tomas, Asistente y Preferencias. No desaparece ninguna
funcion y Escanear deja de sobresalir como un circulo flotante.

No se escala la letra con el ancho de pantalla. Los textos largos se ajustan
en varias lineas. La version movil no es una miniatura del escritorio.

## Propuesta Por Pagina

| Pagina | Ajuste visual | Comportamiento que se conserva |
| --- | --- | --- |
| Hoy | Proxima toma destacada; agenda abierta; accesos secundarios discretos | Marcar tomada/omitir y actualizar consultas sin recarga |
| Medicamentos | Busqueda compacta; filtros organizados; lista legible y detalle separado | Backend CIMA, datos oficiales, prospecto/ficha cuando existen |
| Recetas | Una eleccion clara de camara/archivo/manual; revision ordenada; texto OCR aparte | Tesseract existente, borrador editable y confirmacion antes de crear tratamiento |
| Tratamientos | Lista amplia; editar visible; cambios de estado en menu secundario | Crear, editar, pausar, completar, cancelar y eliminar segun estado |
| Formulario | Tres grupos: Medicamento, Pauta, Recordatorios; solo campos del modo elegido | Horas concretas, veces/dia e intervalo; CIMA vincula registro, no cambia pauta |
| Calendario | Selector semanal compacto y agenda con nombres completos | Fecha, estados y acciones existentes; no se cambia generacion de dosis |
| Proximas tomas | Lista ordenada, fecha/hora y recordatorio reconocibles | Pendientes segun la pauta confirmada y acciones compartidas |
| Asistente | Lectura mas amplia, fuentes visibles y compositor alcanzable | SSE, MCP/Ollama y solo lectura; sin nueva logica de respuestas |
| Preferencias | Cuenta, recordatorios, dispositivo, privacidad y recuperacion | Permisos explicitos, ajustes, instalacion y funciones existentes |
| Login/registro/recuperacion | Campos grandes y errores legibles; enlaces con area tactil | Correo, nombre visible, contraseña, codigo por correo y codigos de emergencia |

En el formulario, `nregistro` sigue siendo solo lectura al confirmar CIMA. Las
fechas, dosis e instrucciones se conservan hasta que el usuario las cambie.
La maqueta no descarga documentos ni completa informacion clinica.

## Capturas Comparables

PC significa 1440 px; movil, 390 px. Las imagenes se pueden abrir individualmente.

| Vista | Actual PC / movil | Propuesta PC / movil |
| --- | --- | --- |
| Hoy | [PC](assets/checkpoint-4/current/hoy-1440.png) / [movil](assets/checkpoint-4/current/hoy-390.png) | [PC](assets/checkpoint-4/proposal/hoy-1440-viewport.png) / [movil](assets/checkpoint-4/proposal/hoy-390-viewport.png) |
| Medicamentos y detalle | [PC](assets/checkpoint-4/current/medicamentos-detalle-1440.png) / [movil](assets/checkpoint-4/current/medicamentos-detalle-390.png) | [PC](assets/checkpoint-4/proposal/medicamentos-1440.png) / [movil](assets/checkpoint-4/proposal/medicamentos-390.png) |
| Revision receta | [PC](assets/checkpoint-4/current/recetas-ocr-1440.png) / [movil](assets/checkpoint-4/current/recetas-ocr-390.png) | [PC](assets/checkpoint-4/proposal/recetas-1440.png) / [movil](assets/checkpoint-4/proposal/recetas-390.png) |
| Tratamientos | [PC](assets/checkpoint-4/current/tratamientos-1440.png) / [movil](assets/checkpoint-4/current/tratamientos-390.png) | [PC](assets/checkpoint-4/proposal/tratamientos-1440.png) / [movil](assets/checkpoint-4/proposal/tratamientos-390.png) |
| Formulario | [edicion PC](assets/checkpoint-4/current/tratamiento-edicion-1440.png) / [edicion movil](assets/checkpoint-4/current/tratamiento-edicion-390.png) | [PC](assets/checkpoint-4/proposal/tratamiento-1440.png) / [movil](assets/checkpoint-4/proposal/tratamiento-390.png) |
| Calendario | [PC](assets/checkpoint-4/current/calendario-1440.png) / [movil](assets/checkpoint-4/current/calendario-390.png) | [PC](assets/checkpoint-4/proposal/calendario-1440.png) / [movil](assets/checkpoint-4/proposal/calendario-390-viewport.png) |
| Proximas tomas | [PC](assets/checkpoint-4/current/proximas-tomas-1440.png) / [movil](assets/checkpoint-4/current/proximas-tomas-390.png) | [PC](assets/checkpoint-4/proposal/proximas-tomas-1440.png) / [movil](assets/checkpoint-4/proposal/proximas-tomas-390.png) |
| Asistente | [PC](assets/checkpoint-4/current/asistente-1440.png) / [movil](assets/checkpoint-4/current/asistente-390.png) | [PC](assets/checkpoint-4/proposal/asistente-1440.png) / [movil](assets/checkpoint-4/proposal/asistente-390-viewport.png) |
| Preferencias | [PC](assets/checkpoint-4/current/preferencias-1440.png) / [movil](assets/checkpoint-4/current/preferencias-390.png) | [PC](assets/checkpoint-4/proposal/preferencias-1440.png) / [movil](assets/checkpoint-4/proposal/preferencias-390.png) |
| Registro | [PC](assets/checkpoint-4/current/registro-1440.png) / [movil](assets/checkpoint-4/current/registro-390.png) | [PC](assets/checkpoint-4/proposal/registro-1440.png) / [movil](assets/checkpoint-4/proposal/registro-390.png) |

Tambien se conservaron login, recuperacion por correo/emergencia, menu de cuenta,
camara simulada, receta manual, respuesta del asistente y vacios/errores.
El nuevo formulario manual fallido tiene su [captura en blanco](assets/checkpoint-4/current/tratamiento-formulario-390.png).

Se compararon identidad/cabecera, escala de texto, jerarquia de la proxima toma,
contenedores, estados, grupos del formulario y navegacion movil. En esta auditoria
previa no se afirmaba fidelidad de una implementacion; la comparacion con la app
implementada se documenta en el informe enlazado arriba.

## Pruebas Y Reproduccion

Frontend existente, sin cambiar su codigo en esta fase:

```powershell
cd frontend
npm.cmd test -- --run
npm.cmd run build
```

Resultado: 10 archivos de tests, 16 tests aprobados; build Vite/PWA aprobado.
Workbox genero 42 entradas de precache. Se mantiene un aviso existente de Rollup
sobre `inlineDynamicImports`. En el sandbox, Vitest/Workbox necesitaron acceso
a temporales de Windows; las ejecuciones con ese acceso terminaron correctamente.

Desde la raiz del repo, con dependencias frontend instaladas y Edge disponible:

```powershell
node docs/generar-iconos-checkpoint-4.mjs
node docs/verificar-propuesta-checkpoint-4.mjs
node docs/auditoria-visual-checkpoint-4.mjs
```

El ultimo comando requiere la app en `http://127.0.0.1:8080`. Intercepta `/api/**`
y usa fixtures. Para reproducir los estados adicionales por separado:

```powershell
node docs/auditoria-visual-checkpoint-4.mjs recuperar-codigo,recuperar-emergencia,cuenta-menu
```

La auditoria guarda los fallos observados, no certifica integraciones por usar
mocks. La verificacion de la maqueta mide geometria, iconos y errores runtime;
no representa una bateria E2E funcional de la app.

## Validacion Manual De La Propuesta

1. Abrir el HTML local y recorrer todas las paginas desde la cabecera.
2. En Tratamientos, entrar en Nuevo tratamiento y alternar los tres modos de pauta.
3. En Recetas, elegir entrada manual y revisar los cinco campos. Confirmar en la
   maqueta muestra el acceso a crear tratamiento, sin guardar ni enviar datos.
4. Revisar nombres completos, estados y acciones del calendario y proximas tomas.
5. Abrir Asistente, probar una sugerencia y comprobar el espacio para escribir.
6. Revisar Preferencias, login, registro y recuperacion. Los codigos reales y el
   restablecimiento completo se conservaran en la futura implementacion.
7. Con DevTools, comprobar 1440, 1280, 1024, 768, 430, 390 y 360 px. Usar Mas
   cuando la cabecera se compacte y en movil. Desplazarse al final de los formularios.
8. Usar Tab y comparar las capturas enlazadas. Indicar cambios de distribucion,
   densidad, color o navegacion antes de autorizar la implementacion.

## Implementacion Tras Aprobacion

La maqueta fue aprobada el 2026-10-10. El siguiente plan se ha aplicado en la app;
sus resultados y limitaciones se registran en el informe de implementacion.

1. Corregir el `null` del formulario con test unitario y de componente; cubrir
   nuevo manual, prefill OCR y edicion. No cambiar pautas ni contratos.
2. Extraer tokens y componentes compartidos pragmaticos aprovechando
   `app/features/shared`; no introducir una nueva biblioteca ni rehacer features.
3. Aplicar shell, navegacion y Hoy; despues listas, formularios, recetas,
   calendario, asistente, preferencias y autenticacion de forma incremental.
4. Conservar hooks, API, query keys por usuario, mutaciones y cache existentes.
5. Añadir estados de carga/error/vacio, semantica, foco, tooltips y reduced motion.
6. Ejecutar tests, build, E2E y matriz responsive; comprobar nombres largos,
   teclado, zoom, acciones al final de pagina y regresiones en los flujos existentes.
7. Entregar informe de implementacion y esperar aprobacion para hacer commit.
   No avanzar al checkpoint 5 durante la revision de este diseño.

## Limites Pendientes

- La auditoria y la maqueta no modificaron la app. La implementacion posterior
  modifica UI y corrige dos bugs demostrados del formulario, sin cambiar backend,
  PostgreSQL, endpoints, OCR, CIMA, Ollama, MCP ni service worker.
- Aun no se ha probado en un iPhone/Android fisico, con teclado virtual o lector
  de pantalla. No se afirma cumplimiento WCAG AA certificado.
- Camara, OCR, CIMA, chat y acciones se simularon para inspeccion visual, no para
  demostrar resultados medicos o funcionales reales.
- La maqueta no demuestra instalacion PWA, offline, push, sincronizacion o borrado.
  Esas revisiones siguen en sus checkpoints correspondientes.
- El diseño y la app real han sido aprobados; este documento forma parte del
  cierre del checkpoint 4. No se ha solicitado push.
- El siguiente paso autorizado es el checkpoint 4.5, no el 5.
