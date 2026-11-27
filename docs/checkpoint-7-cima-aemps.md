# Checkpoint 7 - CIMA/AEMPS

Fecha: 2026-10-15. Rama: `refactor/clean-architecture-production-readiness`.
Base: `9f2ee54`, cierre autorizado del checkpoint 6 con camara corregida.
Estado: implementado, verificado y aprobado por el usuario el 2026-10-15.
Se retiran los codigos tecnicos del aviso de camara antes de su commit autorizado.
La aprobacion permite cerrar el 7 y empezar exclusivamente el checkpoint 8.

## Hallazgos Y Cambios

- La busqueda anterior solo leia una pagina y filtraba laboratorio localmente.
  Ahora envia `laboratorio` a CIMA y recorre sus paginas, validando metadatos y
  registros repetidos. Devuelve todos los resultados de la consulta o un error,
  nunca una lista parcial presentada como completa.
- El limite de 1000 resultados pide concretar la consulta mediante `422`. Una
  busqueda paginada cuyo total cambia o tiene una pagina vacia inesperada falla
  de forma controlada; no mezcla resultados incompatibles.
- Un JSON inesperado ya no se convierte en cero resultados. Detalle invalido o
  de otro registro falla; solo `404` o un objeto vacio de detalle indican ausencia.
- El estado oficial `aut`/`susp`/`rev` se mapea desde fechas numericas documentadas,
  con prioridad revocado/suspendido/autorizado. Un campo ausente no se inventa.
- Solo se publican enlaces HTTPS de `cima.aemps.es`, `aemps.gob.es` o
  `www.aemps.gob.es`, sin credenciales, puertos no estandar ni controles. Se
  resuelven enlaces relativos y se prueban tanto URL PDF como alternativa HTML.
  No se fabrican enlaces documentales si CIMA no los incluye.
- GET transitorio: un solo reintento para errores de red/timeout y HTTP
  429/502/503/504. Pausa de 250 ms, o `Retry-After` numerico de hasta un segundo.
  Si AEMPS pide mas tiempo, no se ignora la espera ni se reintenta inmediatamente:
  se devuelve error controlado. No se reintenta 400/404 ni JSON invalido.
- Consultas de catalogo y descarga documental tienen presupuesto de 30 segundos
  por operacion de red; el timeout configurable positivo y finito se limita a
  30 segundos. Esto no certifica aislamiento o interrupcion de codigo nativo.
- Una seleccion tardia ya no sustituye otro detalle ni lo reabre tras cerrar.
  Limpiar busqueda elimina tambien resultados/detalle. Actualizar resultados o
  detalle solicita informacion nueva al backend de forma explicita.

Los tests nuevos de enlaces, estado, payload y timeout reproducian fallos de la
implementacion previa. La verificacion de paginacion y retry usa transporte HTTP
simulado. Se conserva el contrato `{items: [...]}` y las funciones publicas que
usan la confirmacion CIMA y las herramientas MCP.

## Cache Y Documentos

| Dato | Ubicacion | Caducidad de lectura | Limite |
| --- | --- | --- | --- |
| Busqueda de catalogo | Memoria del proceso | 60 segundos | Cache compartida de 128 entradas |
| Detalle de medicamento | Memoria del proceso | 5 minutos | Misma cache de 128 entradas |
| Texto documental oficial | Memoria y tabla existente `cima_documents` | 24 horas | Memoria: 16 entradas; texto: 2 millones de caracteres/documento |

No se cachean errores ni resultados parciales. Las copias del catalogo no pueden
modificar la entrada compartida. Una URL documental diferente invalida su texto
anterior. Datos caducados o con fecha futura no se sirven como cache valida.
La expiracion es de lectura: no se afirma una purga automatica de filas SQL
documentales. La tabla es de informacion publica, sin recetas ni usuarios.

`actualizar=true` en busqueda/detalle fuerza nueva consulta del catalogo; no
invalida por si solo el texto documental de las herramientas del asistente.
Los enlaces originales se abren directamente en AEMPS y prevalecen para consultar
la version publicada. No se ofrece frescura en tiempo real ni fallback silencioso
a documentos caducados si la descarga falla.

