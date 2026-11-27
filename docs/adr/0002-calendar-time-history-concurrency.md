# ADR 0002 - Tiempo, Historial Y Concurrencia Del Calendario

Fecha: 2026-10-16. Estado: implementado y aprobado manualmente en checkpoint 8.
Contexto, regresiones y pruebas: [informe](../checkpoint-8-calendario.md).

## Decision

Distinguir intervalos transcurridos de horas civiles. Cada X horas suma en UTC
desde una primera toma explicitada en la zona IANA de la pauta. Las horas fijas
se resuelven en esa zona con roundtrip UTC: rechazar una hora inexistente/ambigua,
no elegir fold ni desplazar tomas por decision de la aplicacion.

Guardar instantes en UTC y consultar dias con limites de medianoche en la zona
de la cuenta. Mostrar esa misma zona en Hoy, calendario y proximas, no usar una
zona distinta solo porque el dispositivo este viajando. Cambiar una zona de pauta
requiere accion explicita del usuario.

Reconciliar pendientes futuras por instante UTC en una transaccion, conservando
IDs coincidentes, tomadas/omitidas y pendientes pasadas. Pausar, completar o
cancelar retira pendientes futuras, no historico; reactivar genera desde ahora.
`missed` es proyeccion de lectura. Solo un borrado explicito confirmado elimina
todo el historico del tratamiento en cascada.

Adquirir un lock del tratamiento antes de acciones de dosis, edicion o borrado;
despues comprobar version. Dosis y clave idempotente comparten transaccion. Un
replay identico se reproduce, una colision diferente revierte con `409`.

## Consecuencias

No se necesitan columnas ni migraciones nuevas. El adaptador in-memory sigue
limitado a tests; PostgreSQL aplica el lock real. El formulario conserva su version
original y texto al refrescar y exige revision ante conflicto.

Se rechazan planes de mas de 10000 tomas generadas para acotar recursos, no se
recortan silenciosamente. No se corrige historico antiguo de forma automatica.
No hay excepciones de hora por fecha ni eleccion de fold en esta fase; una pauta
afectada necesita aclaracion profesional. No se interpreta lenguaje natural.

El polling de interfaz no garantiza actualizacion durante suspension del navegador.
Locks y unicidad SQL no equivalen a entrega exactamente una vez de Web Push: esa
politica por canal/suscripcion, sus reintentos y ventanas siguen en checkpoint 9.
