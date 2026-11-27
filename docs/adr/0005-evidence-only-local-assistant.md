# ADR 0005 - Asistente Local Con Salida Basada En Evidencias

Fecha: 2026-10-20. Decision de producto aprobada por el usuario: opcion A.
Implementacion del checkpoint 11 validada manualmente y cierre/commit aprobados
por el usuario el 2026-10-20. Sin push.

## Contexto

La auditoria reprodujo ocho fallos: el host aceptaba texto libre del modelo con
una fuente generica o incluso sin datos. Un prompt, citas o JSON Schema no prueban
que una explicacion clinica sea correcta. El usuario prioriza procedencia verificable
frente a capacidad explicativa. No se sustituye Ollama ni se anaden proveedores.

## Decision

- Ollama planifica consultas MCP de lectura y selecciona IDs opacos de evidencias
  efimeras del turno. No decide el contenido final ni construye enlaces.
- El backend valida la seleccion y renderiza campos tipados del calendario,
  metadatos oficiales o fragmentos documentales. Prosa, razonamiento, instrucciones
  y campos extra del modelo se descartan. IDs desconocidos/ajenos o formato invalido
  producen rechazo sin fuentes. No se reutiliza evidencia entre turnos.
- Los mensajes assistant e historial del cliente no se reenvian como evidencia;
  cada pregunta es independiente. Los hints de consulta se validan y van en rol
  user, nunca system. El usuario/sesion se inyectan exclusivamente en el gateway.
- Se conservan las siete tools read-only, con validacion local de argumentos,
  contrato MCP interno y scope antes de consultar y antes de publicar resultados.
- El proveedor y las tools implementan ports pequenos; los casos de uso no importan
  HTTP, FastAPI, SQLAlchemy ni infraestructura. El adaptador Ollama acepta solo
  direcciones locales/privadas y desactiva proxies de entorno/redirecciones.
- No hay busqueda web general. Un futuro MCP web requerira otra decision, lista de
  fuentes, politica de privacidad y evaluaciones. Una URL citada no prueba veracidad.

## Limites Y Consecuencias

No hay resumen ni explicacion clinica libre. Las decisiones de diagnostico,
combinacion o cambio de pauta se derivan al profesional. El modelo todavia puede
seleccionar un fragmento irrelevante o no seleccionar ninguno: procedencia no es
pertinencia ni aplicabilidad a un paciente. PDF/HTML pueden extraerse con errores
y el documento completo sigue siendo la referencia. No se certifica seguridad
clinica, inmunidad a prompt injection, WCAG o preparacion global para produccion.

Tres rondas de planificacion y una seleccion como maximo; tres tools por ronda,
seis en total, 180 s por turno. Dos streams simultaneos por proceso, uno por usuario;
seis admisiones por usuario/minuto compartidas en PostgreSQL. Un despliegue de
varios workers necesitara control distribuido de concurrencia; el presupuesto
temporal ya usa el almacenamiento compartido existente.

No hay cambios de esquema, nuevas variables obligatorias o persistencia de chats.
La cache documental se invalida por version de extraccion dentro del hash; no se
modifican tratamientos ni recetas. El hash es integridad de cache, no firma AEMPS.
