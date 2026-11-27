# ADR 0001 - OCR Local, Revision Y Caducidad

Fecha: 2026-10-12. Estado: aceptado e implementado en checkpoint 6; aprobacion
condicional del 2026-10-15 tras corregir camara y verificar regresiones.
Contexto y evidencias: [informe](../checkpoint-6-recetas-ocr.md).

## Decision

Conservar Tesseract espanol y extraccion determinista, sin IA generativa.
Mantener desconocidos y ambiguos como vacios; separar medicamentos y exigir
revision explicita. Confirmar es una operacion estable: replay identico permitido,
sobrescritura distinta rechazada. Crear tratamiento es una accion independiente
con pauta estructurada manual, no una consecuencia del OCR.

Procesar originales en memoria/temporales y cerrarlos siempre. Tras confirmar,
conservar solo la estructura revisada. Un borrador no confirmado caduca a las
24 horas y se limpia al arranque y cada 15 minutos con el backend encendido.
Recetas confirmadas y tratamientos no se eliminan por esa politica.

## Consecuencias

La app puede guardar un borrador incompleto, pero no confirmarlo sin medicamento
y dosis. Se admite ausencia de otros campos con reconocimiento expreso; no se
deciden fechas ni frecuencia. El `confidence` existente expresa cobertura, no
precision clinica. Las recetas caducadas deben volver a procesarse.

Se usa el threadpool y se limitan archivos, pixeles, paginas, concurrencia y tiempo
de Tesseract. No es aislamiento fuerte de procesos ni cumplimiento legal
certificado. Un futuro worker dedicado puede implementar ese aislamiento.
La relacion tratamiento-receta se valida al crear, pero su historial persistente
y politica de backups requieren trabajo posterior.
