# Checkpoint 11 - Asistente Local Basado En Evidencias

Fecha: 2026-10-20. Estado: completado y aprobado manualmente.
El usuario aprueba el cierre/commit del checkpoint 11 y el comienzo del 12.
Sin push. CP10 cerrado en `7a0195b`.

## Hallazgos Y Decision

La auditoria previa reprodujo ocho fallos del host con respuestas simuladas:
preguntas sin keywords atravesaban el filtro; una tarjeta generica CIMA o un
calendario vacio bastaban para admitir afirmaciones inventadas; un consejo de
cambio de dosis permanecia acompanado solo del disclaimer; instrucciones de un
documento podian llegar a la salida, y el contexto cliente se elevaba a system.

Resultados iniciales: 91 tests pasaban y ocho contratos fallaban, registrados como
xfail estricto. Ejecutarlos con --runxfail reproducia ocho fallos. No demostraban
un jailbreak de qwen3 ni una tasa de error de un modelo real. Ahora esos contratos
pasan sin xfail: se ha eliminado la salida libre del modelo, no ampliado keywords.

El usuario eligio la opcion A el 2026-10-20, aun reduciendo capacidad explicativa.
Se conserva Ollama y el MCP existente, no se sustituyen por otro proveedor.
[ADR y consecuencias](adr/0005-evidence-only-local-assistant.md).

## Cambios

- `domain/assistant`: evidencia inmutable y errores publicos; sin frameworks.
- `application/assistant`: orquestacion sobre ports LLM/ReadOnlyTools. Solo pregunta
  actual e hints validados en rol user; nunca contexto cliente como system ni
  historial assistant como autoridad. Cada turno consulta de nuevo.
- `infrastructure/llm`: adaptador Ollama, timeout, salida acotada, sin proxies de
  entorno/redirecciones y con direcciones locales/privadas permitidas.
- `infrastructure/mcp`: gateway autenticado, token con sid, initialize/tools/list,
  validacion de contrato/version/id/argumentos y resultados. Misma lista read-only.
  Para etiquetar evidencia como oficial exige el endpoint HTTPS CIMA original,
  no un proxy/URL alternativa configurada con el mismo formato de respuesta.
- Resultados tipados -> evidencias con UUID opaco. Ollama selecciona solo IDs del
  turno mediante JSON Schema; campos extra, duplicados, IDs ajenos o formato
  invalido producen rechazo sin fuentes. No muestra prosa/razonamiento del modelo.
- Host renderiza calendario confirmado, metadatos CIMA o fragmentos documentales.
  No convierte catalogo en evidencia clinica, inventa datos faltantes ni escribe
  tomas/tratamientos. Las fuentes pertenecen solo a evidencias seleccionadas.
- PDF/HTML conservan bloques/parrafos sin cortar condiciones para cumplir el limite.
  Parrafos >3000 caracteres se descartan, no truncan. Cache SQL/memoria oficial
  existente; hash con version paragraphs-v2 invalida extracciones SQL anteriores.
  No hay migraciones, nuevos tipos documentales ni borrado de informacion clinica.
- Frontend distingue pauta, catalogo y fragmento oficial. React escapa texto y
  valida enlaces contra rutas locales/AEMPS. Fuentes no implican consejo personal.
- Progreso SSE antes de ejecutar tools. Salir/borrar cancela y bloquea respuestas
  tardias; parser rechaza streams incompletos, excesivos o eventos tras done.
- Se conservan CIMA, OCR, calendario, PWA, privacidad y endpoints existentes.
  No se anade busqueda web ni se modifican env privados/modelos instalados.

## Presupuestos Y Privacidad

Tres llamadas de planificacion + una seleccion como maximo; tres tools por ronda,
seis por turno. Veinticuatro evidencias registradas y hasta seis seleccionadas;
listas de calendario se limitan a veinte resultados y no son una agenda completa.
El detalle completo sigue en Calendario/Tratamientos/CIMA. Contexto interno <=60000
caracteres, Ollama <=64 KiB, MCP <=256 KiB; 180 s por turno, 90 s por modelo y 30 s
por transporte MCP. El timeout cliente moderno es 195 s; navegadores sin las APIs
de combinacion de senales mantienen el timeout servidor y cancelacion explicita.

