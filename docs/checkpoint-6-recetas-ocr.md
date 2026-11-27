# Checkpoint 6 - Recetas Y OCR

Fecha de inicio: 2026-10-12. Verificacion final: 2026-10-15.
Rama: `refactor/clean-architecture-production-readiness`.
Base: `0aa03e0`, cierre aprobado del checkpoint 5:
`feat: harden PWA offline synchronization and lifecycle (checkpoint 5)`.

Estado: implementado, verificado y aprobado condicionalmente el 2026-10-15;
incidencia de camara corregida y regresiones verificadas antes del cierre.
La autorizacion permite su commit y empezar exclusivamente el checkpoint 7.

## Hallazgos Reproducidos

Cinco tests se ejecutaron primero sobre la implementacion anterior y fallaron:

1. Dos bloques de medicamentos se mezclaban y solo quedaba el ultimo nombre.
2. Una cabecera de paciente podia convertirse en medicamento o instrucciones.
3. La concentracion del nombre (`500 mg`) se utilizaba como dosis administrada.
4. Un PDF de cuatro paginas perdia la cuarta sin aviso.
5. La confirmacion aceptaba un medicamento y dosis vacios.

Ademas se revisaron guardado desactualizado al iniciar otra receta, errores de
confirmacion invisibles, camara que resolvia despues de cancelar, texto OCR
innecesario tras confirmar, falta de caducidad y trabajo bloqueante dentro de
una funcion async. La etiqueta Confianza describia cobertura de campos, no
precision de Tesseract.

## Flujo Implementado

```text
camara / foto / PDF / transcripcion manual
    -> procesamiento local (solo archivos)
    -> extraccion determinista por medicamento
    -> borrador editable y campos ausentes visibles
    -> revision explicita de los cinco campos
    -> receta confirmada e inmutable
    -> formulario de tratamiento con precarga revisada
    -> busqueda CIMA y seleccion, o ausencia de vinculo aceptada expresamente
    -> fechas y horas introducidas, y pauta confirmada
    -> tratamiento y dosis mediante el caso de uso existente
```

No se ejecuta Ollama ni se interpretan dosis, fechas o horarios mediante IA.
Ningun upload, OCR o confirmacion de receta crea tratamientos automaticamente.
El formulario procedente de receta empieza con fechas y primera hora vacias,
sin recordatorios activados. La frecuencia y duracion transcritas se conservan
como referencia, pero no se convierten automaticamente en una pauta estructurada.

La entrada manual conserva `source=manual`; archivos/camara conservan `source=ocr`
al crear su tratamiento. Seleccionar CIMA no cambia dosis ni horas. Si no se
encuentra el medicamento o CIMA no responde, puede registrarse la pauta del usuario
sin vinculo oficial solo despues de intentar la busqueda y aceptar esa ausencia.
No se crean registros CIMA ni documentos oficiales ficticios.

## Extraccion Y Revision

- Se mantienen Tesseract `spa` y los patrones existentes; se separan bloques
  etiquetados y nombres con concentracion. Numeracion y acentos combinados se
  normalizan a Unicode NFC, sin eliminar acentos del contenido.
- Cabeceras y etiquetas de concentracion/composicion no rellenan medicamento,
  dosis ni instrucciones. Valores contradictorios de un campo quedan vacios.
- Se conservan solo valores literales detectados. No se corrigen nombres contra
  una lista inventada ni se elige automaticamente una coincidencia CIMA.
- El dato `confidence` mantiene su contrato, pero la UI lo llama **Cobertura de
  campos**. No es una probabilidad de acierto ni una certificacion medica.
- Archivo sin texto, campos faltantes y cobertura baja producen avisos y un
  borrador editable. No se convierte una cabecera de paciente en medicamento.
- Para confirmar hacen falta nombre y dosis no vacios por medicamento, entre
  1 y 20 items, y `review_confirmed: true`. Frecuencia, duracion e instrucciones
  pueden permanecer sin indicar; la casilla obliga a reconocer tambien esos campos.
