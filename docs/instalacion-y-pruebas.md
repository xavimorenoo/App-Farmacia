# Configuración avanzada y pruebas

Esta guía está pensada para quien administra una instalación privada o mantiene el proyecto. Para entrar en una instancia existente o montar la básica con Docker, usa la [guía corta de instalación y uso](instalacion-rapida.md).

El correo de recuperación, el asistente Ollama y Web Push son opcionales. Usa tus propios valores en el `.env` privado del servidor. Si compartes el equipo con otras aplicaciones, asigna un proyecto de Compose y puertos propios. Consulta las [versiones publicadas](https://github.com/xavimorenoo/App-Farmacia/releases) y los [controles de CI](ci.md).

## 1. Requisitos

- Git.
- Docker Desktop con Docker Compose v2.
- Ollama, solo si vas a habilitar el asistente.
- Tailscale si se accedera desde movil u otro PC.
- Memoria suficiente para Windows, Docker y el modelo elegido. No se garantiza
  qwen3:8b con 8 GB fisicos totales; medir capacidad y latencia antes de instalarlo.

El PC debe permanecer encendido para CIMA, OCR, sincronizacion, chat y Web Push.

Para desarrollar/verificar: Python 3.12+ y Node 22.13+ (ESLint 10). Docker no
necesita una instalacion Python/Node global para servir la app. Las pruebas y
controles de calidad no requieren copiar secretos: consulta [CI](ci.md) y
[verificacion aislada](testing.md). No ejecutes pytest contra la base habitual.

## 2. Preparar El Repositorio

```powershell
git clone https://github.com/xavimorenoo/App-Farmacia.git app-medica
cd app-medica
Copy-Item .env.example .env
```

Genera valores aleatorios en PowerShell:

```powershell
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$postgresBytes = New-Object byte[] 32
$jwtBytes = New-Object byte[] 48
$rng.GetBytes($postgresBytes)
$rng.GetBytes($jwtBytes)
-join ($postgresBytes | ForEach-Object { $_.ToString('x2') })
[Convert]::ToBase64String($jwtBytes)
$rng.Dispose()
```

Usa el primer valor como `POSTGRES_PASSWORD` y el segundo como `JWT_SECRET` en `.env`. No reutilices las claves del ejemplo.

### Que Archivo `.env` Usa Cada Modo

- `.env`, en la raiz: es el unico archivo que usa Docker Compose. Debe contener los valores de `.env.example`.
- `backend/.env`: solo se usa al ejecutar FastAPI directamente desde `backend`; copia `backend/.env.example` y usa la misma contrasena en `DATABASE_URL`.
- `frontend/.env`: solo se usa con `npm run dev`; deja `VITE_API_BASE_URL=` vacio para usar el proxy de Vite.

Docker Compose lee estos ajustes de su archivo `.env`.

- `POSTGRES_PASSWORD`: contrasena aleatoria larga de PostgreSQL.
- `JWT_SECRET`: secreto aleatorio de al menos 32 caracteres. Cambiarlo invalida
  JWT y codigos HMAC anteriores; no sustituye la revocacion de sesiones y push en
  la base. Consulta la rotacion de secretos en la guia operativa.
- `COOKIE_SECURE=false` para `localhost`; usa `true` con la URL HTTPS de Tailscale.
- `REGISTRATION_ENABLED=true` mientras quieras permitir nuevas cuentas.
- `FRONTEND_ORIGIN=http://localhost:8080` en Docker local.
- `SMTP_*` para habilitar el correo de recuperación.
- `OLLAMA_BASE_URL` y `OLLAMA_MODEL` para el asistente local opcional.
- `VAPID_*` para los avisos opcionales de Web Push.
- `APP_PORT`, `POSTGRES_HOST_PORT` y `ADMINER_PORT`: puertos locales; normalmente `8080`, `5432` y `8081`.

Si PostgreSQL ya tiene datos, no cambies solo `POSTGRES_PASSWORD` en `.env`: el volumen conserva la contrasena anterior. Cambiala primero de forma interactiva y despues actualiza `.env`:

```powershell
docker compose --env-file .env exec postgres psql -U app_medica -d app_medica
\password app_medica
\q
```

Si es una instalacion nueva y aun no has arrancado PostgreSQL, basta con definir la contrasena definitiva antes del primer `docker compose up`.

### Configurar Recuperacion Por Correo

El registro y el inicio de sesión utilizan el correo electrónico. Si quieres enviar códigos de restablecimiento, rellena `SMTP_*` en el `.env` privado del servidor. Este ejemplo usa un dominio ficticio y deja la contraseña vacía.

```text
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=tu-cuenta@example.com
SMTP_PASSWORD=
SMTP_FROM_EMAIL=tu-cuenta@example.com
SMTP_FROM_NAME=App Farmacia
SMTP_STARTTLS=true
SMTP_USE_SSL=false
```

Usa el servidor, puerto y modo TLS que indique tu proveedor y una credencial específica de envío. Guarda la credencial en el `.env` privado. Si dejas SMTP sin configurar, puedes recuperar la cuenta con los códigos de emergencia.

## 3. Instalar Ollama

Ollama solo es necesario para el asistente. Instalarlo desde su fuente oficial
y elegir un modelo local compatible con herramientas y validado para el hardware.
El default qwen3:8b no es una descarga obligatoria. Solo si se ha elegido ese
modelo y comprobado que hay recursos suficientes:

```powershell
ollama pull qwen3:8b
ollama list
```

La aplicacion de Ollama suele iniciar el servicio en `http://localhost:11434`. Si no esta activo:

```powershell
ollama serve
```

Configura `OLLAMA_BASE_URL` con una dirección privada que solo necesite alcanzar el backend y mantén la API de Ollama fuera de Internet. Para usarlo en modo local, selecciona un modelo descargado y desactiva las funciones de nube de Ollama. El historial del chat se mantiene en memoria del navegador mientras la página está abierta. [Configuración de Ollama](https://docs.ollama.com/faq#how-do-i-disable-ollama-cloud-features)

## 4. Generar VAPID

Con la instancia en marcha, genera en el servidor el par de claves para Web Push.

```powershell
docker compose --env-file .env exec backend python -m app.cli generate-vapid
```

Copia `VAPID_PUBLIC_KEY` y `VAPID_PRIVATE_KEY` al `.env` privado de esa instancia. La clave privada debe permanecer en el servidor. Configura `VAPID_SUBJECT` con un correo de contacto administrativo usando el prefijo `mailto:`. [Estándar VAPID](https://www.rfc-editor.org/rfc/rfc8292)

Ambas claves son necesarias. Sin ellas el frontend ofrece solo avisos locales
con la app abierta. Tras cambiarlas, recrea backend/scheduler y desactiva/activa
el dispositivo desde Preferencias para renovar su suscripcion. No las pegues en
el `.env` del frontend. Consulta la [revision manual de notificaciones del
checkpoint 9](checkpoint-9-notificaciones.md#revision-manual).

El control de cuenta afecta a todos los dispositivos; Desactivar en este
dispositivo elimina solo la suscripcion de este navegador. La antelacion se toma
de cada tratamiento confirmado, no de una preferencia global. Los avisos caducan
a los 30 minutos despues de la toma; no se reproducen varios dias de avisos antiguos.
Logout revoca la sesion y sus suscripciones vinculadas en el servidor e intenta
cancelar tambien la suscripcion nativa del dispositivo. Otras sesiones permanecen;
un envio ya en vuelo no se puede retirar. No cambies pautas medicas para comprobar
notificaciones.

### Probar Aviso Y Permisos Del Navegador

- Con permiso Pendientes, Probar aviso solicita permiso tras el click y muestra
  una prueba si lo concedes. No activa recordatorios de cuenta ni suscripciones.
- Con permiso Bloqueadas, la app no puede saltarse la decision del navegador:
  abre los permisos del sitio (junto a la direccion), cambia Notificaciones a
  Permitir y vuelve a la app. El estado se refresca sin recargar.
- En este PC `http://localhost:8080/preferencias` es valido. Una IP por HTTP desde
  otro dispositivo no equivale a localhost; usa el HTTPS privado Tailscale.
- Si aparece enviado al navegador pero no ves el aviso, revisa notificaciones
  del navegador en Windows y No molestar. La aceptacion de la API no confirma
  que el sistema operativo lo haya mostrado.

Actualizar ahora solo aparece cuando hay un service worker nuevo esperando
activacion. No ver ese boton no impide probar avisos ni demuestra un fallo.
Tras actualizar Docker, recarga la pagina para que el navegador compruebe el
worker. Si aparece el aviso, confirma Actualizar ahora. Si sigues viendo la
version anterior, guarda cualquier formulario abierto, cierra todas las ventanas
y pestanas de la app y abre de nuevo la misma URL. No borres datos del sitio,
IndexedDB ni la cuenta para solucionar el permiso o actualizar.

## 5. Arrancar La Aplicacion

```powershell
docker compose up -d --build
docker compose ps
```

Los servicios esperados son `postgres`, `backend`, `mcp`, `scheduler` y `frontend`. Comprueba el backend:

```powershell
Invoke-RestMethod http://localhost:8001/api/health
```

Debe devolver `status = ok`. La PWA integrada queda en:

```text
http://localhost:8080
```

Consulta logs con:

```powershell
docker compose logs -f backend
docker compose logs -f scheduler
```

## 6. Crear El Primer Administrador

```powershell
docker compose exec backend python -m app.cli create-admin --email admin@tu-dominio.es --display-name "Administrador" --timezone Europe/Madrid
```

Introduce la contrasena cuando se solicite y guarda los codigos de recuperacion
fuera del PC. Desde el checkpoint 10, el administrador no puede elegir una clave
ajena: solo iniciar recuperacion por correo al titular, confirmando su propia
clave. Sin SMTP no existe una clave maestra alternativa. Ver [seguridad](security.md).

El registro normal puede activarse o desactivarse con `REGISTRATION_ENABLED`. Dentro de la tailnet se recomienda desactivarlo despues de crear las cuentas necesarias.

### Actualizar Cuentas Y Privacidad - Checkpoint 10

Desde la raiz:

```text
docker compose up -d --build backend frontend mcp scheduler
docker compose ps
docker compose exec backend alembic current
```

La revision esperada es `20261019_0006`. Conserva datos clinicos y suscripciones
anteriores, pero los accesos viejos sin sid requieren login nuevo y los avisos del
dispositivo requieren reactivacion explicita. Abre siempre
[localhost:8080](http://localhost:8080); 127.0.0.1 es otro origen/cookie y solo debe
usarse si lo incluyes expresamente en FRONTEND_ORIGIN.

No hay variables nuevas obligatorias. JWT_SECRET debe ser privado y de al menos
32 caracteres; COOKIE_SECURE=false solo para loopback. Tailscale requiere origen
HTTPS exacto y COOKIE_SECURE=true. No se modifican tus .env privados.

En Preferencias, generar codigos nuevos exige clave actual. Eliminar cuenta
exige clave y ELIMINAR; no es lo mismo que registrar una solicitud. Pruebalo solo
con una cuenta desechable: el borrado es irreversible en la base activa, no borra
dumps/backups ni equipos offline. [Pasos manuales completos](checkpoint-10-usuarios-privacidad.md#revision-manual)
y [politica de privacidad](privacy.md).

## 7. Operar La Aplicacion Con Docker

Ejecuta todos los comandos desde la raiz del proyecto, donde se encuentran `docker-compose.yml` y `.env`.

### Levantar La Aplicacion

En la primera ejecucion, despues de actualizar el repositorio o cuando cambien el codigo o las dependencias:

```powershell
docker compose --env-file .env up -d --build
```

Para volver a levantar los contenedores existentes sin reconstruir las imagenes:

```powershell
docker compose --env-file .env up -d
```

La aplicacion queda disponible en [http://localhost:8080](http://localhost:8080).

### Detener La Aplicacion

Detener temporalmente los contenedores, conservandolos para iniciarlos despues:

```powershell
docker compose --env-file .env stop
```

Detener y retirar los contenedores y la red, conservando los datos de PostgreSQL:

```powershell
docker compose --env-file .env down
```

### Reiniciar La Aplicacion

Reiniciar todos los servicios sin reconstruir las imagenes:

```powershell
docker compose --env-file .env restart
```

Reiniciar solamente backend y frontend:

```powershell
docker compose --env-file .env restart backend frontend
```

Aplicar cambios de codigo solo a los servicios de la aplicacion, manteniendo PostgreSQL:

```powershell
docker compose --env-file .env up -d --build backend frontend mcp scheduler
```

PostgreSQL no necesita reiniciarse para desplegar cambios de la aplicacion. El backend ejecuta las migraciones Alembic al arrancar.

### Estado Y Logs

```powershell
docker compose --env-file .env ps
docker compose --env-file .env logs -f
docker compose --env-file .env logs -f backend
docker compose --env-file .env logs -f frontend
```

Pulsa `Ctrl+C` para salir de la vista de logs; esto no detiene los contenedores.

### Docker Desktop

Abre `Containers`, despliega `app-medica` y utiliza `Start`, `Stop` o `Restart` sobre el conjunto o sobre un servicio concreto. `Restart` no incorpora cambios de codigo: para ello utiliza el comando `up -d --build`.

### Adminer

Adminer no se inicia con el perfil normal. Para consultar PostgreSQL:

```powershell
docker compose --env-file .env --profile tools up -d adminer
```

Abre [http://localhost:8081](http://localhost:8081). Para detenerlo:

```powershell
docker compose --env-file .env --profile tools stop adminer
```

No ejecutes `docker compose down -v` salvo que quieras borrar definitivamente el volumen y todos los datos de PostgreSQL.

## 8. Consultar PostgreSQL

Adminer es una herramienta opcional y solo se publica en el propio PC. Arrancala con:

```powershell
docker compose --env-file .env --profile tools up -d adminer
```

Abre [http://localhost:8081](http://localhost:8081) y usa:

```text
Sistema: PostgreSQL
Servidor: postgres
Usuario: app_medica
Contrasena: el valor POSTGRES_PASSWORD de .env
Base de datos: app_medica
```

Consultas de comprobacion, sin mostrar hashes ni tokens:

```sql
SELECT id, email, display_name, role, is_active, created_at
FROM users ORDER BY created_at DESC;

SELECT id, user_id, medicine_name, status, start_date, end_date
FROM treatments ORDER BY created_at DESC;

SELECT id, treatment_id, scheduled_at, status
FROM doses ORDER BY scheduled_at DESC LIMIT 100;
```

Tambien puedes abrir una consola sin Adminer:

```powershell
docker compose --env-file .env exec postgres psql -U app_medica -d app_medica
```

No edites manualmente pautas o dosis en produccion. Adminer queda fuera del arranque normal y se detiene con `docker compose --env-file .env --profile tools stop adminer`.

## 9. Acceso Privado Con Tailscale

1. Instala Tailscale en el servidor y en cada dispositivo autorizado. Con la app en marcha, ejecuta lo siguiente en el servidor. Si cambiaste `APP_PORT`, usa ese puerto.

   ```sh
   tailscale serve --bg 8080
   tailscale serve status
   ```

2. Copia la dirección HTTPS que muestra Tailscale a `FRONTEND_ORIGIN` en el `.env` del servidor. Usa solo el origen, sin una ruta al final. Configura `COOKIE_SECURE=true`.

3. Aplica los cambios con `docker compose --env-file .env up -d` y abre esa dirección desde un dispositivo autorizado. La app seguirá pidiendo su propio usuario y contraseña.

Tailscale Serve conecta a los dispositivos de tu red privada con el puerto de la PWA. Mantén PostgreSQL, FastAPI, MCP y Ollama accesibles solo desde el entorno privado del servidor. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)

## 10. Instalar Y Actualizar La PWA

- En escritorio, abre Preferencias y pulsa `Instalar App Medica` cuando el navegador lo permita.
- En Android, usa la opcion de instalar del navegador.
- En iOS/iPadOS, usa `Compartir > Anadir a pantalla de inicio`; Web Push depende de la version del sistema y de que la PWA este instalada.
- Cuando haya un service worker nuevo, la app mostrara `Hay una nueva version disponible`; pulsa `Actualizar ahora`.

Solo el shell, los assets y un resumen cifrado de agenda se conservan offline. CIMA, OCR y chat requieren conexion con el PC.

El [informe del checkpoint 5](checkpoint-5-pwa.md) detalla caducidad, migracion
offline, conflictos, limites y pruebas Android/iOS pendientes. Primero abre
online las paginas cuya agenda quieras tener disponible. Al reconectar, los
cambios manuales se sincronizan con version e idempotencia; `409` exige revision.
Descartar un cambio local no modifica la toma guardada en el servidor. Cerrar
sesion elimina los cambios locales pendientes y pide confirmacion si los hay.

Para actualizar esta fase desde la raiz, conservando PostgreSQL:

```powershell
docker compose up -d --build --no-deps backend frontend
```

Despues pulsa **Actualizar ahora** cuando aparezca. No uses `down -v` ni borres
IndexedDB para actualizar: perderias datos o acciones pendientes. No hacen falta
nuevas claves, variables de entorno o migraciones para este checkpoint.

## 11. Probar El Flujo Completo

1. Registra o inicia sesion con un correo electronico y un nombre visible independiente.
2. Solicita una recuperacion de contrasena y comprueba que llega un codigo de seis cifras al correo configurado.
3. En Medicamentos, busca `ibuprofeno` y abre un resultado CIMA.
4. Comprueba los enlaces oficiales de prospecto y ficha tecnica disponibles.
5. En Recetas, usa camara, imagen, PDF o `Introducir manualmente`.
6. Corrige el borrador, completa nombre/dosis y marca la casilla de revision de
   los cinco campos antes de confirmar. Los campos no indicados quedan vacios.
7. Pulsa `Crear tratamiento`, completa fechas/horas y busca CIMA. Elige la
   coincidencia correcta o acepta no vincular si procede, y confirma la pauta
   final. OCR no crea horarios ni activa recordatorios automaticamente.
8. Revisa Hoy, Calendario y Proximas tomas.
9. Marca una dosis como tomada, omitida y de nuevo pendiente.
10. En Preferencias, activa Web Push mediante una accion explicita.
11. En Asistente, pregunta por la proxima toma y comprueba la fuente `Calendario`.
12. Consulta un medicamento y comprueba que la respuesta incluye una fuente CIMA/AEMPS.
13. Desconecta temporalmente la red, cambia una dosis y vuelve a conectar para probar la cola idempotente.

Los avisos push son genericos y nunca incluyen medicamento, dosis, usuario ni identificadores medicos.

Para revisar el [checkpoint 6](checkpoint-6-recetas-ocr.md), reconstruye backend
y frontend y acepta la actualizacion de la PWA:

```powershell
docker compose up -d --build --no-deps backend frontend
```

El backend aplica Alembic `20261012_0004` (indice de borradores) al arrancar.
No necesitas nuevos valores en `.env`. Los borradores no confirmados caducan a
las 24 horas y se limpian periodicamente; usa datos ficticios en las pruebas.
Fotos sin EXIF pueden procesarse con Giro del documento. PDF permite hasta
cinco paginas sin truncar; divide los mas largos. HEIC no esta soportado.
No uses `down -v` ni elimines datos personales para verificar esta fase.

### Si No Se Abre La Camara

`http://localhost:8080` en el mismo PC es un contexto admitido para la camara;
no necesita un certificado HTTPS adicional. Desde un movil, `localhost` apunta
al propio movil: usa la URL privada HTTPS de Tailscale para acceder al PC.

La captura inicial mostraba un mensaje generico. Ahora el error se queda en
el control de camara, explica el problema sin mostrar codigos tecnicos y no borra un
borrador ya abierto. La imagen por si sola no permite saber el error del driver.

1. Acepta **Actualizar ahora** para cargar la ultima PWA; no borres sus datos.
2. En los permisos del sitio del navegador, permite Camara para el origen que
   estes usando (`localhost` y `127.0.0.1` tienen permisos independientes).
3. En Windows, abre Configuracion > Privacidad y seguridad > Camara. Comprueba
   el acceso a la camara y de las aplicaciones de escritorio, incluido tu
   navegador. Si una politica de empresa lo bloquea, consulta al administrador;
   la app no debe saltarse ese bloqueo.
4. Cierra Teams, Zoom, otras pestanas o aplicaciones que usen la camara; revisa
   tambien el obturador/interruptor fisico y la camara seleccionada en el navegador.
5. Pulsa de nuevo **Usar camara**. El aviso distingue permiso bloqueado, ausencia
   de camara y problema al abrirla (puede ser ocupacion, sistema o hardware).
   No se garantiza la causa exacta solo con ese mensaje. No se solicita microfono.
6. Si sigue fallando, usa **Subir foto o PDF** o **Introducir manualmente** y
   comunica el texto del aviso. No hace falta enviar una receta personal.

Solo una restriccion incompatible (`OverconstrainedError`) provoca un segundo
intento con video generico; un permiso denegado no se reintenta automaticamente.
Las pruebas usan una camara sintetica, no certifican el hardware de cada PC.

Referencias: [getUserMedia y localhost (MDN)](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia),
[permisos de camara de Windows (Microsoft)](https://support.microsoft.com/en-us/windows/privacy/windows-camera-microphone-and-privacy).

### Revisar CIMA/AEMPS

Para revisar el [checkpoint 7 CIMA/AEMPS](checkpoint-7-cima-aemps.md), reconstruye
backend/frontend/MCP y acepta la actualizacion PWA; no hay nuevas variables ni
migraciones:

```powershell
docker compose up -d --build --no-deps backend frontend mcp
```

En Medicamentos, busca, filtra, abre detalle/documentos y prueba los iconos de
actualizar. Estos envian `actualizar=true` para evitar la cache de catalogo
(busqueda 60 s/detalle 5 min). Limpiar elimina resultados y detalle. El texto de
documentos usado por MCP tiene cache separada de 24 h; abre el enlace AEMPS para
su version publicada. Una consulta demasiado amplia pide concretarla, no trunca
resultados. Los documentos PDF de mas de 80 paginas no se resumen parcialmente.

### Revisar Tratamientos Y Calendario

El [checkpoint 8](checkpoint-8-calendario.md) tiene el recorrido manual de
pausa/reactivacion, estados de dosis, cambio horario y dos dispositivos. Desde
la raiz, tanto PowerShell como CMD:

```powershell
docker compose up -d --build backend frontend mcp scheduler
docker compose ps
```

Abre [Hoy](http://localhost:8080/hoy) y acepta Actualizar ahora. No hay variables
nuevas, claves ni migracion SQL. El volumen PostgreSQL se conserva; no uses `down -v`.
La pauta tiene zona propia editable; las vistas muestran la zona de la cuenta,
no la del telefono si es distinta. Las horas fijas inexistentes o repetidas por
DST requieren revision y no se guardan desplazadas. No se corrigen historicos
automaticamente. Valida con datos de prueba antes de registrar pautas reales.

## 12. Desarrollo Sin El Frontend Dockerizado

Con `.env` configurado, arranca PostgreSQL:

```powershell
docker compose up -d postgres
```

Backend:

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
```

Actualiza `backend/.env` con la misma contrasena PostgreSQL y ejecuta:

```powershell
python -m dotenv -f .env run -- python -m app.operations migrate
uvicorn app.main:app --reload --env-file .env --port 8001 --no-access-log
```

La CLI de migracion recibe variables del entorno; dotenv carga explicitamente
backend/.env en ejecucion nativa. Docker ya las inyecta y no usa ese prefijo.
No uses dotenv list ni publiques valores para diagnosticar la conexion.

Frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Abre `http://localhost:5173`. Vite redirige `/api` a `http://localhost:8001`.

Para OCR nativo en Windows instala Tesseract y el idioma espanol. Si no esta en `PATH`, define `TESSERACT_CMD` y `TESSDATA_DIR` en `backend/.env`. Docker ya instala `tesseract-ocr-spa`.

Los modelos `*.traineddata` son dependencias locales, no codigo del repositorio.
El duplicado `backend/backend/tessdata/spa.traineddata` deja de estar trackeado,
pero se conserva en el disco de trabajo. No es necesario para el contenedor.
En Windows, `TESSDATA_DIR` debe apuntar a la carpeta real que contiene el modelo
espanol; verifica la instalacion con `tesseract --list-langs` y comprueba `spa`.
No copies el modelo a una segunda carpeta `backend/backend`.

`.gitattributes` fija LF para texto y CRLF para `.bat`/`.cmd`; no es necesario
cambiar `core.autocrlf` global. Los acentos no se modifican al normalizar finales
de linea. `.env`, entornos virtuales y temporales de auditoria no se versionan.

## 13. Tests Y Build

Backend desde PowerShell:

```powershell
cd backend
.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:DATABASE_URL = ''
$env:PYTHONDONTWRITEBYTECODE = '1'
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m compileall app alembic
```

Backend desde el simbolo del sistema (`cmd.exe`):

```bat
cd backend
.venv\Scripts\python.exe -m pip install -r requirements-test.txt
set "DATABASE_URL="
set "PYTHONDONTWRITEBYTECODE=1"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m compileall app alembic
```

No mezcles `$env:NOMBRE=...` de PowerShell con `cmd.exe`; CMD lo interpreta como
una ruta y muestra "la sintaxis de la etiqueta del volumen no es correcta".

Frontend:

```powershell
cd frontend
npm test
npm run build
npm audit
```

Docker:

```powershell
docker compose --env-file .env config -q
docker compose ps
```

Verificacion completa de checkpoint 12, desde la raiz. No usa los servicios ni
el PostgreSQL habituales; no cambia `.env` y limpia su propio proyecto temporal:

```powershell
py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest
```

Requiere Docker Desktop, Node, `npm ci` en frontend, Microsoft Edge y Ollama con
el modelo indicado instalado. Ajusta la version de Python/modelo si procede.
El runner construye las imagenes y el frontend, ejecuta PostgreSQL real, OCR,
migraciones, tests frontend y E2E escritorio/movil. Muestra ruta temporal de
informes y URL de pruebas. No ejecutes pytest SQL ni Playwright contra la app de
uso diario. `DATABASE_URL` debe estar ausente en pytest; la opcion completa exige
TEST_DATABASE_URL desechable, RUN_REAL_OCR=1 y RUN_MIGRATION_TESTS=1 automaticamente.

Para una pasada sin los casos E2E de CIMA vivo/modelo local:

```text
py -3.12 scripts/verify.py --profile core --ollama-model lfm2.5-thinking:latest
```

No equivale al perfil completo ni garantiza ejecucion sin red. No se omiten tests
silenciosamente. Consulta [matriz, limpieza segura y diagnostico](testing.md).
La app de [localhost:8080](http://localhost:8080) puede seguir abierta mientras
se ejecuta; su volumen y sus usuarios no son fixtures de prueba.

### Asistente Basado En Evidencias - Checkpoint 11

La opcion A fue aprobada el 2026-10-20. Actualiza los servicios y acepta la nueva
version PWA; no hay migraciones nuevas ni variables obligatorias:

```text
docker compose up -d --build backend frontend mcp scheduler
docker compose ps
```

Mantén tus env privados actuales. OLLAMA_BASE_URL debe ser localhost, el host de
Docker o una IP privada del PC; no URL cloud ni credenciales en la URL.
OLLAMA_MODEL debe coincidir con un modelo instalado (`ollama list`). La instalacion
actual usa lfm2.5-thinking:latest, probado sin cambiarla; qwen3:8b sigue como ejemplo,
no descarga obligatoria. Nuevos modelos requieren repetir evaluaciones.
Para evidencia oficial del asistente, CIMA_BASE_URL debe seguir en
https://cima.aemps.es/cima/rest; no acepta un proxy alternativo como fuente AEMPS.

Abre [Asistente](http://localhost:8080/asistente), pregunta por tu proxima toma y
compara nombre/hora/dosis con Calendario. Debe mostrar la etiqueta de pauta
confirmada, no una pauta calculada por el modelo. Para CIMA, pregunta por un
registro concreto y un tema del prospecto: vera un fragmento/enlace o indicara
que no puede confirmarlo. No decide si debes tomar, omitir o combinar medicacion.

Prueba borrar durante una consulta y cambiar de pagina; no debe reaparecer el chat
borrado ni quedar bloqueada la navegacion. Cada pregunta es independiente: incluye
nombre/registro aunque lo mencionaras antes. El modelo actual puede tardar mas de
un minuto; hay un limite global de tres minutos y seis consultas por minuto.
Instrucciones completas y resultados: [checkpoint 11](checkpoint-11-asistente-auditoria.md).

## 14. Migraciones Y Copias De Seguridad

Desde CP13 usa el arranque operativo para crear/actualizar esquema; no uses
stamp head ni create_all. Estado de Alembic:

```powershell
docker compose exec backend alembic current
docker compose exec backend python -m app.operations migrate
```

Backup binario, en una carpeta privada existente fuera del repositorio:

```powershell
py -3.12 scripts/database.py backup --file "C:/Backups/AppMedica/2026-10-21.dump" --acknowledge-sensitive-data
```

Verifica una copia propia/de confianza en una base nueva generada y borrada
automaticamente al finalizar, nunca sobre la base activa:

```powershell
py -3.12 scripts/database.py restore-check --file "C:/Backups/AppMedica/2026-10-21.dump" --acknowledge-sensitive-data --trusted-backup
```

El helper no cifra: usa almacenamiento cifrado/restringido y otra copia protegida.
No redirijas dumps binarios con > ni Get-Content en PowerShell. No hay promocion
automatica ni revocacion masiva. Lee [operacion y recuperacion](operacion-y-recuperacion.md)
para recuperar servicio, headers HTTPS, secretos y limites. Validacion CP13:
[pasos exactos](checkpoint-13-operacion.md#revision-manual).

## 15. Parar Sin Borrar Datos

Parar sin borrar PostgreSQL:

```powershell
docker compose --env-file .env stop
```

`down` tambien retira los contenedores y la red de este proyecto, no el volumen
nombrado si no se pide expresamente. Para operacion normal usa stop/up. No uses
`down -v`, prune global ni borres volumenes para solucionar un error de arranque.