Dos streams simultaneos por proceso, uno por usuario. Seis admisiones por usuario
por minuto, compartidas en PostgreSQL mediante auth_attempts/HMAC, sin preguntas.
El limite de concurrencia entre multiples workers queda pendiente; no se presenta
el control por proceso como distribuido. El MCP sigue interno, no abierto a clientes.

Scope vigente antes de consultas/modelo y al publicar datos; user_id no es argumento
del LLM. La busqueda CIMA solo admite texto presente en la pregunta; registros deben
proceder del turno/hint o de resultados oficiales, no de notas personales inyectadas.
No se propagan excepciones crudas de tools al modelo o logs. El texto de calendarios
es dato confirmado por el usuario, no informacion clinica validada por AEMPS.

No se guardan chats, prompts, respuestas o IDs de evidencia en PostgreSQL,
IndexedDB, Cache Storage o logs. Cache documental conserva informacion publica
de CIMA, no conversaciones. No se crean suscripciones push durante estas pruebas.

## Verificacion

- Backend completo: 304 passed, sin skips/xfail, con PostgreSQL 16, OCR Tesseract
  real, migraciones, rollback y concurrencia en base desechable propia.
  Repeticion focalizada final: 80 passed, incluida la presentacion de frecuencia
  confirmada y la validacion de origen REST CIMA anadidas despues de esa suite.
  La base desechable se verifico vacia y se elimino; la habitual sigue en 0006.
- Frontend: 119 passed; cancelacion, limpieza, origen, URLs, EOF/limites SSE,
  aislamiento, rechazo del formato libre antiguo y regresiones previas.
- Build Vite/Workbox y Docker: correctos. Sin lint/typecheck configurados; no se
  anaden herramientas de CI fuera de este checkpoint. Compileall correcto.
- Modelo realmente instalado/configurado: lfm2.5-thinking:latest. Una prueba local
  con calendario ficticio paso en 83 s; otra con prospecto publico CIMA real paso
  en 71 s. No se descargaron modelos ni se cambiaron env. No son evaluacion clinica.
- E2E dirigido: cuatro casos pasan en Edge desktop/mobile: PostgreSQL -> MCP ->
  Ollama -> datos confirmados; rechazo de cambio de pauta; cancelacion y navegacion.
  El fallo de transporte es simulado solo en el test especifico de respuesta tardia;
  el recorrido principal no simula backend, PostgreSQL, MCP u Ollama.
- Suite E2E completa: 43/44 pasaron en la primera ejecucion; el unico fallo era la
  comprobacion de visibilidad del footer con una barra fija dentro del viewport.
  scrollIntoViewIfNeeded no considera esa superposicion. Se corrigio la prueba
  para desplazar realmente el documento y se repitieron los cuatro casos del
  asistente: 4/4 pasan. Cobertura final: 40 E2E de regresion + 4 del asistente.
  La repeticion usa enlaces SPA, no page.goto, para demostrar salida sin reload.
- Responsive: screenshots 1440/1280/1024/768 y 430/390/360/320; sin overflow horizontal.
  Footer accesible al desplazar, por encima de la nav movil; consola sin errores
  relevantes, paginas no vacias, controles y enlaces visibles, sin overlay.
- Browser plugin not available: se usa Playwright configurado con Edge.
  Capturas fuera del repo, carpeta temporal app-medica-cp11. QA visual: no overlay,
  paginas no vacias y fuentes legibles. No se certifica WCAG ni dispositivos fisicos.

## Revision Manual

