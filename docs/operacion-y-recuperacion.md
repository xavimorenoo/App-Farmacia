# Operacion, Despliegue Y Recuperacion

CP13, 2026-10-21. Para instalacion inicial sigue [la guia](instalacion-y-pruebas.md).
Estos pasos son del proyecto habitual `app-medica`. Las pruebas automatizadas usan
otro proyecto y nunca su volumen. No uses down -v, prune, reset ni --clean sobre
la base activa. No publiques credenciales ni la salida de docker compose config.

## 1. Actualizar Y Verificar

Desde la raiz en CMD o PowerShell, con Docker Desktop abierto:

```text
docker compose --env-file .env build --pull --no-cache postgres backend frontend
docker compose --env-file .env up -d --wait postgres backend mcp frontend scheduler
docker compose ps
docker compose exec backend alembic current
curl.exe --fail http://localhost:8080/health/live
curl.exe --fail http://localhost:8080/health/ready
```

La revision esperada actual es `20261019_0006`. Las dos URLs deben responder 200
con status ok/ready, sin conexiones, versiones o credenciales. /api/health se
mantiene por compatibilidad; no sustituye a readiness. Si no arranca, consulta:

```text
docker compose logs --tail 50 backend mcp scheduler
```

No pegues logs de herramientas externas sin revisarlos. Los eventos de app son
JSON con request_id, metodo, plantilla de ruta, codigo y duracion; no cuerpo,
querystring, nombre de medicamento, email, tokens ni identificadores de recursos.
X-Request-ID permite localizar una peticion sin copiar sus datos. Nginx/Uvicorn no
generan access logs; la rotacion local Docker es 3 archivos de 10 MB por servicio.

Para parar sin borrar datos: `docker compose stop`. Para reiniciar codigo ya
construido: `docker compose restart backend mcp scheduler frontend`. Si cambias
codigo/env, usa up -d --build --wait: restart no aplica imagenes ni env nuevos.
Los procesos reciben SIGTERM, dejan de admitir trabajo y liberan sus pools. El
scheduler acaba la entrega actual y no reclama otra; un envio ya en vuelo no se
puede retirar. Los limites de parada no garantizan terminar cualquier fallo de red.

Nginx re-resuelve backend con el DNS interno de Docker al recrear contenedores;
no conserva indefinidamente la IP anterior. Puede haber un breve intervalo de
indisponibilidad durante el reemplazo: no se promete despliegue sin interrupcion.
El upstream usa zone/resolve y requiere Nginx open-source 1.27.3+; se verifica
nginx -t y recuperacion de /health/ready con la imagen construida.

## 2. Variables Opcionales Nuevas

No hay nuevas claves obligatorias ni se modifican tus .env privados. Los defaults
ya estan en codigo/Compose. Si ajustas uno, usa .env en Docker o backend/.env en
ejecucion nativa; nunca VITE_* para credenciales.

| Variable | Default | Uso |
| --- | --- | --- |
| POSTGRES_DB | app_medica | Base elegida; no crea otra en un volumen ya inicializado |
| DB_POOL_SIZE | 5 | Conexiones persistentes por proceso |
| DB_MAX_OVERFLOW | 5 | Conexiones adicionales por proceso |
| DB_POOL_TIMEOUT_SECONDS | 5 | Espera de conexion libre |
| DB_COMMAND_TIMEOUT_SECONDS | 30 | Limite de sentencias normales |
| APP_HSTS_HEADER | vacio | Solo HTTPS real: max-age=31536000 |

Backend, MCP y scheduler tienen pools independientes: con los defaults, como maximo
10 conexiones por proceso, ademas de migraciones, operacion y sondas de salud.
Readiness abre una conexion corta independiente para poder fallar y terminar
incluso si PostgreSQL no responde; no mide la ocupacion del pool de negocio.
Ajusta al presupuesto
real de PostgreSQL; aumentar workers multiplica conexiones. No hay benchmark de carga.
Usa contrasenas largas aleatorias URL-safe en POSTGRES_PASSWORD porque Compose
construye el DSN con ese valor. Un DATABASE_URL propio debe codificar los caracteres
especiales de sus componentes. Nunca uses los placeholders del ejemplo: produccion
rechaza tambien prefijos JWT replace-/development-/change-me/changeme.

