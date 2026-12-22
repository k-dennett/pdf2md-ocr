# Lecturas de la evaluación en español

Para comprobar los resultados sin ejecutar OCR, instala el proyecto y ejecuta `python benchmarks/replay.py` desde la raíz del repositorio. Usa `--split confirmacion` para limitarte a los dos documentos nuevos. Consulta [la metodología y los resultados](../../../EVALUACION.md).

Cada carpeta contiene los Markdown generados por los conversores. Al lado está el JSON del mismo nombre, con los recuentos y los tiempos de cada ejecución. Se quitaron los saltos de línea sobrantes al final de algunos archivos.

| Conversión | Desarrollo, 40 páginas | Primera reserva repetida, 10 páginas | Confirmación, 10 páginas |
|---|---|---|---|
| pdf2md-ocr 1.0.0 | [Lecturas](desarrollo/local) · [JSON](desarrollo/local.json) | [Lecturas](final/local) · [JSON](final/local.json) | [Lecturas](confirmacion/local) · [JSON](confirmacion/local.json) |
| pdf2md-ocr 0.7.0 | [Lecturas](desarrollo/v07) · [JSON](desarrollo/v07.json) | [Lecturas](final/v07) · [JSON](final/v07.json) | [Lecturas](confirmacion/v07) · [JSON](confirmacion/v07.json) |
| maehr/pdf2md fast | [Lecturas](desarrollo/maehr) · [JSON](desarrollo/maehr.json) | [Lecturas](final/maehr) · [JSON](final/maehr.json) | [Lecturas](confirmacion/maehr) · [JSON](confirmacion/maehr.json) |
| maehr/pdf2md best | [Lecturas](desarrollo/best) · [JSON](desarrollo/best.json) | [Lecturas](final/best) · [JSON](final/best.json) | [Lecturas](confirmacion/best) · [JSON](confirmacion/best.json) |
| Docling | [Lecturas](desarrollo/docling) · [JSON](desarrollo/docling.json) | [Lecturas](final/docling) · [JSON](final/docling.json) | [Lecturas](confirmacion/docling) · [JSON](confirmacion/docling.json) |

## Otras comprobaciones

- [Antes de corregir los rótulos partidos](primera-reserva-2d3bad4) se perdieron seis ubicaciones en la tabla de `faros`. Los JSON de este grupo se generaron con el auditor de `2d3bad4`.
- [En un ensayo previo de maehr/pdf2md best](incidencia-mlx) se activó el lector alternativo en tres páginas de `feria` después de un fallo de la GPU. Se conserva la lectura diferente y el registro de los motores usados en ese documento.
- [Los resultados asistidos](revisado.json) corresponden a las páginas de desarrollo de pdf2md-ocr 1.0.0 tras corregir cuatro celdas en dos documentos. Están disponibles las decisiones de [Mac](decisiones-tablas.json) y de [Linux](decisiones-tablas-linux.json).
- [La prueba de una a cinco páginas](pequenos.json) usa únicamente texto digital sencillo.

Los datos originales de la colección local de 19 PDF quedan fuera de este conjunto.
