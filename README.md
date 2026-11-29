# App Farmacia

**Español** · [English](README.en.md)

App Farmacia es una aplicación web progresiva (PWA) para organizar tratamientos y tomas, revisar recetas y consultar información oficial de medicamentos. Puedes instalarla en el navegador del móvil o del ordenador y alojar tus datos en tu propio equipo o servidor.

[Guía de instalación](docs/instalacion-rapida.md) · [Descargar la última versión](https://github.com/xavimorenoo/App-Farmacia/releases/latest)

![Pantalla Hoy en escritorio, con la próxima toma, el resumen del día y los tratamientos activos](docs/assets/checkpoint-4/implementation/hoy-1440-viewport.png)

*Pantalla Hoy con datos ficticios.*

<details>
<summary>Ver una captura del escáner de recetas en móvil</summary>

<img src="docs/assets/checkpoint-4/implementation/recetas-ocr-390-viewport.png" width="320" alt="Pantalla de recetas en móvil, con opciones de cámara, archivo y entrada manual y un borrador ficticio pendiente de revisión">

*Ejemplo ficticio de revisión de OCR.*

</details>

## Funcionalidades

| Área | Qué puedes hacer |
| --- | --- |
| **Tratamientos** | Añade una pauta confirmada, con horarios y fechas. Puedes ajustar, pausar o finalizar el tratamiento y gestionar las tomas futuras. |
| **Agenda y calendario** | Consulta qué toca hoy, revisa próximas tomas y marca cada dosis como tomada u omitida. |
| **Recetas y OCR** | Usa la cámara, sube una imagen o PDF, o introduce los datos a mano. El OCR en español prepara un borrador que revisas antes de guardarlo. |
| **Medicamentos** | Busca en el catálogo oficial de CIMA/AEMPS. Abre el prospecto y la ficha técnica cuando estén disponibles. |
| **PWA y sincronización** | Instala la app desde el navegador. Consulta la agenda que ya hayas abierto y marca tomas sin conexión. Los cambios se sincronizan al reconectar. |
| **Cuentas** | Accede con correo y contraseña. Cada cuenta tiene sus propios datos. Los códigos de emergencia permiten recuperar el acceso y el correo de recuperación es opcional. |
| **Recordatorios** | Configura la antelación por tratamiento. Con Web Push habilitado, el navegador puede recibir avisos en segundo plano con un mensaje genérico. |
| **Asistente opcional** | Con un modelo local de Ollama, consulta tus tomas y fuentes oficiales. El asistente accede en modo de solo lectura y muestra las fuentes de la respuesta. |

> La app ayuda a seguir una pauta confirmada. Las decisiones sobre diagnóstico, prescripción y cambios de tratamiento corresponden a tu profesional sanitario.

## Instalación y uso

Si ya tienes acceso a una instancia, abre la dirección que te haya dado su administrador y añade la PWA desde el navegador. Si quieres montar la tuya, puedes arrancarla con Docker Compose y crear tu primera cuenta de administración. [Guía corta](docs/instalacion-rapida.md)

## Stack técnico

| Capa | Tecnologías y responsabilidades |
| --- | --- |
| **Cliente web** | React 19, Vite y React Router. TanStack Query gestiona el estado remoto y React Hook Form con Zod valida formularios. |
| **PWA** | Workbox para el *service worker*, IndexedDB para la agenda y la cola de cambios y Web Crypto para el cifrado local. |
| **API** | Python 3.13 con FastAPI, Pydantic y Uvicorn. Sesiones revocables, JWT en cookies `HttpOnly` y contraseñas con Argon2. |
| **Persistencia** | PostgreSQL 16, SQLAlchemy asíncrono con asyncpg y migraciones Alembic. |
| **Documentos** | Tesseract para OCR en español, Pillow y OpenCV para preprocesar imágenes y PDFium mediante `pypdfium2` para PDF. |
| **Despliegue y CI** | Docker Compose y Nginx. GitHub Actions ejecuta Ruff, ESLint, pytest, Vitest y Playwright. |

## Arquitectura

```mermaid
flowchart TD
    PWA["Navegador · React y PWA"] --> Nginx["Nginx · PWA y /api en el mismo origen"]
    Nginx --> API["FastAPI · API REST"]
    API --> DB[("PostgreSQL · datos de cada cuenta")]
    API --> OCR["Tesseract y PDFium · OCR local"]
    API --> CIMA["CIMA/AEMPS · catálogo y documentos oficiales"]
    API -.-> MCP["MCP interno · herramientas de solo lectura"]
    API -.-> Ollama["Ollama · modelo opcional"]
    Scheduler["Proceso de recordatorios"] --> DB
    Scheduler -.-> Push["Web Push · avisos opcionales"]
```

- **Frontend por funcionalidades.** `features/` agrupa pantallas, modelos, formularios y llamadas a la API. `shared/` concentra el cliente HTTP, IndexedDB y componentes comunes. Las rutas se cargan bajo demanda y los datos en caché se aíslan por cuenta.
- **Dominio y casos de uso.** La parte del backend que gestiona tratamientos y dosis separa las reglas de negocio, los casos de uso y los adaptadores de persistencia. Un *Unit of Work* agrupa en una sola transacción la actualización de una pauta y la reconciliación de sus tomas.
- **Sincronización offline.** Workbox guarda la interfaz y sus archivos estáticos. IndexedDB conserva un resumen cifrado de agenda y la cola de acciones. Los reintentos idempotentes evitan aplicar dos veces la misma acción.
- **Procesos separados.** El backend sirve la API, MCP ofrece herramientas internas y el proceso de recordatorios gestiona entregas. PostgreSQL persiste los datos de la instancia y Nginx sirve la PWA y la API bajo el mismo origen.

## Documentación

- [Instalación y uso](docs/instalacion-rapida.md)
- [Configuración avanzada y funciones opcionales](docs/instalacion-y-pruebas.md)
- [Arquitectura](docs/arquitectura.md) y [modelo de datos](docs/modelo-datos.md)
- [Flujo de recetas y retención](docs/persistencia-recetas.md) y [contrato del asistente local](SPEC.md)
- [Copias de seguridad y restauración](docs/operacion-y-recuperacion.md)
- [Seguridad de cuentas](docs/security.md) y [privacidad de los datos](docs/privacy.md)
- [Pruebas aisladas](docs/testing.md) y [controles de CI](docs/ci.md)

## Licencia y contribuciones

App Farmacia se distribuye bajo la [Licencia X-04](LICENSE). Los avisos de dependencias y recursos están en [licencias de terceros](docs/licencias-terceros.md). Las propuestas de cambio se reciben por invitación y las fusiones las decide el propietario. [Política de contribuciones](CONTRIBUTING.md)