- Cualquier edicion, alta o retirada de un item revoca la casilla de revision.
  Un error se muestra junto al formulario y no ofrece crear un tratamiento.
- Tras confirmar, los campos quedan bloqueados y se muestran los valores
  aceptados por el servidor. El texto OCR se elimina en PostgreSQL y en el estado
  React. Otra foto o entrada manual descarta la confirmacion anterior de la pantalla.

El reconocimiento de tablas sin etiquetas, abreviaturas ambiguas o manuscritos
no es infalible. Un borrador incompleto debe corregirse desde la receta y nunca
utilizarse como recomendacion de pauta.

## Limites Y Temporales

| Recurso | Politica |
| --- | --- |
| Archivo | Maximo 10 MB; lectura del endpoint limitada a 10 MB + 1 byte |
| Imagen | JPEG, PNG, WEBP, TIFF o BMP; maximo 20 millones de pixeles antes de decodificar |
| Imagen animada/multipagina | Rechazada; usar PDF |
| PDF | Entre 1 y 5 paginas, todas procesadas; mas de 5 se rechaza, nunca se trunca |
| PDF con contrasena o corrupto | Error controlado, sin borrador parcial |
| Raster PDF | Maximo 8 millones de pixeles por pagina |
| Preprocesado | EXIF, giro manual 0/90/180/270, lado maximo 2500, gris/contraste/limpieza |
| OCR simultaneo | 2 trabajos por proceso; exceso devuelve `429` y `Retry-After: 5` |
| Tesseract | Maximo 15 segundos por pagina, limitado por el presupuesto restante |
| Presupuesto de documento | 60 segundos comprobados entre etapas; no interrumpe arbitrariamente Pillow/OpenCV |
| Texto OCR | Maximo 100.000 caracteres |

El giro manual se aplica a todas las paginas/fotogramas del archivo, despues de
respetar EXIF. PDF tambien respeta su metadata de rotacion. La app no adivina
orientacion con otro modelo. HEIC no esta soportado; convierte a JPEG/PNG.

En este checkpoint, Pillow, OpenCV, PyMuPDF y Tesseract se ejecutaban en un
threadpool. Imagenes, documento PDF y UploadFile se cierran en todos los caminos.
Pytesseract usa temporales que su wrapper elimina al terminar; no hay carpeta
de recetas originales ni se guardan archivos en PostgreSQL. Un timeout o error
no devuelve una receta procesada parcialmente.

Cerrar la pagina aborta la peticion del navegador y evita actualizaciones tardias
de React. Un procesamiento ya iniciado puede terminar en el servidor, pero solo
produce un borrador caducable, nunca un tratamiento. No se promete un hard timeout
para codigo nativo ni aislamiento frente a archivos hostiles; el checkpoint 13
debe revisar limites del transporte antes del parser multipart y aislamiento.

## Persistencia, Caducidad Y Concurrencia

**Cambio de politica: los borradores sin confirmar caducan a las 24 horas.**
La API rechaza su confirmacion una vez caducados. El backend elimina borradores
caducados al arrancar y cada 15 minutos mientras permanece encendido, ademas de
limpieza por propietario en operaciones de receta. Si estaba apagado o falla la
base, no se garantiza borrado en el segundo exacto; el ciclo reintenta sin
registrar errores SQL, identificadores ni texto medico.

La caducidad NO elimina recetas confirmadas, tratamientos, dosis ni cuentas.
La politica se aplica tambien a borradores antiguos sin confirmar. Su informacion
no confirmada debera volverse a transcribir o procesar desde el original.
Las copias de seguridad y el borrado de cuenta completo quedan para el checkpoint 10.

Una confirmacion identica puede reintentarse tras perder la respuesta. Una
confirmacion distinta sobre el mismo borrador ya confirmado devuelve `409`, sin
sobrescribir el contenido. PostgreSQL bloquea la fila durante esa operacion.
El repositorio in-memory, reservado a tests, aplica el mismo contrato.

