# Licencias de terceros

- Los iconos de Lucide incluidos en la app y en las capturas y propuestas de
  interfaz se distribuyen con el
  [aviso ISC y MIT de Lucide y Feather](../frontend/public/third-party/lucide.txt).
  El mismo texto se incluye en la compilación de la PWA y se sirve en
  `/third-party/lucide.txt`.
- El backend usa `pypdfium2` (Apache-2.0 o BSD-3-Clause) y PDFium (licencia
  de tipo BSD). Los paquetes distribuyen sus propios avisos, incluidos los de
  las bibliotecas que incorpora PDFium.
  [Avisos de pypdfium2 y PDFium](https://pypdfium2.readthedocs.io/en/stable/readme.html#licensing)
- Las pruebas generan documentos ficticios con ReportLab bajo BSD. Se instala
  a través de `requirements-test.txt` y en la etapa de Docker `verification`.
  [Licencia de ReportLab](https://pypi.org/project/reportlab/4.4.10/)
