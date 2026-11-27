# Integracion Continua Y Calidad

Checkpoint 14. No despliega ni publica la app. No usa `.env`, secretos de GitHub,
usuarios reales, volumenes persistentes, tailnet ni runners propios del PC.

## Workflow

`.github/workflows/quality.yml` se ejecuta en push a main/refactor/codex, PR a main
y manualmente desde Actions cuando el archivo exista en la rama por defecto.
Un push a la rama de refactor lo activa sin fusionarlo antes en main. Los dos jobs
corren en Ubuntu 24.04 hospedado por GitHub, con limites de 10/35 minutos:

1. `Lint, format and architecture`: Ruff, formato, AST, actionlint y ESLint.
2. `PostgreSQL, OCR, PWA and desktop/mobile E2E`: depende del anterior; usa el
   ejecutor existente con `--profile core --browser chromium`. Incluye todos los
   tests backend con PostgreSQL/Tesseract reales, Vitest, builds Docker/Vite y
   E2E desktop/movil, ademas de las comprobaciones operativas de CP13.

El permiso del token es solo contents:read; checkout no conserva credenciales.
Las acciones estan fijadas por SHA y actionlint por digest. Se cancela una
ejecucion anterior de la misma rama. No se usa pull_request_target, self-hosted,
curl|sh, datos de pacientes ni secretos de produccion. Los caches de setup-node
contienen descargas npm, no `.env` ni datos de la app.

No se suben dumps, sesiones, trazas, capturas ni informes crudos como artifacts.
Los informes del ejecutor son temporales y potencialmente sensibles aun siendo
sinteticos; por ahora solo se revisan los resultados resumidos en los logs.
Al cancelar bruscamente, finally puede no terminar; el runner hospedado y sus
datos efimeros se descartan. No reutilices este workflow con un runner del PC.

## Comandos Locales

Desde la raiz, sin cargar `.env`, con Python 3.12+ y Node 22.13+:

```text
py -3.12 -m pip install -r requirements-quality.txt
py -3.12 -m ruff check backend scripts
py -3.12 -m ruff format --check backend scripts
py -3.12 scripts/check_architecture.py
cd frontend
npm ci
npm run lint
npm test -- --maxWorkers=2
npm run build
cd ..
```

En Linux usa `python` y `npm`; CMD/PowerShell aceptan los comandos anteriores.
Instala herramientas en un entorno virtual de desarrollo si no quieres tocar el
Python global. Ruff se fija en requirements-quality.txt y required-version;
ESLint/hooks/globals estan fijados junto a sus transitivas en package-lock.json.
El build no depende de instalar Ruff. No cambia ningun env privado.

Para corregir formato: `py -3.12 -m ruff format backend scripts`. No uses fixes
inseguros indiscriminadamente. Las seis revisiones Alembic aplicadas quedan
excluidas por nombre para evitar churn historico; las futuras si entran en lint
y formato. Nuevos cambios de esquema requieren revision propia.
El SQL congelado de bootstrap nunca se reformatea/regenera por estas herramientas.

## Que Demuestra Cada Perfil

`core` no necesita CIMA/Ollama reales. Excluye por seleccion explicita ocho casos
E2E (cuatro recorridos x desktop/movil) marcados @live-cima/@local-llm. No oculta
fallos ni transforma integraciones en mocks. Conserva OCR/PDF, auth/aislamiento,
tratamientos/calendario, offline/conflictos, permisos push controlados y operacion.

Los limites compartidos de credenciales siguen activos (incluido el borrado de
cuentas sinteticas). Las fixtures que reciben 429 esperan 61 segundos y hacen
un solo intento adicional; no reinician presupuestos ni falsean IPs. Esto no es
un retry de tests: cualquier otro error sigue siendo fallo. La camara usa el
dispositivo y permiso ficticios del lanzador; no acredita hardware fisico.

`full` sigue siendo la validacion local de todas las integraciones, sin omisiones:

```text
py -3.12 scripts/verify.py --profile full --ollama-model lfm2.5-thinking:latest
```

Usa un modelo realmente instalado. No descargues otro para hacer verde el CI.
Los fallos de CIMA/Ollama en full siguen siendo fallos visibles. GitHub no puede
consultar tu Ollama privado; no abras ese puerto a internet ni guardes credenciales
del PC para resolverlo. Recepcion fisica push/camara/TLS no la prueba ningun perfil.

## Revision Tras Publicar

1. Tras aprobar, commitear y publicar CP14, abre Actions en el repositorio actual.
2. Comprueba que ambos jobs corresponden al mismo commit y estan en verde. Revisa
   recuentos y limpieza temporal; un workflow solo validado localmente no es una
   ejecucion remota acreditada.
3. Como paso administrativo posterior y solo con autorizacion, configura esos
   dos jobs como checks obligatorios en main, si tu plan/permisos lo permiten.
   No se ha cambiado la proteccion de ramas. La integracion en main fue autorizada
   y realizada el 2026-11-01, despues de verificar la rama de refactor.
4. Antes de release, ejecuta full en un entorno local aislado y completa las
   verificaciones fisicas/autorizadas pendientes. Verde no certifica produccion.

Repositorio actual: [Actions de App-Farmacia](https://github.com/xavimorenoo/App-Farmacia/actions).
El remoto historico app-medica redirige a ese repositorio; esta fase no cambia origin.

Revision delegada completada el 2026-11-01: implementacion `9ffbf2a`,
ejecucion remota #1
correcta en los dos jobs. El runner confirma 355 tests backend, 123 frontend,
42 E2E Chromium desktop/movil, build y limpieza de su proyecto temporal.
La evidencia y limites estan en [el informe de cierre](checkpoint-14-ci.md).
La segunda pasada del cierre documental detecto 41/42 E2E; no equivale a verde
del tip. Tras sincronizar captura con respuesta OCR, debe comprobarse de nuevo
Actions sobre el ultimo commit. Los fallos del navegador exponen solo coordenadas
de codigo y categorias fijas; los valores, mensajes, stacks y trazas siguen privados.
CI #3 comprueba la camara pero falla en la consulta del worker durante su recarga.
La prueba espera ahora el evento load de la actualizacion antes de esa consulta.
El diagnostico clasifica solo la cabecera del error, nunca aserciones de su codigo
adjunto. El resultado valido para cerrar es el del ultimo commit, no un rerun
seleccionado del historial ni solo la repeticion local correcta.

No se introduce mypy/pyright global: el coste de tipar adapters heredados requiere
una fase con alcance propio, sin ignorar todos los errores para aparentar calidad.
Quedan por fijar digests de runtime y lock Python reproducible, roles PostgreSQL
minimos, backup cifrado/retencion y validacion de dispositivos; no son un CP15
aprobado implicitamente.

## Cierre Final Verificado

Version `982f19940b14c2f00affad25c3fd0ae05fd84f80`, integrada y publicada en main.
Los dos jobs de Actions #5
terminaron correctamente. El mismo SHA paso
Actions #4:
360 backend, 123 frontend y 42 E2E core, build y comprobaciones operativas.
La cronologia anterior conserva los fallos y correcciones, no deja el cierre
pendiente ni sustituye ese resultado final por una pasada historica seleccionada.

Referencias: [Ruff](https://docs.astral.sh/ruff/configuration/),
[JSX en ESLint 10](https://eslint.org/docs/latest/use/migrate-to-10.0.0),
[Playwright CI](https://playwright.dev/docs/ci),
[seguridad Actions](https://docs.github.com/en/actions/reference/security/secure-use),
[actionlint](https://github.com/rhysd/actionlint/blob/main/docs/usage.md).
