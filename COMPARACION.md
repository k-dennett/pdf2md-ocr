# Qué aporta pdf2md-ocr y cuándo elegir otra herramienta

**El caso de uso es comprobar una cita, un plazo o una cifra antes de reutilizarlos.** Puedes partir del Markdown de otro conversor, ver qué datos difieren del PDF o de una segunda lectura, corregir una copia y entregar al asistente el fragmento junto con su página y los avisos pendientes.

## Un problema que se puede reproducir

En el [registro de biblioteca, página 4](benchmarks/es/desarrollo/pdf/biblioteca.pdf#page=4), la fila Costa registra 25 préstamos y 75 reservas. La [lectura con errores](benchmarks/es/errores/biblioteca.md) conserva ambos números y los intercambia. Una búsqueda del número 75 da resultado en los dos documentos.

| Lectura | Préstamos | Reservas |
|---|---:|---:|
| PDF, fila Costa | 25 | 75 |
| Markdown con errores, fila Costa | 75 | 25 |

Prueba esta revisión desde el proyecto instalado. Solo usa el PDF y el Markdown. Funciona también en Linux.

```sh
pdf2md-ocr --input benchmarks/es/desarrollo/pdf/biblioteca.pdf \
  --audit benchmarks/es/errores/biblioteca.md --pages 4 \
  --output control-costa --visual-review --export-json --fail-on critical
```

El resultado esperado son **dos avisos de celda y código 3**. Abre `control-costa/reports/critical/index.html`. Comprueba los rótulos, corrige las dos celdas y exporta las decisiones. Al repetir el comando con `--apply-review` seguido de la ruta del JSON, revisa el resumen y la copia corregida. Los valores originales siguen disponibles. Para probar un plazo, un nombre, una omisión y otros errores, usa el [ejemplo de las cinco páginas](README.md#probar-la-revisión-en-cinco-páginas).

## Elegir según el trabajo

| Si el trabajo consiste en… | Por dónde empezar | Qué aporta pdf2md-ocr en ese flujo |
|---|---|---|
| Separar las dos mitades de un libro escaneado o preparar una copia para lectura en voz alta | [maehr/pdf2md](https://github.com/maehr/pdf2md/tree/0568b71fc82ddb39f71a43a3ae7989730557a44d) ofrece división de páginas y herramientas MCP para preparar el texto. | Puede revisar su Markdown por **página física completa**. Si necesitas cotejarlo, conserva las marcas de página y omite la división en mitades. |
| Integrar formatos variados, controlar la extracción o reutilizar la estructura del documento desde Python | [Docling](https://github.com/docling-project/docling) y [Docling MCP](https://github.com/docling-project/docling-mcp) ofrecen conversión, documentos estructurados y conexión con asistentes. | Usa Docling para el análisis de diseño. Añade comprobaciones específicas en español, seguimiento de pendientes y decisiones aplicables a una colección. |
| Pasar archivos de Office, PDF y otros formatos a Markdown con extensiones | [MarkItDown](https://github.com/microsoft/markitdown) admite varios formatos y complementos, incluido OCR con modelos de visión. | Se concentra en la revisión documental de PDF con páginas identificables. Para importar texto de otra herramienta hay que conservar su correspondencia con el original. |
| Inspeccionar la disposición de los bloques o generar Markdown, HTML, JSON o fragmentos | [Marker](https://github.com/datalab-to/marker) incluye un visor interactivo, varias salidas y opciones de procesamiento con modelos. | La revisión se ordena por discrepancias y falta de evidencia. Una corrección se puede reabrir, exportar o volver a comprobar si cambia el documento. |

Las pruebas cuantitativas incluyen Docling y ambos modos de maehr/pdf2md. La comparación con MarkItDown y Marker describe las funciones documentadas de cada proyecto.

## Diferencias con maehr/pdf2md

Ambos proyectos trabajan localmente en Apple Silicon, aprovechan el texto digital, tienen OCR, permiten elegir páginas, reanudar tareas interrumpidas y conectar asistentes. [maehr/pdf2md también conserva procedencia y ofrece dos modos de lectura](https://github.com/maehr/pdf2md/blob/0568b71fc82ddb39f71a43a3ae7989730557a44d/README.md#engine-selection). El beneficio práctico de pdf2md-ocr aparece cuando hay que justificar el resultado y mantener varias entregas.

| Operación | maehr/pdf2md 0.3.0 | pdf2md-ocr 1.0.0 |
|---|---|---|
| Leer un PDF mixto | `fast` elige entre lectura nativa y Docling. `best` usa Granite Docling con MLX en páginas con contenido. | Elige por página y puede repetir lecturas débiles. También permite forzar un modelo visual. |
| Trabajar con una colección | La interfaz de conversión recibe un PDF y un destino por ejecución. | Acepta carpetas, conserva subcarpetas y omite salidas al día. Se pueden generar texto e imágenes en una misma lectura. |
| Tratar los márgenes | [Elimina encabezados, pies y números de página repetidos cuando los identifica](https://github.com/maehr/pdf2md/blob/0568b71fc82ddb39f71a43a3ae7989730557a44d/README.md#fidelity-limits). | `--include-margins` conserva los reconocidos. Sirve para cotejar un folio o una nota al pie. |
| Entregar al asistente | [MCP para convertir y preparar Markdown para voz](https://github.com/maehr/pdf2md/blob/0568b71fc82ddb39f71a43a3ae7989730557a44d/README.md#local-mcp-server). | [MCP para buscar citas, consultar celdas y revisar pendientes](MCP.md), incluso en una colección de solo lectura. |
| Verificar antes de entregar | Puedes pasar su salida con `--preserve-pages --split none` a este proyecto. | `--audit` contrasta datos por página. `--fail-on` permite bloquear una entrega hasta resolver avisos de la gravedad elegida. |

Si ya tienes una conversión útil, consérvala. Puedes añadir esta comprobación sin repetir la lectura.

```sh
pdf2md-ocr --input informe.pdf --audit informe.md --check-paragraphs \
  --visual-review --export-json --fail-on critical --output control
```

Para escaneos sin texto aprovechable añade una transcripción independiente con `--reference`. Si faltan páginas, rótulos o evidencia, revisa la cobertura antes de confiar en un resultado sin avisos.

## Qué muestran las mediciones

En las [60 páginas ficticias en español](EVALUACION.md#comparación-automática) se midieron 180 datos y 72 cantidades en tablas sencillas. Los resultados son previos a la revisión.

| Conversor | Datos correctos | Celdas correctas | Errores en 3.027 palabras del cuerpo |
|---|---:|---:|---:|
| pdf2md-ocr 1.0.0 | 180/180 | 68/72 | 4 |
| pdf2md-ocr 0.7.0 | 180/180 | 4/72 | 56 |
| maehr/pdf2md `fast` | 180/180 | 4/72 | 56 |
| maehr/pdf2md `best` | 177/180 | 72/72 | 49 |
| Docling con Apple Vision | 179/180 | 4/72 | 58 |

**Para convertir de una vez las tablas de este ejemplo**, `best` obtuvo el mejor resultado. A cambio, omitió un monto en una página, cambió un folio y leyó mal una palabra de un plazo. Si prefieres aligerar la lectura y eliminar márgenes, `fast` puede ser una buena opción. En todo el cuerpo fuera de las páginas de tablas, `fast` y pdf2md-ocr obtuvieron el mismo resultado. El diseño de las doce tablas se repite y favorece a los métodos que lo interpretan bien.

**Para comprobar la entrega**, pdf2md-ocr localizó las cuatro cantidades mal situadas de su propia salida y las 68 de `fast` usando el PDF, sin transcripción adicional. Para localizar los tres datos de texto de `best` se usó una referencia. Cuando una fila tiene todos sus valores pero se contradice con el PDF, se conserva hasta la revisión. Tras comprobar dos filas y aplicar las decisiones, [las 72 cantidades quedaron en su lugar](EVALUACION.md#del-aviso-a-la-corrección).

Dos ejemplos permiten valorar el resultado sin depender del resumen.

- **Una salida sin editar.** En el [Markdown de `fast`](benchmarks/es/resultados/final/maehr/faros.md), la fila «Borde norte» se lee «norte | 83 | Borde 101». En la [salida de 1.0.0](benchmarks/es/resultados/final/local/faros.md) y en la [de `best`](benchmarks/es/resultados/final/best/faros.md) se puede comprobar la relación correcta con las columnas. [Cómo revisar el archivo de `fast`](docs/USO.md#revisar-una-tabla-sin-transcripción).
- **Un plazo en una página nueva.** El [original de Oficios](benchmarks/es/confirmacion/pdf/oficios.pdf#page=1) indica siete días hábiles. La [salida de `best`](benchmarks/es/resultados/confirmacion/best/oficios.md) dice «7 días hÆbiles». Revisa la [salida de 1.0.0](benchmarks/es/resultados/confirmacion/local/oficios.md) y la [referencia](benchmarks/es/confirmacion/reference/oficios.md).

**Qué límites tiene la evidencia.** Las primeras 40 páginas sirvieron para desarrollo. La [primera reserva de diez](EVALUACION.md#qué-ocurrió-en-la-primera-reserva) sacó a la luz seis celdas sin aviso específico. Tras corregir ese fallo, se usaron diez páginas nuevas. En ellas `best` y 1.0.0 situaron bien las 12 cantidades. No hay una validación humana independiente. En los [19 PDF locales](EVALUACION.md#prueba-de-funcionamiento-con-los-19-pdf-locales) solo fue posible contrastar celdas en dos de 96 tablas. Para documentos complejos, revisa siempre el original y qué parte quedó sin verificar.

Si quieres comprobar los recuentos, ejecuta `python benchmarks/replay.py` en la copia instalada del proyecto. Puedes consultar [las lecturas y los resultados por grupo](benchmarks/es/resultados/README.md) y [repetir las conversiones](EVALUACION.md#repetir-las-conversiones).