Para Tailscale, configura FRONTEND_ORIGIN con tu URL HTTPS exacta,
COOKIE_SECURE=true y APP_HSTS_HEADER=max-age=31536000. HSTS queda vacio para
localhost HTTP y no incluye subdominios/preload. Verifica manualmente el header
en esa URL HTTPS antes de considerarlo aplicado. No se simula TLS con el test nginx -t.
No abras directamente PostgreSQL, MCP, Ollama o FastAPI a Internet.

## 3. Migraciones Y Rollback

```text
docker compose exec backend python -m app.operations migrate
docker compose exec backend alembic current
```

El arranque ejecuta el primer comando antes de Uvicorn. En una base realmente
vacia usa el snapshot SQL congelado de 0006, stamp fijo y upgrades futuros en una
transaccion; bases existentes siguen su version. Sin version valida falla cerrado.
No uses stamp head para ocultar diferencias. No se cambia el esquema de tus datos
al instalar CP13. [Decision, restricciones y pruebas](adr/0006-operational-bootstrap-and-recovery.md).

Antes de actualizar conserva imagen/revision Git conocida y backup verificado.
Un rollback de aplicacion solo es valido si el esquema sigue siendo compatible.
No ejecutes downgrade a ciegas ni vuelvas a base/0001: esa historia inicial conserva
DDL destructivo. Para una nueva revision revisa su downgrade y pruebalo primero
en una copia aislada. Las pruebas actuales de 0006 -> 0005 -> 0006 no acreditan
todos los caminos historicos ni permiten saltarse esta revision.

## 4. Crear Una Copia Binaria

Requiere Python 3.11+ y Docker. Crea antes una carpeta privada fuera del repositorio
y, preferiblemente, fuera de OneDrive. Este helper escribe un dump SIN CIFRAR: usa
un volumen/carpeta cifrada con acceso restringido y una segunda copia protegida.
No subas ni adjuntes estos archivos; contienen salud, cuentas, hashes y sesiones.

```text
py -3.12 scripts/database.py backup --file "C:/Backups/AppMedica/2026-10-21.dump" --acknowledge-sensitive-data
```

Se crean .dump y .dump.json (SHA256/fecha/formato); no se sobrescriben. Usa un nombre
nuevo para cada copia. No hay redireccion > ni Get-Content sobre datos binarios.
Un fallo deja, como mucho, un archivo parcial sin manifiesto valido: no se usa para
restaurar. El hash no cifra ni autentica la copia. No hay calendario de backups,
retencion o cifrado automaticos; acuerdalos antes de usar datos reales a escala.

## 5. Probar Una Restauracion Sin Tocar La Base Activa