La escritura SQL usa UPSERT sobre `uq_cima_document`, con proteccion frente a una
descarga mas antigua. Dos procesos no chocan al insertar la misma referencia.
Los fallos de cache SQL no descartan una descarga oficial valida; no se registran
excepciones SQL o contenido. La prueba de concurrencia usa una referencia
sintetica `CP7-...` y limpia exclusivamente sus filas.

La descarga conserva validacion de cada redireccion, maximo de 12 MiB y MIME
PDF/HTML permitido. Extraccion en threadpool, cierre del PDF por context manager,
rechazo explicito de PDF protegido, vacio, sin texto o de mas de 80 paginas.
No se trunca el documento para generar un fragmento que parezca completo.
Scripts/estilos/noscript HTML no forman parte del texto extraido.

`retrieved_at` es la hora de consulta; `document_fetched_at` indica cuando se
descargo el texto cacheado, no la fecha de revision oficial. No se crea una fecha
de publicacion que CIMA no haya proporcionado.

La cache es de servidor, de datos publicos y sin identidad de usuario. Todas las
respuestas `/api` siguen con `Cache-Control: no-store`; Workbox/IndexedDB no
incorporan busquedas ni documentos CIMA. Sin claves o variables nuevas.

## Separacion De Fuentes

- Medicamentos y seleccion CIMA: etiqueta Informacion oficial CIMA/AEMPS.
- Formulario: Datos introducidos para tu pauta. CIMA no rellena dosis administrada,
  frecuencia, fechas ni instrucciones individuales.
- Calendario/fuentes del asistente: Tu pauta confirmada.
- Chat: Datos introducidos por ti, Contenido generado por IA local o Aviso de la
  aplicacion. La bienvenida estatica no se presenta como salida generada.

Solo cambian etiquetas del chat. No cambian prompts, modelo, herramientas ni
reglas del asistente: la seguridad de respuestas y el bypass de evidencia de la
auditoria siguen pendientes del checkpoint 11. Omitir script HTML no resuelve
prompt injection ni valida la interpretacion clinica de un modelo.

## Arquitectura Y Archivos

- `services/cima_client.py`: contratos publicos, normalizacion, paginacion,
  timeout y cache de catalogo; un cliente HTTP por operacion, reutilizado entre paginas.
- `services/cima_http.py`: politica comun y acotada de retry para GET.
- `services/cima_urls.py`: allowlist unica para enlaces y descargas.
- `services/cima_documents.py`: cache existente, UPSERT, descarga y extraccion.
- `api/medicamentos.py`: actualizacion opcional y errores HTTP controlados.
- `features/medicines`: reset, revision de peticiones, actualizar y procedencia.
- `TreatmentForm`, `CimaMedicineConfirmation`, `AssistantPage`: etiquetas de origen,
  sin cambios de pauta ni logica del modelo.
- Tests HTTP/cache/PostgreSQL, componentes y E2E nuevos de catalogo.
- README, arquitectura, modelo de datos, instalacion y roadmap actualizados.

Se conserva la tabla y su restriccion existentes; no hay migracion nueva. El
adapter documental sigue compartiendo modulo con SQLAlchemy/Pydantic. No se
afirma haber convertido esa vertical entera a Clean Architecture ni disponer de
un pool HTTP compartido entre workers. El presupuesto de red y limites actuales
no sustituyen el endurecimiento del checkpoint 13.

## Verificacion

| Prueba | Resultado |
| --- | --- |
| Backend completo en Docker con PostgreSQL y OCR espanol reales | 114 tests aprobados |
| Frontend Vitest / Testing Library, `--maxWorkers=2` | 72 tests aprobados |
| Build Vite + Workbox | Correcto, 40 entradas de precache, 525,97 KiB |
| E2E Edge 1440x900 y 390x844 | 24 aprobados |
| Visual adicional: detalle y error de camara, siete anchos | 14 casos sin overflow, botones pequenos ni errores JS |
| `git diff --check` | Correcto |