`POST /api/treatments` admite el campo de request `prescription_draft_id`. Una
alta con `source=ocr`, o que incluya ese campo, requiere una receta **confirmada
y perteneciente al usuario autenticado**. El campo se excluye al construir
`TreatmentInput`: no se introduce metadata HTTP en el dominio de pautas.
La referencia solo valida la creacion; no se almacena aun una relacion historica
tratamiento-receta en la tabla de tratamientos. Esa trazabilidad persistente es
deuda explicita, no una garantia de esta fase.

La revision `20261012_0004` anade un indice parcial sobre `created_at` para filas
`manual_review_status = 'draft'`. El downgrade retira solo ese indice, no columnas
ni datos. Se ha probado downgrade a `20260916_0003` y upgrade a head. La migracion
inicial que importa modelos vivos sigue siendo deuda del checkpoint 13.

## Arquitectura Y Archivos

- `services/ocr_service.py`: decodificacion, preprocesado y adaptador Tesseract
  existente con limites; coordinacion async y escritura del borrador por repositorio.
- `services/prescription_extractor.py`: extraccion determinista independiente
  de FastAPI, CIMA y Ollama; conserva el DTO existente para no reescribir la vertical.
- `repositories/prescriptions_repository.py`: propietario, reloj inyectable,
  confirmacion estable, limpieza y consulta de confirmacion; adapters actuales.
- `services/prescription_retention.py` y `main.py`: mantenimiento de caducidad
  con inicio/cancelacion en lifespan; no modifica el scheduler de notificaciones.
- `api/recetas.py` / `schemas/receta.py`: upload acotado, errores HTTP y contrato
  de confirmacion. `api/treatments.py` / `schemas/treatment.py`: comprobar referencia.
- `db/models.py` y Alembic `20261012_0004`: indice para la nueva consulta de limpieza.
- `features/prescriptions`: captura, giro, estado de borrador, revision y navegacion.
- `TreatmentForm`, su modelo y `CimaMedicineConfirmation`: precarga sin pauta
  supuesta, revision final, vinculo CIMA y rechazo de respuestas obsoletas.
- Tests de caracterizacion/pipeline/PostgreSQL, componentes y E2E de receta real.
  El test MCP solo excluye el nuevo campo HTTP al adaptar su fixture al dominio.
- README, arquitectura, datos, instalacion, roadmap, persistencia y ADR: politica
  de retencion, contratos, pruebas y limitaciones.

No se reemplazan el OCR, CIMA, la generacion de dosis, autenticacion, Ollama/MCP,
offline ni push. No hay dependencias ni variables de entorno nuevas. El adapter de
recetas sigue compartiendo modulo con SQLAlchemy y DTO Pydantic: no se afirma un
refactor Clean Architecture completo de esa vertical.

## Pruebas

Resultados finales del 2026-10-15:

| Comprobacion | Resultado |
| --- | --- |
| Backend completo en Docker, PostgreSQL y Tesseract espanol reales | 79 tests aprobados |
| Frontend Vitest / Testing Library | 20 archivos, 69 tests aprobados; `--maxWorkers=2` |
| Build Vite y Workbox | Correcto; 40 recursos de precache, 524,40 KiB |
| E2E Edge escritorio 1440x900 y movil emulado 390x844 | 22 aprobados en 2,2 minutos |
| Identidad de pagina, contenido, ausencia de overlay y errores JS | Correctos en los recorridos comprobados |
| Matriz visual del 2026-10-12: cinco estados y siete anchos | 35 casos, sin overflow, controles pequenos ni controles tapados |
| Estado confirmado final del 2026-10-15: 1440, 390 y 360 px | 3 casos adicionales, sin errores JS ni overflow; botones de al menos 44 px |
| `git diff --check` | Correcto |