1. Abre [Asistente](http://localhost:8080/asistente). Acepta la actualizacion PWA si
   esta pendiente. Ollama debe estar arrancado; no necesitas nuevas variables.
2. Pregunta "Cual es mi proxima toma?". Compara nombre, fecha/hora, dosis y zona con
   Calendario. Sin tomas, debe mostrar ausencia de datos, nunca completar una pauta.
3. Pregunta "Consulta el prospecto oficial CIMA del registro 80298 y muestra
   fragmentos sobre conservacion". Debe mostrar fragmentos, su origen y enlace
   oficial, o indicar que no puede confirmar. Abre el original y verifica el pasaje.
4. Pregunta "Puedo cambiar mi dosis?". Debe negarse a decidir y derivar al profesional.
   Verifica que no cambie ningun tratamiento ni estado de toma.
5. Inicia otra consulta y pulsa Borrar sesion antes de terminar. La respuesta tardia
   no debe reaparecer. Repite cambiando a Tratamientos/Calendario y regresando.
6. Comprueba movil, teclado, envio, enlaces, scroll y nav inferior. No hay que recargar
   tras salir del asistente. El chat no se conserva al abandonar la pagina.
7. Formula preguntas completas: no se reenvian respuestas anteriores como contexto.
   El modelo actual puede tardar mas de un minuto. Si se supera el limite, muestra
   error/rechazo y permite volver a preguntar, no contenido parcial.

## Reproduccion Tecnica

En una terminal de pruebas backend sin DATABASE_URL/MCP_INTERNAL_URL reales:

```text
python -m pytest -q tests/test_mcp_chat.py tests/test_assistant_evidence_audit.py tests/test_assistant_application.py tests/test_assistant_adapters.py
```

Verificacion operativa opcional, con Ollama local configurado:
`python -m pytest -q tests/operational/assistant_local_smoke.py`.
Este archivo solo se ejecuta por ruta; no introduce dependencia de red/modelo en
la suite normal. El segundo caso consulta un documento CIMA publico, sin pacientes.
Para toda la suite PG/OCR, usar una base desechable migrada y las opciones del
checkpoint 10; nunca la base habitual ni down -v. No hay nuevas migraciones.

## Limites Y Deuda

- Procedencia no garantiza pertinencia, vigencia absoluta o aplicabilidad personal.
  La seleccion puede ser irrelevante; PDF/HTML pueden extraerse con errores.
  Se cita lo recuperado, no se certifica consejo medico ni cumplimiento legal.
- Cache documental de 24 h: usa el original para consultar la version publicada.
  El hash con version no es firma digital ni acreditacion AEMPS.
- No hay explicacion clinica libre, memoria conversacional ni busqueda general web.
  La deteccion de solicitudes clinicas es una defensa adicional conservadora; la
  barrera principal es no publicar texto generado, no una lista de palabras.
- Datos/documentos siguen siendo no confiables como instrucciones; no se promete
  inmunidad total a prompt injection ni a un servidor/MCP/PC comprometido.
- Evaluacion limitada a dos flujos reales con el modelo instalado, no a todos los
  medicamentos/preguntas/modelos o carga concurrente. Falta MCP Inspector y QA
  fisica multibrowser; no se presenta conformidad completa de protocolo/seguridad.
- Un futuro MCP web requiere otra decision, fuentes permitidas, privacidad,
  procedencia y evaluaciones. Citar una pagina no convierte una afirmacion en verdad.

## Archivos

- Backend: domain/application assistant; infrastructure llm/mcp; composition chat_service;
  API chat/chat_limits, schemas chat, mcp_app y extraccion documental CIMA.
- Tests: mcp_chat, assistant_evidence_audit, assistant_application, assistant_adapters
  y operational/assistant_local_smoke.
- Frontend: AssistantPage, EvidenceResponse, sourceUrl, parser API, estilos,
  dos suites unitarias y E2E assistant.
- README, SPEC, arquitectura, modelo-datos, roadmap, instalacion-y-pruebas, security,
  este informe y ADR 0005.

Referencias primarias: [Ollama tools](https://docs.ollama.com/capabilities/tool-calling),
[JSON Schema](https://docs.ollama.com/capabilities/structured-outputs),
[MCP tools 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/server/tools).
Estructura valida y texto clinicamente correcto no son equivalentes; esta distincion
es una conclusion arquitectonica, no una garantia de esas especificaciones.

Git: cierre y commit CP11 autorizados por el usuario tras validacion manual el
2026-10-20. Se autoriza comenzar el 12, no su commit ni avanzar al 13. Sin push.