Comprobacion publica real, 2026-10-15: `ibuprofeno` devuelve 138 resultados y el
filtro `cinfa`, 6. Detalle del primer registro `80298` disponible; prospecto y
ficha tecnica responden `200` y `application/pdf`. Extraccion local del prospecto
devuelve dos fragmentos para la consulta de prueba, con fuente y hora de descarga.
Son observaciones fechadas, no conteos fijos ni una recomendacion de medicamento.
No se enviaron datos personales a CIMA ni se imprimio texto medico.

Browser plugin not available: se usa Playwright con Edge instalado. Los E2E de
catalogo simulan su API para comprobar UI; la consulta publica anterior verifica
la integracion real. OCR, PostgreSQL y PWA mantienen sus recorridos anteriores.
La camara nativa usa dispositivo sintetico del navegador; no certifica hardware.
Capturas/mediciones fuera del repo: `%TEMP%/app-medica-checkpoint-7`.

Permanecen los avisos heredados Starlette/httpx y Workbox/Vite. No hay scripts
de lint/typecheck configurados en el frontend. No se cambian credenciales ni `.env`.

Comandos desde `frontend`: `npm.cmd test -- --maxWorkers=2`, `npm.cmd run build`
y `npm.cmd run test:e2e -- --workers=1 --reporter=list`. Suite backend completa:

```powershell
docker compose run --rm --no-deps -e RUN_REAL_OCR=1 -v "${PWD}/backend:/app:ro" --entrypoint python backend -c "import os,pytest; os.environ['TEST_DATABASE_URL']=os.environ.pop('DATABASE_URL'); os.environ.pop('MCP_INTERNAL_URL', None); raise SystemExit(pytest.main(['-q','--tb=short']))"
```

## Revision Manual

La app queda reconstruida en [Medicamentos](http://localhost:8080/medicamentos).

1. Acepta Actualizar ahora para cargar la PWA nueva, sin borrar datos.
2. Busca ibuprofeno; filtra laboratorio Cinfa, comercializacion y receta. No
   interpretes diferencias con los conteos anteriores como error automatico:
   CIMA puede cambiar. Revisa el estado oficial y campos no disponibles.
3. Abre detalle, prospecto y ficha tecnica si existen. Verifica dominio HTTPS
   AEMPS y medicamento correcto; ausencia de enlace no debe crear uno inventado.
4. Actualiza resultados/detalle con el icono de recarga. Limpia busqueda: no
   deben permanecer datos del medicamento anterior. Cambia rapido de seleccion
   o cierra mientras carga y comprueba que no reaparece un detalle tardio.
5. Prueba sin coincidencias y, con DevTools Offline, un error de conexion. Un
   fallo no debe mostrarse como busqueda valida vacia ni usar datos caducados.
6. En Tratamientos, comprueba que elegir CIMA vincula nombre/registro pero no
   altera dosis ni horas. La pauta sigue siendo la que introduces o confirmas.
7. Para la camara del PC sigue [los pasos de permisos](instalacion-y-pruebas.md#si-no-se-abre-la-camara).
   El aviso permite distinguir permiso, dispositivo ausente o fallo al
   abrirlo. No se ha cambiado ningun ajuste de Windows/navegador automaticamente.

## Git Y Limites Pendientes

Checkpoint 6 cerrado en `9f2ee54`, sin push. El usuario valida el 7 y autoriza
su commit, con el ajuste de camara verificado. Se cierra en la misma rama, sin
push, y comienza solo el 8. El codigo nativo sigue usandose internamente para
elegir el mensaje; no se muestra ni se incorpora texto privado del driver.

Pendientes: camaras fisicas Android/iOS/PC, otros navegadores, catalogos que
cambien mientras se pagina, HTTP pooling/single-flight entre procesos, purga de
cache SQL y endurecimiento nativo/transporte. Consultas >1000 resultados se
rechazan, no se ofrecen como completas. PDF >80 paginas requiere el original.
La evaluacion de IA/MCP de produccion se mantiene separada en su checkpoint.

Referencia primaria: [CIMA REST API v1.23](https://cima.aemps.es/cima/resources/docs/CIMA_REST_API.pdf).