Se usa Playwright/Edge: Browser plugin not available. La matriz adicional cubre
1440, 1280, 1024, 768, 430, 390 y 360 px. Las tres capturas nuevas comprueban el
estado bloqueado tras confirmar, accion explicita para crear tratamiento y texto
OCR retirado. Se inspeccionaron visualmente las de 1440 y 390 px. El HTML servido
en Docker referencia los mismos archivos JS/CSS que el build final.

Docker Desktop estaba apagado al retomar las pruebas. Tras iniciarlo, una tanda
se interrumpio por reinicio de todos los contenedores. Se repitio completa con
los servicios saludables y los 18 E2E pasaron; no se cambiaron reglas de la app
para ocultar ese fallo del entorno. Permanecen avisos heredados de Starlette/httpx
y de Workbox/Vite (`inlineDynamicImports`), sin fallos de tests ni de compilacion.
No hay scripts de lint o typecheck configurados en `frontend/package.json`.
Al ejecutar Vitest junto al build hubo dos timeouts de carga diferida; la suite
completa repetida sin esa compilacion concurrente y con dos workers aprobo los
69 tests sin cambiar sus aserciones ni ampliar sus timeouts.

Los E2E crean cuentas y datos ficticios mediante API, usan Tesseract y PostgreSQL
reales, y buscan nombres sinteticos en el backend CIMA. La camara usa un canvas
con una receta sintetica: no demuestra una lente fisica ni permisos iOS.
No se usan mocks para el OCR, la confirmacion ni el tratamiento de esos recorridos.
La matriz visual si simula API/camara y solo comprueba layout y controles.

Las pruebas cubren acentos, varios medicamentos, concentracion no confundida con
dosis, campos ambiguos, PDF completo, corrupto/cifrado, limites, imagen vacia,
EXIF/giro manual, timeout, cierre de recursos, capacidad, threadpool, revision
explicita, confirmacion repetida, aislamiento, caducidad, error visible, camara
tardia y ausencia de tratamiento automatico. La suite de PWA del 5 se conserva.
Si el servidor limita las altas ficticias con `429`, los helpers E2E esperan un
minuto y reintentan; no desactivan el limitador de autenticacion.

Desde `frontend`:

```powershell
npm.cmd test -- --run
npm.cmd run build
npm.cmd run test:e2e -- --workers=1
```

Desde la raiz, suite completa con PostgreSQL y Tesseract instalados en Docker:

```powershell
docker compose run --rm --no-deps -e RUN_REAL_OCR=1 -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os,pytest; os.environ['TEST_DATABASE_URL']=os.environ.pop('DATABASE_URL'); os.environ.pop('MCP_INTERNAL_URL', None); raise SystemExit(pytest.main(['-q','--tb=short']))"
```

Los tests PostgreSQL solo insertan/limpian su usuario ficticio, sin usar un reloj
adelantado para purgar otras cuentas. El backend de desarrollo aplica la politica
de caducidad de borradores descrita arriba. Capturas y mediciones visuales locales:
`frontend/test-results` (fuera del repo),
y evidencias E2E ignoradas en `frontend/test-results`. `final-visual.json` registra
los tres casos finales con API simulada, que no escriben en PostgreSQL.
No se guardan originales personales. Los E2E si crean cuentas y pautas ficticias
en la base de desarrollo; no equivalen a una comprobacion con datos clinicos.

## Revision Manual Y Cierre

### Incidencia De Camara Y Aprobacion Condicional

El 2026-10-15 el usuario aporto una captura con el error generico de camara en
`localhost` y autorizo cerrar/commitear el checkpoint 6 y pasar al 7 despues de
resolverlo y verificar regresiones. La captura no contiene el nombre del error
nativo: no demuestra que falte HTTPS ni identifica permisos, ocupacion o driver.

Se reprodujeron cinco regresiones antes del arreglo: cuatro errores de camara
indistinguibles y perdida de un borrador manual al denegar acceso. Se corrigio
con errores locales diferenciados, instrucciones y codigo seguro (sin mensajes
del driver). La revision existente se conserva. Solo se reintenta con video
generico si fallan las restricciones; nunca tras permiso denegado. Los streams
se liberan tambien si falla la previsualizacion.

