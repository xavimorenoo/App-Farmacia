# ADR 0006 - Arranque Versionado Y Recuperacion Separada

Fecha: 2026-10-21. Estado: aceptado en CP13 tras validacion delegada al agente;
cierre y commit autorizados por el usuario. Sin push; checkpoint 14 no iniciado.

## Contexto

La revision historica inicial importa modelos vivos y usa create_all/drop_all.
Reescribirla cambiaria la historia de bases ya instaladas. Ejecutarla sobre una
base nueva tampoco garantiza reproducir el esquema historico. Por otra parte,
una copia binaria no debe atravesar conversiones de texto de PowerShell ni
restaurarse con --clean sobre la base publicada.

## Decision

1. Conservar las revisiones aplicadas. No modificar su contenido ni numero.
2. Congelar `backend/alembic/baselines/20261019_0006.sql`, con DDL explicito y hash
   verificado, como esquema de partida exclusivamente para una base vacia.
3. `python -m app.operations migrate` obtiene un advisory lock de PostgreSQL y,
   en una transaccion, aplica esa instantanea, marca exactamente 0006 y ejecuta
   las revisiones futuras. No marca head dinamicamente para saltarse migraciones.
4. Una base versionada ejecuta las migraciones normales en esa misma conexion.
   Una base poblada sin version, con version desconocida o vacia se rechaza; no
   se intenta adivinar su historia ni adoptar tablas automaticamente.
5. Los cambios futuros deben ser revisiones explicitas. No regenerar el baseline
   al cambiar modelos. La prueba PostgreSQL compara metadata y esquema completo.
6. Liveness solo comprueba respuesta del proceso. Readiness requiere PostgreSQL
   accesible y revision Alembic esperada. CIMA y Ollama son funciones degradables:
   su indisponibilidad no debe retirar calendario/login del servicio.
7. Las copias usan pg_dump/pg_restore binarios dentro del contenedor PostgreSQL.
   Toda restauracion del helper crea una base nueva con nombre generado. Nunca
   ejecuta DROP/--clean sobre app_medica ni acepta una base de destino del usuario.

El baseline de 0006 no implica una nueva revision SQL ni altera datos existentes.
Antes del primer commit se normaliza su whitespace y se verifica de nuevo contra
PostgreSQL. SHA256 final: `85a873fa08e5f7ea9e55a16a9649ee9e06a6993f0e7e3925f0509f5c6f0ed643`.
Las pruebas de rollback anteriores siguen probando revisiones historicas, pero
el arranque operativo nuevo no usa create_all como mecanismo de migracion.

La conexion externa y stamp estan soportados por Alembic; congelar un snapshot
SQL en este proyecto es una decision propia, no una garantia del proveedor.
[Alembic Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html).

## Operacion Y Fallos

- El lock se espera un maximo de 30 s; las sentencias tienen timeout. Un fallo
  no inicia Uvicorn. El proceso devuelve un error tecnico sin URL, SQL o valores.
- DDL y stamp se revierten juntos ante fallo del bootstrap. No se hace downgrade
  automatico al desplegar una imagen anterior: requiere revisar compatibilidad.
- El backup y su manifiesto SHA256 se guardan fuera del repo, sin sobrescritura.
  Un hash detecta corrupcion, no acredita origen ni cifra la copia.
- pg_restore puede ejecutar codigo incluido por quien genero el dump: solo se
  aceptan copias propias/de confianza. El aviso y los flags de confirmacion no
  convierten una copia hostil en segura.
  [PostgreSQL pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html).
- Comprobar una restauracion elimina la base temporal al terminar, salvo opcion
  explicita para conservarla. Promocion, cifrado, custodia, retencion, revocacion
  de sesiones y reaplicacion de borrados son responsabilidades del operador.

## Consecuencias Y Limites

Se verifican arranques concurrentes, rollback atomico, conservacion de datos al
actualizar una revision anterior y comparacion de esquema sobre PostgreSQL real.
Una copia sintetica con usuario, tratamiento y dosis se restaura y compara en la
suite aislada. No se realiza una copia ni una restauracion de datos del usuario.

El rol PostgreSQL creado con POSTGRES_USER conserva los privilegios iniciales de
la imagen oficial; separar propietario, migrador y runtime con privilegios minimos
queda pendiente antes de un despliegue mas amplio. El bloqueo de migracion no es
un sistema de despliegue distribuido. Tampoco hay certificacion de carga, politica
automatica de backups cifrados o garantia exactly-once de servicios Web Push.
