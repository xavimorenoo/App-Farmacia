# Seguridad De Cuentas

Revision tecnica del checkpoint 10, 2026-10-19. No es una auditoria externa ni
una certificacion de produccion. Ver [decision](adr/0004-revocable-account-sessions.md)
y [revision manual](checkpoint-10-usuarios-privacidad.md).

## Autenticacion

- Email normalizado independiente del nombre visible. No se puede enviar rol o
  id propio en el registro. La propiedad del correo no se verifica durante el alta;
  queda pendiente un circuito de verificacion antes de un despliegue mas amplio.
- Contrasenas Argon2id de 10 a 256 caracteres. Login y reautenticacion limitados a
  256; se ejecuta el trabajo Argon2 en un thread y se verifica un hash ficticio
  ante cuentas inexistentes. No equivale a garantizar tiempo constante de red.
- JWT HS256 de acceso: sub/sid/tipo/iat/exp, normalmente 15 min. Solo memoria JS.
  La API verifica ademas sesion activa y rol actual. No acepta JWT sin expiracion,
  de otro tipo, ni tokens antiguos sin sid.
- Refresh de 30 dias absolutos, secreto aleatorio cuyo hash se guarda en servidor.
  Cada rotacion invalida el anterior de forma atomica; no extiende esos 30 dias. Logout
  invalida acceso y refresh de la sesion probada por cookie y/o bearer. Las otras
  sesiones permanecen abiertas; recuperacion de clave revoca todas y sus avisos.
  La revocacion impide nuevas peticiones; no retira respuestas o envios ya en vuelo.
- Cookie HttpOnly, SameSite=Strict, Path=/api/auth; Secure fuera de localhost.
  Nunca colocar tokens, contrasenas, codigos o VAPID privados en VITE_*.

## Recuperacion Y Administracion

Codigo de email de seis cifras, HMAC en servidor, 15 minutos y un solo uso.
Solicitarlo no cambia clave ni cierra sesiones. Confirmar cambia clave y revoca
sesiones, otros codigos de email y todos los codigos de emergencia antiguos. Tras
recuperar, genera nuevos codigos de emergencia desde Preferencias con tu clave.
La regeneracion normal invalida los anteriores sin cerrar las sesiones.

El administrador creado por CLI no tiene endpoints para consultar historiales
ajenos ni fijar claves ajenas. El endpoint administrativo acepta la clave del
administrador y envia el codigo solo al email almacenado del titular. SMTP no
configurado devuelve 503. SMTP de produccion con autenticacion requiere TLS.
Un administrador del SO/PostgreSQL sigue siendo un operador de confianza con
acceso tecnico a los datos; el rol de la app no protege frente a ese operador.

## Abuso, Cookies Y Origen

`auth_attempts` comparte presupuestos entre procesos: 12 operaciones de
credenciales por IP/minuto; login tambien por email/minuto; recuperacion 5 por
email/15 minutos. Refresh/logout tienen su propio presupuesto de 120/IP/minuto.
Ventanas fijas; en el borde pueden darse dos cupos consecutivos. 429 incluye
Retry-After=60 como primera espera, no garantiza desbloqueo del cupo de 15 min.
Los contadores solo guardan claves HMAC y caducidad, no email/IP en claro.

Un proxy no confiable no puede elegir IP por X-Forwarded-For. Con la configuracion
actual, varios clientes del mismo proxy pueden compartir presupuesto. Configurar
una cadena de proxies de confianza y proteccion de borde es tarea de produccion;
no usar `--forwarded-allow-ips=*` ni ampliar limites para ocultar fallos de tests.

Peticiones de navegador que mutan datos rechazan Origin ajeno o Sec-Fetch-Site
cross-site. CORS permite solo FRONTEND_ORIGIN explicitos. Clientes nativos sin
Origin siguen necesitando su bearer/cookie; CORS no sustituye autenticacion.
La SPA y `/api` deben compartir origen. Usa el mismo hostname en todas las pruebas:
localhost y 127.0.0.1 no son el mismo origen ni comparten cookies.

## Configuracion Y Logs

Produccion rechaza JWT_SECRET corto/default, memoria/create_all, expiraciones
fuera de rango y HTTP/cookie insegura fuera de loopback. Docker local admite
COOKIE_SECURE=false exclusivamente con origenes localhost/127.0.0.1/::1. Para
Tailscale configura el origen HTTPS exacto y COOKIE_SECURE=true. No se cambia ni
se imprime ningun .env privado en este checkpoint.

Nginx no registra peticiones `/api`; su log de error de esa ruta queda en critico.
Uvicorn de Compose usa --no-access-log, tambien MCP. Para ejecucion manual usa:

```text
uvicorn app.main:app --reload --env-file .env --port 8001 --no-access-log
```

Las respuestas de validacion no devuelven el input. Los errores imprevistos y
los fallos SMTP/SSE se registran con clase/codigo, sin excepcion cruda, traceback,
SQL parameters, email, endpoint push ni contenido medico. SQLAlchemy oculta
parametros. CP13 anade logs JSON con campos permitidos y X-Request-ID generado
en servidor; no serializa mensajes/tracebacks arbitrarios. Nginx desactiva tambien
access logs fuera de /api. Alertas y politicas del host/proxy externo siguen
pendientes. No habilites echo/debug en produccion.

Readiness verifica PostgreSQL/revision sin exponer diagnostico; los cuerpos JSON
y multipart estan acotados antes de parser/auth, con timeout de subida. El pool
SQL y concurrencia del servidor tambien son limitados. No sustituyen rate limits
de borde ni un presupuesto de memoria/carga probado. HSTS solo se activa con
APP_HSTS_HEADER en un origen HTTPS real; no para localhost HTTP.
[Operacion, rotacion y limites](operacion-y-recuperacion.md).

## Limites

Sin MFA, verificacion inicial de email, panel de sesiones ni prueba de intrusion
externa. Registro abierto significa abierto dentro del perimetro privado: tailnet
y firewall deben configurarse; no publicar directamente estos servicios en Internet.
El riesgo de XSS, extensiones maliciosas, perfil compartido u operador del PC no
desaparece al cifrar IndexedDB. Consulta privacy.md para borrado y backups.

## Asistente Local - Salida Verificable

El [CP11](checkpoint-11-asistente-auditoria.md) sustituye el filtro por keywords
por seleccion de evidencias del turno y renderizado del host. No muestra prosa
clinica libre del modelo. Las siete tools conservan scope autenticado y lectura;
IDs ajenos, campos extra y selecciones invalidas se rechazan sin publicar fuentes.
Contexto/historial cliente, documentos y campos personales no son instrucciones.
Consultas CIMA externas deben partir de texto del turno o registros oficiales,
no de notas personales devueltas por calendario. Solo se permiten URLs locales
para Ollama/MCP y dominios AEMPS para documentos; no hay navegacion web general.
El asistente exige CIMA_BASE_URL=https://cima.aemps.es/cima/rest para evidencia
oficial, evitando etiquetar respuestas de una API alternativa como AEMPS.

Hay limites de rondas, tools, tamanos, tiempo, admisiones y concurrencia. No se
propagan errores crudos de tools al modelo. Cancelar o salir evita restaurar
respuestas tardias. No se guardan chats ni se anaden datos a caches medicas offline.
Estas barreras no prueban pertinencia del fragmento, exactitud de extraccion PDF,
seguridad clinica o inmunidad total a prompt injection. El aviso medico no es una
barrera suficiente por si solo. Ver limites y validacion manual en el informe.
