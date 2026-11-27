# Privacidad Y Ciclo De Datos

Revision tecnica del 2026-10-19. No se afirma cumplimiento legal certificado.
La base legitimadora, informacion a interesados, contratos con encargados,
evaluacion de riesgos y posibles obligaciones sanitarias requieren evaluacion
del responsable antes de produccion. Una app de recordatorios no es una historia
clinica oficial ni decide obligaciones de conservacion de un prestador sanitario.

## Datos Y Retencion

| Datos | Politica actual |
|---|---|
| Imagen/PDF originales | Temporales durante OCR; limpieza al terminar/error; no se conservan en tablas ni frontend offline. |
| Borrador OCR sin confirmar | Caduca a 24 h; mantenimiento existente cada 15 min y purga al acceder. |
| Texto OCR confirmado | Se vacia al confirmar; se guardan solo campos estructurados revisados. |
| Recetas confirmadas, tratamientos y dosis | Hasta borrado explicito del usuario. No se borra historico clinico por antiguedad. |
| Chat | Solo memoria de la sesion; no PostgreSQL, IndexedDB ni logs de contenido. |
| Offline | Perfil cifrado hasta 7 dias y resumen hasta 24 h; cola limitada. Se limpia al logout/revocacion observada. |
| Codigos email | Validez 15 min; filas caducadas se purgan tras 24 h. Uso/cambio de clave invalida los demas. |
| Contadores de autenticacion | HMAC pseudonimo, ventana y contador; purga 24 h despues de caducar. |
| Sesiones revocadas/caducadas | Inutilizables inmediatamente; metadata se purga a los 30 dias, con suscripciones vinculadas. |
| Entregas/recibos de avisos | Purga a los 90 dias de su toma/lease; no cambia estado de la dosis. |
| Auditoria existente | Solo metadata; purga a los 90 dias. No se anaden logs de contenido ni un historial medico administrativo. |
| Suscripcion heredada sin sesion | Se conserva inactiva hasta reactivacion, baja explicita o borrado de cuenta. Plazo de purga historica pendiente de acordar, no se elimina durante la migracion. |

La limpieza nueva se ejecuta al arrancar FastAPI y cada hora, hasta 1000 filas
por categoria/ciclo. Bajo acumulacion puede tardar mas; observarla en operacion.
No hay borrado fisico garantizado del almacenamiento, replicas, memoria o SSD.
Ficheros del SO, crash dumps y copias externas requieren politicas del operador.

## Borrado De Cuenta

Solicitar borrado crea una solicitud idempotente; no ejecuta una eliminacion ni
envia automaticamente un correo al administrador. Existe ahora una accion
separada para completarlo: Preferencias > Eliminar mi cuenta, clave actual y
`ELIMINAR`. Endpoint autenticado `DELETE /api/privacy/account`; propietario tomado
de sesion, no del body, querystring ni rol administrador.

En una transaccion elimina usuario, sesiones, codigos, recetas e items, tratamientos,
dosis, idempotencia, preferencias, suscripciones, entregas, recibos, solicitudes y
eventos identificables de auditoria. Los FKs PostgreSQL hacen cascada; no queda
una fila completed con el identificador de la cuenta eliminada. 204 confirma el
commit; fallo de contrasena/transaccion no elimina parcialmente la cuenta.

El dispositivo que confirma limpia Query/IndexedDB/claves/cola y avisos nativos.
Otros dispositivos rechazan su sesion al volver a consultar; no se puede borrar
remotamente un perfil offline o equipo apagado. Su cache sigue limitada por TTL;
el usuario debe cerrar sesion tambien en equipos compartidos. Un aviso generico
ya en vuelo podria llegar tras la eliminacion; no contiene informacion medica.

## Copias De Seguridad

Eliminar la base activa no borra dumps ni backups. Las copias DPAPI usadas durante
estos checkpoints estan cifradas para el usuario Windows actual, fuera del repo;
no son portables ni son un sistema automatico de backups. Se verifico descifrado
y hash, no una restauracion integral del ultimo dump real.

Antes de produccion debe acordarse un plazo de backups (propuesta: hasta 30 dias,
pendiente de aprobar), acceso restringido, cifrado externo, destruccion, registro
seguro de supresiones y procedimiento para reaplicarlas antes de una restauracion
en servicio. No restaurar una copia antigua directamente sobre la app publicada:
podria reintroducir datos borrados. CP13 verifica copia/restauracion con registros
sinteticos: el helper siempre restaura en una base nueva y no la promociona. No
se ha copiado/restaurado la base real ni establecido cifrado/retencion automaticos.
El dump y manifiesto contienen datos sensibles y deben custodiarse fuera del repo,
con acceso restringido/cifrado. SHA256 no autentica origen. El operador debe
reaplicar supresiones y revocar sesiones recuperadas antes de volver a publicar;
no hay automatizacion de esos pasos. [Procedimiento](operacion-y-recuperacion.md).

## Derechos Y Exportacion Futura

La informacion de cuenta y pauta es consultable en sus pantallas; los campos de
tratamiento se rectifican desde su formulario, sin alterar automaticamente el
historico confirmado. La rectificacion de identidad/email y atencion de derechos
requiere por ahora al operador; no hay un portal completo de derechos.

Preparar exportacion JSON/CSV por usuario de identidad, recetas revisadas,
tratamientos, dosis y preferencias. Excluir hashes, tokens, claves y otros usuarios;
exigir reautenticacion y descarga sin cache. No esta implementada aun. El responsable
debera verificar identidad, procedimiento, alcance, plazos y excepciones para
acceso, rectificacion, supresion y portabilidad segun RGPD/LOPDGDD.

Referencias oficiales: [derechos sobre datos de salud, AEPD](https://www.aepd.es/areas-de-actuacion/salud/tus-derechos-en-relacion-con-tus-datos-de-salud)
y [portabilidad, AEPD](https://www.aepd.es/derechos-y-deberes/conoce-tus-derechos/derecho-la-portabilidad).