Usa exclusivamente una copia de confianza. PostgreSQL advierte que pg_restore
puede ejecutar codigo del dump: [documentacion oficial](https://www.postgresql.org/docs/16/app-pgrestore.html).
Para datos reales manten el perimetro privado y acuerda la ventana de operacion;
la prueba crea una copia completa temporal, aunque luego la borre.

```text
py -3.12 scripts/database.py restore-check --file "C:/Backups/AppMedica/2026-10-21.dump" --acknowledge-sensitive-data --trusted-backup
```

Comprueba SHA256, restaura en app_medica_restore_<uuid>, lee revision y comprueba
que users/treatments/doses son consultables; despues borra SOLO esa base generada.
No inspecciona ni imprime registros. Eso prueba integridad/restaurabilidad basica,
no equivalencia clinica, todos los datos ni compatibilidad con otra version.
La suite automatizada adicionalmente compara filas sinteticas concretas.

Para conservar la copia y recuperar servicio, anade --keep-restored-database.
El comando muestra su nombre. No existe promocion automatica:

1. Para backend, MCP y scheduler con `docker compose stop backend mcp scheduler`.
2. Conserva la base antigua. Revisa la copia y compatibilidad, reaplica solicitudes
   de borrado posteriores al backup y revoca sesiones recuperadas antes de publicar.
3. Cambia POSTGRES_DB en .env al nombre generado; no cambies POSTGRES_PASSWORD si
   solo eliges otra base del mismo cluster. El helper ya creo esa base.
4. Arranca backend/MCP/frontend con up -d --wait; comprueba readiness/login/datos
   de prueba. No actives aun scheduler: las entregas restauradas requieren revision
   para evitar reenvios o suscripciones/sesiones que ya se hubieran revocado.
5. Reactiva avisos solo tras esa revision. Conserva la base anterior segun una
   politica privada de retencion; este documento no autoriza borrarla.

No hay comando de revocacion masiva/promocion guiada en la CLI actual. Un operador
debe planificar esos pasos de recuperacion; no se presenta como failover listo.

## 6. Rotacion De Secretos

Haz copia verificada, ventana de mantenimiento y reinicia todos los procesos que
usan cada valor. No pegues los valores en chats, tickets, VITE_* o comandos shell.

- POSTGRES_PASSWORD: cambiar .env no cambia un rol en un volumen existente. Con
  la app parada entra `docker compose exec postgres psql -U app_medica -d postgres`
  y usa `\password app_medica` de forma interactiva. Actualiza .env y cualquier
  backend/.env nativo y recrea servicios. No imprimas el DSN.
- JWT_SECRET: cambia a un secreto aleatorio nuevo; recrea backend/MCP/scheduler.
  Los JWT y codigos de correo HMAC anteriores dejan de ser validos. Eso por si
  solo no revoca hashes de refresh/suscripciones: una rotacion por compromiso
  requiere ademas revocacion de sesiones y codigos en la base antes de reabrir.
- VAPID: reemplaza el par completo, recrea backend/scheduler y vuelve a inscribir
  cada dispositivo desde Preferencias. Las suscripciones de la clave anterior
  no se transfieren automaticamente. Coordina baja/reinscripcion con los usuarios.
- SMTP: revoca la clave del proveedor, actualiza SMTP_PASSWORD y recrea backend.
  Prueba recuperacion con una cuenta controlada, sin publicar el codigo recibido.

No hay rotacion automatica/KMS. El rol de DB actual es propietario con privilegios
elevados: separar roles runtime/migrador/backup y aplicar ACL minimas queda pendiente
para abrir el servicio a un ambito mayor que la instalacion privada.

## 7. Limites Y Diagnostico

- JSON/MCP: 256 KiB; peticion multipart OCR: 12 MiB, archivo OCR: 10 MiB. La
  peticion tiene 30 s para subir. PDF/pixeles/concurrencia mantienen sus limites
  previos. Un 413/408 no conserva el archivo ni debe mostrarse como fallo medico.
- CIMA: timeout global 30 s y retry limitado solo de lecturas transitorias;
  Ollama: 90 s por llamada/180 s por turno; Nginx espera hasta 200 s por lectura
  API. Un timeout no se convierte en una respuesta inventada.
- Readiness no acredita que CIMA/Ollama/push funcionen. El heartbeat del scheduler
  acredita progreso reciente del proceso; con VAPID vacio no envia nada, aunque
  este healthy. Comprueba tambien configuracion y Preferencias.
- CSP, frame/nosniff/referrer y cache API no-store se comprueban en E2E. No hay
  prueba de intrusion, certificacion AA, TLS real ni prueba fisica iOS/Android.
- Limites de auth compartidos por PostgreSQL siguen vigentes. Detras del proxy
  varios clientes comparten IP; no se confia en X-Forwarded-For arbitrario. No
  desactives rate limiting para ocultarlo. Una cadena de proxies de confianza y
  proteccion de borde requieren diseno propio antes de un despliegue publico.
- Base images sin digest fijo, metricas/alertas y carga sostenida siguen pendientes.
  El checkpoint 14 de [CI](ci.md) ya fue completado, aprobado e integrado en main;
  no acredita por si solo el funcionamiento en un servidor concreto.
