# App Medica

PWA privada para organizar tratamientos y tomas, consultar informacion oficial de CIMA/AEMPS, revisar recetas mediante OCR local y conversar con un asistente Ollama de solo lectura.

> App Medica no diagnostica, prescribe ni modifica pautas. Sigue siempre la pauta indicada por tu medico o farmaceutico.

Para montar tu propia instancia, sigue la [guía rápida de instalación](docs/instalacion-rapida.md).

## Estado actual

Consulta las [versiones de App Farmacia en GitHub](https://github.com/xavimorenoo/App-Farmacia/releases).
Los procedimientos de [pruebas](docs/testing.md) y
[operación y recuperación](docs/operacion-y-recuperacion.md) explican cómo
comprobar tu instalación, el acceso HTTPS, los avisos y las copias de seguridad.

## Funcionalidad

- Registro e inicio de sesion por correo, refresh rotatorio y recuperacion por email o codigos de emergencia.
- Datos medicos aislados por usuario en PostgreSQL.
- Busqueda y detalle de medicamentos desde CIMA/AEMPS, incluidos prospecto y ficha tecnica cuando existen.
- Recetas por camara, imagen, PDF o entrada manual, con OCR Tesseract en espanol y revision obligatoria.
- Tratamientos estructurados, generacion de dosis, pantalla Hoy, calendario y proximas tomas.
- PWA instalable para escritorio y movil, con shell offline y cola cifrada de cambios tomada/omitida.
- Web Push generico, sin medicamento, dosis ni identificadores en el aviso.
- Asistente local Ollama con MCP de solo lectura y respuestas construidas a partir de evidencias, sin interpretacion clinica generada.

## Arquitectura local

```text
Navegador / PWA
      |
      | HTTPS privado con Tailscale Serve (o localhost)
      v
Nginx :8080  --->  FastAPI :8001  ---> PostgreSQL
                         |  \-----> CIMA/AEMPS
                         |  \-----> Ollama nativo en Windows
                         \--------> MCP interno :8002

Scheduler independiente ---> PostgreSQL ---> Web Push generico
```

El despliegue Docker normal usa PostgreSQL. Los repositorios in-memory deben
reservarse para tests. La vertical de tratamientos usa dominio sin frameworks,
casos de uso sobre puertos separados y un Unit of Work con adaptadores in-memory
y SQLAlchemy async. Otras areas conservan sus propios adaptadores; no se presenta
todo el backend como una unica vertical de Clean Architecture.

## Inicio rapido

Este bloque es para el PC local con el proyecto Compose `app-medica`, no para un
servidor que convive con otras apps. El Compose base publica tambien FastAPI y
PostgreSQL en loopback. En servidor usa proyecto/puerto propios, override que
retire esas publicaciones y env privado generado alli, nunca copiado del PC.

1. Instala Git y Docker Desktop en modo Linux containers.
2. En una instalacion nueva, copia `.env.example` como `.env` y sustituye
   `POSTGRES_PASSWORD` y `JWT_SECRET` por valores aleatorios privados. No
   sobrescribas un `.env` existente ni lo publiques. SMTP es necesario solo
   para recuperacion por correo; sin el siguen disponibles codigos de emergencia.
3. Construye en secuencia y arranca. El backend aplica migraciones antes de servir:

```powershell
docker compose --env-file .env build backend
docker compose --env-file .env build frontend
docker compose --env-file .env up -d --wait --wait-timeout 240 postgres backend mcp frontend scheduler
```

4. Crea el primer administrador una sola vez. La contrasena se pide de forma
   interactiva; guarda los codigos de recuperacion fuera del repositorio:

```powershell
$AdminEmail = Read-Host 'Correo del administrador'
docker compose --env-file .env exec backend python -m app.cli create-admin --email $AdminEmail --display-name "Administrador"
```

5. Abre [http://localhost:8080](http://localhost:8080). Comprueba estado y esquema:

```powershell
docker compose --env-file .env ps
docker compose --env-file .env exec backend alembic current
Invoke-RestMethod http://localhost:8080/health/ready
```

La revision esperada es `20261019_0006`. Para parar conservando datos:
`docker compose --env-file .env stop`. No uses `down -v` ni limpieza global.

Ollama solo es necesario para el asistente: `OLLAMA_MODEL` debe corresponder a
un modelo instalado y validado para el hardware, no descargar 8B automaticamente.
Web Push requiere claves VAPID y permisos; sin ellas no hay avisos en segundo plano.
Configura ambos con la guia; nunca guardes claves privadas en `VITE_*`.

La guia completa, incluidos Tailscale, OCR, backups y pruebas, esta en [docs/instalacion-y-pruebas.md](docs/instalacion-y-pruebas.md).

## Desarrollo y pruebas

Suite completa, desde la raiz con Docker Desktop, Edge, Node y Ollama arrancados:

```text
py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest
```

Usa un modelo instalado; no modifica los env privados. Crea y limpia su propio
proyecto Docker/PostgreSQL temporal. Instala primero `npm ci` en frontend.
`--profile core` excluye explicitamente los E2E CIMA vivo/LLM; no es equivalente
a la verificacion completa. Los E2E directos contra la app habitual se bloquean.
Consulta [requisitos, informes y limites](docs/testing.md).

Tests portables y servidor de desarrollo:

```bat
cd backend
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-test.txt
set "DATABASE_URL="
pytest -q
```

```powershell
cd frontend
npm ci
npm test
npm run build
npm run dev
```

La [política de contribuciones](CONTRIBUTING.md) describe el flujo por
invitación previsto para la versión pública. La [Licencia X-04](LICENSE)
establece los permisos de uso y distribución. Los avisos de dependencias y
recursos incorporados están en [licencias de terceros](docs/licencias-terceros.md).

El `set` del bloque backend es para CMD; en PowerShell usa
`Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue`. Estas pruebas
portables pueden omitir integraciones; no sustituyen el ejecutor completo.

- API local: `http://localhost:8001`
- Frontend Vite: `http://localhost:5173`
- Aplicacion integrada: `http://localhost:8080`

## Documentacion Operativa

- [Instalacion local y pruebas manuales](docs/instalacion-y-pruebas.md)
- [Arquitectura](docs/arquitectura.md)
- [Modelo de datos y migraciones](docs/modelo-datos.md)
- [Recetas, revision y retencion](docs/persistencia-recetas.md)
- [Testing aislado, matriz y limites: checkpoint 12](docs/testing.md)
- [CI y controles de calidad](docs/ci.md)
- [Operacion, backups, restauracion y rotacion](docs/operacion-y-recuperacion.md)
- [Seguridad de cuentas](docs/security.md)
- [Privacidad, borrado y retencion](docs/privacy.md)
- [Contrato del asistente local](SPEC.md)

## Historial Y Decisiones

[Roadmap y aprobaciones](docs/roadmap.md), [cierre del plan](docs/checkpoint-14-ci.md)
y decisiones tecnicas en `docs/adr/`. Los informes `docs/checkpoint-*.md`, auditorias
y material visual de `docs/assets/checkpoint-4/` conservan evidencias historicas:
no son requisitos de instalacion ni se incluyen en las imagenes de runtime.
Las menciones antiguas a fases pendientes o "sin push" describen su fecha original;
el estado vigente de publicacion es el de la seccion Estado Actual.

No se incluyen claves, credenciales, imagenes de recetas ni historiales de chat en el repositorio.
