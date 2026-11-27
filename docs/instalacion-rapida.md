# Instalar App Farmacia

App Farmacia guarda tus datos en el PostgreSQL de tu propia instalación.
Necesitas un equipo con Docker y Docker Compose v2. Para que el móvil pueda
sincronizar mientras estás fuera de casa, ese equipo debe seguir encendido y
ser accesible de forma privada.

## 1. Descargar y preparar

Descarga el ZIP de código fuente de
[GitHub Releases](https://github.com/xavimorenoo/App-Farmacia/releases),
descomprímelo y abre una terminal en la carpeta que contiene
`docker-compose.yml`.

Copia `.env.example` a `.env` si es una instalación nueva. Genera dos
valores independientes en tu terminal con Docker.

```sh
docker run --rm --network none python:3.13-slim python -c "import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(32))"
```

En `.env`, pon el primero en `POSTGRES_PASSWORD` y el segundo en
`JWT_SECRET`. Guarda ambos en privado. Mantén el mismo archivo al actualizar.

## 2. Arrancar y crear el administrador

```sh
docker compose --env-file .env build --pull postgres backend frontend
docker compose --env-file .env up -d --wait --wait-timeout 240 postgres backend mcp frontend scheduler
docker compose --env-file .env exec backend python -m app.cli create-admin --email tu-correo@example.com --display-name "Administrador"
```

Sustituye el correo de ejemplo por el tuyo. La aplicación pide una contraseña
de forma interactiva. Guarda fuera del repositorio los códigos de recuperación
que te muestra. En ese equipo, abre [localhost:8080](http://localhost:8080)
e inicia sesión. Si solo vas a usar tu cuenta, configura
`REGISTRATION_ENABLED=false` en `.env` y vuelve a ejecutar el comando
`up` para aplicar el cambio.

## 3. Instalar desde el navegador

- **En el equipo donde se ejecuta Docker**, abre Preferencias y elige
  **Instalar App Medica**, si el navegador ofrece esa opción.
- **En otro equipo o en el móvil**, entra por HTTPS mediante una red privada.
  Sigue la [configuración de acceso remoto](instalacion-y-pruebas.md#9-acceso-privado-con-tailscale)
  para configurar el origen y las cookies. En Android, usa la opción de instalar
  del navegador. En iPhone o iPad, en Safari, elige **Compartir** y después
  **Añadir a pantalla de inicio**.

La agenda ya abierta puede consultarse sin conexión y los cambios de tomas
se sincronizan cuando vuelve. La consulta CIMA y el OCR necesitan conexión a
tu instancia.

## Funciones opcionales

- **Ollama** habilita el asistente local. [Configurar Ollama](instalacion-y-pruebas.md#3-instalar-ollama)
- **SMTP** habilita la recuperación por correo. Los códigos de emergencia
  funcionan sin SMTP. [Configurar el correo](instalacion-y-pruebas.md#configurar-recuperacion-por-correo)
- **Web Push** habilita los avisos del navegador tras generar claves VAPID y
  activar los permisos. [Configurar avisos](instalacion-y-pruebas.md#4-generar-vapid)

Para parar la app conservando los datos, ejecuta
`docker compose --env-file .env stop`. Antes de actualizar, sigue la
[guía de copias de seguridad y restauración](operacion-y-recuperacion.md).
