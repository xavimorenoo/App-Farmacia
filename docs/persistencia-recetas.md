# Persistencia De Recetas

Las recetas confirmadas se guardan en PostgreSQL mediante `prescription_scans` y `prescription_items`.

## Flujo

1. El usuario envia camara, imagen, PDF o datos manuales.
2. El backend procesa el archivo temporalmente y crea un borrador aislado por `user_id`.
3. El usuario corrige medicamento, dosis, frecuencia, duracion e instrucciones,
   y marca la revision explicita de todos los campos, incluidos los no indicados.
4. La confirmacion reemplaza los items por los campos revisados, marca `confirmed` y elimina el texto OCR.
5. El formulario recibe los campos confirmados y `prescription_draft_id`;
   fechas/horas empiezan vacias, recordatorios apagados y pauta estructurada obligatoria.
6. Se busca CIMA y se selecciona la coincidencia, o se acepta no vincular despues
   de intentar la busqueda. El usuario confirma la pauta final antes de guardarla.

El borrador no confirmado caduca a las 24 horas. Se limpia al arrancar y cada
15 minutos con el backend encendido; no afecta a recetas confirmadas, tratamientos
ni cuentas. Esta politica incluye borradores antiguos sin confirmar. El indice
parcial de edad se introduce mediante Alembic `20261012_0004`.
La confirmacion identica es reintentable; cambios posteriores requieren un
borrador nuevo. El backend comprueba que una alta OCR referencia una receta
confirmada del mismo usuario; la relacion historica aun no se almacena.

Limites, pruebas y revision manual: [checkpoint 6](checkpoint-6-recetas-ocr.md).

No se conservan imagenes ni PDF originales. Ollama no interviene en OCR, extraccion ni generacion de dosis.
