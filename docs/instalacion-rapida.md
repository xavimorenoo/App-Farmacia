# Instalar y usar App Farmacia

## Si ya tienes una dirección

Para usar una instancia existente basta con el navegador. Abre la URL que te haya facilitado el administrador e inicia sesión.

- **Ordenador.** En **Preferencias**, elige **Instalar App Médica** si tu navegador ofrece la opción.
- **Android.** Abre el menú del navegador y elige la opción de instalar.
- **iPhone o iPad.** Abre la app en Safari y toca **Compartir** → **Añadir a pantalla de inicio**.

## Si quieres alojar tu propia instancia

Necesitas Docker con Compose v2 en el equipo que va a almacenar los datos. Puede ser un servidor propio o un ordenador que dejes encendido mientras quieras acceder a la app.

1. Descarga **Source code (zip)** de la última versión. Descomprímelo y abre una terminal en la carpeta de `docker-compose.yml`. [Descargar la última versión](https://github.com/xavimorenoo/App-Farmacia/releases/latest)

2. Copia `.env.example` a `.env`. Genera dos valores distintos con este comando.

   ```sh
   docker run --rm --network none python:3.13-slim python -c "import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(32))"
   ```

   Guarda el primer valor en `POSTGRES_PASSWORD` y el segundo en `JWT_SECRET`. Mantén `.env` en privado y consérvalo al actualizar. Para una instancia personal, puedes cerrar el registro con `REGISTRATION_ENABLED=false`.

3. Arranca la app y crea la primera cuenta de administrador. Sustituye `tu-correo@example.com` por tu dirección.

   ```sh
   docker compose --env-file .env build --pull postgres backend frontend
   docker compose --env-file .env up -d --wait --wait-timeout 240 postgres backend mcp frontend scheduler
   docker compose --env-file .env exec backend python -m app.cli create-admin --email tu-correo@example.com --display-name "Administrador"
   ```

   Define la contraseña cuando se te pida y guarda en privado los códigos de recuperación. En el equipo donde ejecutas Docker, entra en [localhost:8080](http://localhost:8080).

Para acceder desde un móvil u otro equipo, usa una dirección HTTPS privada que apunte a tu instancia. En la configuración base, el puerto de la app solo escucha en el propio servidor. [Ejemplo con Tailscale Serve](instalacion-y-pruebas.md#9-acceso-privado-con-tailscale)

La instalación básica funciona sin configurar el correo de recuperación, el asistente Ollama ni Web Push. Puedes consultar la agenda ya abierta y marcar tomas sin conexión. Los cambios se sincronizan al reconectar. El OCR y CIMA necesitan conexión con tu instancia.

Para apagar la app y conservar los datos, ejecuta `docker compose --env-file .env stop`. Antes de actualizar, consulta la [guía de copias de seguridad y restauración](operacion-y-recuperacion.md).