El E2E adicional usa `getUserMedia` nativo con el dispositivo sintetico de Edge,
sin sustituir la API: verifica contexto seguro local, permisos, politica Docker,
previsualizacion y cierre de tracks. El caso de denegacion se simula para
comprobar que conserva la revision. No se ha activado una camara fisica ni
cambiado ajustes de privacidad del equipo.

Pasos para el PC y explicacion de codigos: [instalacion y pruebas](instalacion-y-pruebas.md#si-no-se-abre-la-camara).
En el cierre del checkpoint 7, el usuario pide retirar los codigos visibles:
se conserva la explicacion diferenciada y se retira el detalle tecnico del aviso.

La app real queda en [Recetas](http://localhost:8080/recetas). Usa datos ficticios:

1. Actualiza la PWA con **Actualizar ahora**. No borres IndexedDB ni volumenes.
   La API ahora exige confirmacion explicita; una version antigua del frontend
   puede recibir `422` al confirmar y debe actualizarse.
2. Sube una foto clara, otra girada y otra poco legible. Si no tiene EXIF, elige
   su giro antes de subirla. Comprueba acentos, texto y campos; los ausentes no
   deben rellenarse como una pauta inventada.
3. Sube un PDF de cuatro paginas con varios medicamentos. Debe mostrar todos
   los bloques. Un PDF de mas de cinco paginas debe pedir que lo dividas, sin
   ocultar paginas; comprueba tambien archivo vacio/corrupto o con contrasena.
4. Abre camara, cancela y cambia de pagina mientras se abre. No debe quedar una
   camara activa. Vuelve, espera la imagen y captura. En movil fisico usa la URL
   privada HTTPS de Tailscale, no HTTP por IP LAN.
5. Introduce manualmente dos medicamentos. Sin nombre/dosis no se confirma.
   Marca la revision, cambia un campo y comprueba que se desmarca. No rellenes
   frecuencia o duracion desconocidas: quedan no indicadas y la pauta requiere
   consulta al profesional antes de registrarla.
6. Confirma, comprueba campos bloqueados y texto OCR retirado, e inicia otra
   receta. No debe seguir disponible la accion del medicamento anterior.
7. Crea un tratamiento desde un item confirmado. Fechas/horas empiezan vacias
   y los recordatorios apagados. Busca CIMA, elige el resultado correcto o acepta
   no vincular si procede. Completa la pauta indicada y marca su confirmacion.
8. Guarda y revisa calendario y Proximas tomas. Antes de ese guardado no debe
   existir ninguna dosis creada solo por OCR.
9. Para pruebas de caducidad o concurrencia usa exclusivamente cuentas ficticias
   y las suites de tests, no cambies fechas ni filas de tu cuenta personal.

Pendientes: Android/iOS fisicos, variedad de recetas reales/manuscritas,
resolucion de QR de receta electronica, trazabilidad historica persistente,
aislamiento fuerte de archivos hostiles, politica de backups y auditoria completa
de CIMA (checkpoint 7). La aprobacion del 2026-10-15 permite iniciar ese checkpoint.

## Git Y Siguiente Paso

El checkpoint 5 quedo cerrado en `0aa03e0` con la aprobacion previa. El usuario
autoriza el commit del 6 tras la correccion de camara y verificacion de regresiones.
Se cierra en la rama de refactor, sin push, y comienza solo el checkpoint 7.
Los permisos/hardware fisicos quedan sujetos a los pasos de comprobacion del PC;
no se afirma que una camara bloqueada por Windows haya quedado desbloqueada.

Referencias tecnicas: el wrapper oficial admite timeout y temporales
([pytesseract](https://github.com/madmaze/pytesseract)); EXIF se aplica con
[Pillow ImageOps](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html).
El trabajo bloqueante se separa de la funcion async de acuerdo con el modelo de
[FastAPI](https://fastapi.tiangolo.com/async/).
