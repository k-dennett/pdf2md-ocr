# Historial de cambios

## Mantenimiento posterior a 1.0.0

- El [README en español](README.md) reúne los primeros pasos. La [guía de uso](docs/USO.md) conserva los ejemplos avanzados. Las instrucciones para contribuir se reúnen en [una sola sección](CONTRIBUTING.md#proponer-y-revisar-cambios).
- [Preparación de la validación humana](VALIDACION.md) con un cotejo independiente y cuatro turnos para comparar la revisión manual y la asistida. Los resultados humanos siguen pendientes.
- [Demostración de una corrección](README.md#probar-la-revisión-en-cinco-páginas), [canal privado de seguridad](SECURITY.md), formularios de GitHub y revisión de dependencias con Dependabot.
- [Criterios de mantenimiento de 1.0.x](ROADMAP.md) e indicaciones para distinguir la instalación desde GitHub del proyecto homónimo de PyPI.

## 1.0.0 — 22 de diciembre de 2026

- [Evaluación reproducible en español](EVALUACION.md) con 60 páginas ficticias, transcripciones, errores conocidos y comparación por versión. Los [resultados frente a Docling y maehr/pdf2md](COMPARACION.md) se pueden comprobar sin descargar modelos.
- Revisión de Markdown existente en Mac y Linux. Se aceptan las marcas de página completa de maehr/pdf2md. `--check-paragraphs` busca posibles omisiones y traslados. `--fail-on` permite detener una entrega por pendientes sin resolver.
- Comprobación de columnas numéricas con el PDF digital y realineación conservadora al convertir. El informe y el JSON indican posibles continuaciones de tablas entre páginas.
- Lectura rápida de páginas digitales sencillas y protección ante cambios del PDF o de los archivos de salida durante la conversión.
- Cronómetro opcional en el informe visual y [guía de actualización, límites y recuperación](COMPATIBILIDAD.md). Se conservan los formatos de colección y decisiones de 0.7.0.
- Los filtros de pendientes del visor cuentan cada página una vez, por la prioridad más alta sin resolver, igual que el resumen y MCP.

## 0.7.0 — 22 de diciembre de 2026

- [Servidor MCP local opcional](MCP.md) para consultar una carpeta de PDF desde un asistente. El modo de solo lectura permite usar una colección ya revisada.
- Búsqueda de citas, lectura por página, consulta de celdas y lista de pendientes por prioridad. Cada fragmento incluye su procedencia, confianza y avisos.
- Conversión temporal a Markdown de documentos completos o páginas seleccionadas. Las consultas dan preferencia a las páginas revisadas y conservan sus correcciones.

## 0.6.0 — 22 de diciembre de 2026

- [Trazabilidad y exportación JSON](EXPORT.md) con `--audit` y `--export-json`. Cada párrafo, tabla, celda y figura conserva su documento y página. Las ubicaciones ambiguas se señalan para revisión.
- [Ejemplo para localizar una cita o una celda](examples/locate.py) y guardar el recorte del PDF original.
- Nuevo informe `REVISIONES.md` con pendientes por prioridad, confirmaciones, correcciones y decisiones que requieren otra revisión. Usa `--apply-review` para incluir las decisiones guardadas en el navegador.

## 0.5.0 — 22 de diciembre de 2026

- [Revisión visual sin conexión](docs/USO.md#revisión-visual-y-correcciones) con `--audit` y `--visual-review`. Permite filtrar avisos por gravedad, documento y página, ampliar el original y consultar ambas lecturas junto al recorte cuando se puede localizar el dato.
- Indicador de confianza por página y motivo de la revisión. Los informes distinguen las discrepancias, la falta de datos comparables y las páginas en blanco o decorativas.
- Confirmación y corrección manual con opción de reabrir cada aviso. Descarga una copia del Markdown desde el navegador o exporta las decisiones y usa `--apply-review` para aplicarlas a la colección. Si cambia la evidencia, el dato queda pendiente de revisión.

## 0.4.0 — 22 de diciembre de 2026

- [Revisión de datos críticos](docs/USO.md#comprobar-datos-críticos) con `--audit` para un Markdown o una colección, incluidas las ediciones manuales. Usa el texto del PDF o una segunda lectura aportada con `--reference`.
- Informes locales con enlaces al PDF, valores por página, diferencias en artículos, folios, resoluciones exentas, fechas, plazos, nombres, porcentajes y montos, y páginas sin referencia legible.
- Comparación de celdas por fila y columna. Los recortes y las tablas sin correspondencia se señalan para revisión manual.
- Protección de la primera lectura cuando un segundo intento pierde una tabla, no aporta texto o discrepa sobre un dato existente. Comprueba los archivos pendientes con `--dry-run` antes de repetir conversiones de versiones anteriores.
- [Prueba reproducible en español](CONTRIBUTING.md#evaluar-la-detección-de-discrepancias) con errores deliberados y controles sin cambios de valor.

## 0.3.0 — 22 de diciembre de 2026

El modo automático elige cómo leer cada página. Antes de regenerar archivos editados, consulta las [instrucciones de actualización a 0.3.0](https://github.com/k-dennett/pdf2md-ocr/blob/v0.3.0/README.md#actualizar-a-la-versión-030).

- El texto sencillo se extrae directamente. Docling analiza tablas y columnas con texto digital. Apple Vision lee escaneos y el modelo visual elegido interviene si hace falta. Las páginas en blanco conservan su número.
- `--dry-run` muestra cuántas páginas se prevén por método. `--quality-report` indica cuál se usó en cada página.
- `--pages 1,3,7-10` permite combinar páginas y rangos. Cada página aparece una vez y en el orden del PDF.
- Para [reanudar una conversión](docs/USO.md#reanudar-una-conversión), repite el comando sin `--force`. Se guarda el avance cada ocho páginas seleccionadas. Ajusta la frecuencia con `--block-size`.
- Las dos versiones de Markdown comparten la lectura. Si interrumpes la conversión, los archivos anteriores se conservan mientras se completa la selección.
- Se conserva el texto reconocido dentro de figuras. Si el lector une contenido de dos páginas, el programa puede volver a leerlas por separado. El informe avisa cuando detecta importes separados de sus rótulos.

## 0.2.0 — 22 de diciembre de 2026

Esta versión añade [revisión por página](docs/USO.md#revisar-el-resultado) y una segunda lectura opcional para recuperar texto. Si vienes de la 0.1.0, consulta las [instrucciones de actualización a 0.2.0](https://github.com/k-dennett/pdf2md-ocr/blob/v0.2.0/README.md#actualizar-desde-la-versión-010) antes de regenerar documentos.

### Revisión y segunda lectura

- Revisión automática por página con avisos de repeticiones, posibles cortes, texto escaso e imágenes negras o blancas. Los avisos guardados vuelven a mostrarse al omitir archivos al día, incluso con `--dry-run`.
- Informe de revisión por formato con `--quality-report` y marcas de página opcionales en el Markdown con `--page-markers`.
- Opción `--include-margins` para conservar encabezados y pies de página reconocidos. Avisos de zonas visibles sin reconocimiento y tablas que no llegaron al Markdown.
- [Segunda lectura opcional](docs/USO.md#recuperar-texto-con-un-segundo-modelo) con `--fallback-model` para recuperar texto en páginas con avisos. El informe indica qué cambió y qué falta revisar.
- Con `--fallback-model`, Granite y SmolDocling pueden interrumpir una lectura que repite la misma línea en el mismo lugar para que el segundo modelo revise la página. El informe y `--verbose` muestran cuánto tardó cada lectura.

### Tablas, imágenes y estructura

- Detección más rápida de cuadrículas. El informe agrupa los avisos de una tabla y su recorte, distingue los recortes de referencia y retira el aviso de margen omitido cuando se recupera el texto completo.
- Recuperación de títulos omitidos cerca de formularios y reconocimiento de apartados para el índice del visor. El informe indica en qué páginas se recuperó texto y en cuáles solo se ajustó el formato.
- Ampliación de los recortes de firmas cuando los trazos continúan por arriba y por abajo. Se conservan los píxeles originales, incluido el texto que cruza la firma.
- Formularios numerados con rótulos de celdas combinadas sin duplicar. La versión con imágenes añade el recorte cuando está disponible y puede mostrarlo en lugar de una tabla con filas repetidas que contradice la cuadrícula original. La versión de texto conserva la transcripción.
- Recuperación de leyendas numeradas, niveles de listas, viñetas simples y superíndices para notas al pie. El informe identifica las páginas con cambios de formato.
- Si una columna repite la misma etiqueta en casi todas las filas, la versión con imágenes intenta conservar también la tabla original.
- Recuperación de tablas incompletas y cuadrículas omitidas como imágenes en `with-images/`, con aviso por página y conservación del texto reconocido.
- Margen adaptable para figuras y firmas, con avisos de posibles bordes cortados. Se conservan las leyendas y se omiten etiquetas automáticas como «Bar chart».
- Corrección de recortes desplazados o negros al incrustar imágenes con Granite Docling y SmolDocling.

### Conversión y preparación del Mac

- La versión 0.2.0 incluyó la guía en español, su traducción al inglés y [recomendaciones para Mac de 8, 16 y 24 GB o más](README.md#qué-modelo-elegir).
- Ayuda, diagnóstico y progreso de la conversión en español.
- Selección entre Unlimited-OCR 2, Granite Docling 258M y SmolDocling 256M con `--model`.
- Consulta de modelos con `--list-models` y descarga anticipada con `--download-model`.
- Lectura automática de PDF con texto sencillo. Usa `--mode ocr` para procesar todas las páginas seleccionadas con el modelo.
- Vista previa del método de conversión por archivo. Al cambiar de modelo se actualizan las versiones de OCR solicitadas.
- [Prueba en español](CONTRIBUTING.md#comparar-los-modelos) con tiempos, consumo de memoria y diferencias de lectura. Permite comparar la salida predeterminada con la que incluye encabezados y pies.

### Fiabilidad

- Si faltan páginas del rango o se repiten en el resultado de lectura, se avisa del error y se conservan las salidas anteriores.
- Las marcas de página conservan la sangría y los espacios de los saltos de línea en Markdown.
- Una revisión guardada con datos inválidos se trata como no disponible y permite continuar el lote.
- Pruebas del paquete instalado en macOS con Apple Silicon, además de las pruebas ligeras en Ubuntu.

## 0.1.0 — 17 de diciembre de 2026

Primera versión pública para Mac con Apple Silicon, macOS 14 o posterior y Python 3.12.

- Conversión de PDF y carpetas con Docling y Unlimited-OCR 2.
- Markdown de texto y con imágenes en una sola pasada.
- Selección de páginas, vista previa y regeneración opcional.
- Detección de PDF modificados y de versiones pendientes.
- Diagnóstico del equipo, progreso y manejo de errores por documento.
- PDF de ejemplo en español, resultado en Markdown, guías y pruebas automatizadas.
