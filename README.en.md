# App Farmacia

[Español](README.md) · **English**

App Farmacia is a progressive web app (PWA) for organizing treatment plans and doses, reviewing prescriptions, and looking up official medicine information. You can install it from your phone or computer browser and host your data on your own computer or server.

[Installation guide (Spanish)](docs/instalacion-rapida.md) · [Download the latest version](https://github.com/xavimorenoo/App-Farmacia/releases/latest)

![Today screen on desktop with the next dose, the daily overview, and active treatments](docs/assets/checkpoint-4/implementation/hoy-1440-viewport.png)

*Today screen with fictional data.*

<details>
<summary>See the prescription scanner on mobile</summary>

<img src="docs/assets/checkpoint-4/implementation/recetas-ocr-390-viewport.png" width="320" alt="Prescription screen on mobile with camera, file upload, and manual entry options and a fictional draft awaiting review">

*Fictional OCR review example.*

</details>

## Features

| Area | What you can do |
| --- | --- |
| **Treatments** | Add a confirmed treatment plan with times and dates. You can adjust, pause, or end the treatment and manage future doses. |
| **Schedule and calendar** | See what is due today, review upcoming doses, and mark each dose as taken or skipped. |
| **Prescriptions and OCR** | Use the camera, upload an image or PDF, or enter the details manually. Spanish-language OCR prepares a draft for you to review before saving. |
| **Medicines** | Search the official CIMA/AEMPS catalogue. Open the patient leaflet and summary of product characteristics when available. |
| **PWA and synchronization** | Install the app from your browser. View a schedule you have already opened and mark doses while offline. Changes sync when you reconnect. |
| **Accounts** | Sign in with an email address and password. Each account has its own data. Emergency codes can restore access, and recovery by email is optional. |
| **Reminders** | Set how far in advance you want a reminder for each treatment. With Web Push enabled, the browser can receive generic notifications in the background. |
| **Optional assistant** | Use a local Ollama model to look up your doses and official sources. The assistant has read-only access and shows the sources behind its answers. |

> The app helps you follow a confirmed treatment plan. Diagnosis, prescribing, and changes to treatment are decisions for your healthcare professional.

## Installation and use

If you already have access to an instance, open the address provided by its administrator and install the PWA from your browser. To host your own instance, start it with Docker Compose and create your first administrator account. [Quick guide (Spanish)](docs/instalacion-rapida.md)

## Technology stack

| Layer | Technologies and responsibilities |
| --- | --- |
| **Web client** | React 19, Vite, and React Router. TanStack Query manages remote state, while React Hook Form and Zod validate forms. |
| **PWA** | Workbox for the *service worker*, IndexedDB for the schedule and the queue of pending changes, and Web Crypto for local encryption. |
| **API** | Python 3.13 with FastAPI, Pydantic, and Uvicorn. Revocable sessions, JWTs in `HttpOnly` cookies, and Argon2 password hashing. |
| **Persistence** | PostgreSQL 16, asynchronous SQLAlchemy with asyncpg, and Alembic migrations. |
| **Documents** | Tesseract for Spanish-language OCR, Pillow and OpenCV for image preprocessing, and PDFium via `pypdfium2` for PDFs. |
| **Deployment and CI** | Docker Compose and Nginx. GitHub Actions runs Ruff, ESLint, pytest, Vitest, and Playwright. |

## Architecture

```mermaid
flowchart TD
    PWA["Browser · React and PWA"] --> Nginx["Nginx · PWA and /api share an origin"]
    Nginx --> API["FastAPI · REST API"]
    API --> DB[("PostgreSQL · data for each account")]
    API --> OCR["Tesseract and PDFium · local OCR"]
    API --> CIMA["CIMA/AEMPS · official catalogue and documents"]
    API -.-> MCP["Internal MCP · read-only tools"]
    API -.-> Ollama["Ollama · optional model"]
    Scheduler["Reminder process"] --> DB
    Scheduler -.-> Push["Web Push · optional notifications"]
```

- **Feature-based frontend.** `features/` groups screens, models, forms, and API calls. `shared/` contains the HTTP client, IndexedDB, and common components. Routes load on demand and cached data is isolated by account.
- **Domain and use cases.** The part of the backend that handles treatments and doses separates business rules, use cases, and persistence adapters. A *Unit of Work* updates a treatment plan and reconciles its doses in a single transaction.
- **Offline synchronization.** Workbox stores the interface and its static assets. IndexedDB keeps an encrypted schedule summary and the action queue. Idempotent retries prevent the same action from being applied twice.
- **Separate processes.** The backend serves the API, MCP provides internal tools, and the reminder process manages delivery. PostgreSQL stores the instance's data, and Nginx serves the PWA and API from the same origin.

## Documentation in Spanish

- [Installation and use](docs/instalacion-rapida.md)
- [Advanced configuration and optional features](docs/instalacion-y-pruebas.md)
- [Architecture](docs/arquitectura.md) and [data model](docs/modelo-datos.md)
- [Prescription workflow and retention](docs/persistencia-recetas.md) and [local assistant contract](SPEC.md)
- [Backups and restoration](docs/operacion-y-recuperacion.md)
- [Account security](docs/security.md) and [data privacy](docs/privacy.md)
- [Isolated tests](docs/testing.md) and [CI checks](docs/ci.md)

## License and contributions

App Farmacia is distributed under the [X-04 License](LICENSE). See the [third-party licenses](docs/licencias-terceros.md) for dependency and asset notices. Change proposals are accepted by invitation, and the owner decides what to merge. [Contribution policy](CONTRIBUTING.md)
