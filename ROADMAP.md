# Hoja de ruta de pdf2md-ocr

El objetivo es obtener y mantener colecciones de PDF en Markdown, detectar pérdidas de contenido y comprobar cifras o citas frente al original. La conversión se ejecuta en Mac con Apple Silicon. La revisión de los archivos existentes funciona también en Linux.

**[1.0.0 estable](https://github.com/k-dennett/pdf2md-ocr/releases/tag/v1.0.0) · En mantenimiento.** Se completó el desarrollo previsto hasta 1.0.0. El repositorio sigue abierto para [informes de errores y propuestas](CONTRIBUTING.md), [avisos privados de seguridad](SECURITY.md) y mejoras de la documentación.

[Qué se puede comprobar](EVALUACION.md) · [Cuándo elegir este proyecto](COMPARACION.md) · [Cómo actualizar](COMPATIBILIDAD.md) · [Historial de cambios](CHANGELOG.md)

## Mantenimiento de la serie 1.0.x

- Priorizar pérdidas de contenido, correcciones mal aplicadas, problemas de seguridad y fallos de instalación o compatibilidad. Para cada corrección, reproducir el problema con datos ficticios y añadir una prueba.
- Revisar las propuestas de Dependabot para Python y GitHub Actions. Comprobar la instalación, las pruebas en Mac y Linux y los resultados de referencia antes de integrar cambios. Publicar parches cuando haya correcciones que entregar.
- Mantener la distribución desde GitHub. El [nombre en PyPI](https://pypi.org/project/pdf2md-ocr/) corresponde a otro proyecto. Si instalar desde GitHub resulta una barrera frecuente, valorar un nombre distinto y probar la instalación y la actualización en entornos limpios.

**Una versión 1.1 solo se planteará ante una necesidad de uso documentada y una prueba que permita medir la mejora.** Por ahora no hay nuevos motores ni interfaces en el plan.

## Validación humana pendiente

La [guía de validación](VALIDACION.md) permite preparar el material sin compartir la colección privada. Estas tareas requieren participantes independientes y se mantienen abiertas durante el mantenimiento.

- [ ] Cotejar las 60 páginas, los 180 datos y las 72 celdas con los PDF. Documentar las diferencias y resolverlas antes de usar las referencias como validadas.
- [ ] Completar los cuatro turnos con y sin visor. Comparar tiempos, aciertos, omisiones, correcciones equivocadas y falsas alarmas.
- [ ] Publicar en [EVALUACION.md](EVALUACION.md) los resultados agregados, los límites del piloto y las mejoras justificadas por las observaciones.

## Hitos completados

### 0.2.0 · Revisión y recuperación de contenido

- [x] Leer directamente PDF sencillos o elegir entre tres modelos de OCR local.
- [x] Generar las versiones de texto y con imágenes, revisar cada página y guardar un informe por formato cuando se solicite.
- [x] Marcar las páginas del PDF y permitir incluir encabezados y pies de página.
- [x] Recuperar texto con un segundo modelo cuando haya indicios de omisión o repetición. Conservar la primera lectura si la segunda falla o la mejora es dudosa.
- [x] Conservar recortes de tablas y formularios difíciles de reconstruir. Mejorar firmas, títulos, leyendas, listas y notas al pie.
- [x] Validar el paquete instalado y comprobar la reutilización de los resultados anteriores.

[Cómo revisar una conversión](README.md#revisar-el-resultado) · [Cómo probar los modelos](CONTRIBUTING.md#comparar-los-modelos)

### 0.3.0 · Lectura por página y reanudación

- [x] Distinguir texto sencillo, diseño complejo con texto aprovechable, escaneos y páginas en blanco. Evaluar Docling sin OCR y Apple Vision antes de recurrir a un modelo visual.
- [x] Mostrar en la vista previa cuántas páginas irían a cada método. Admitir páginas sueltas y rangos combinados.
- [x] Guardar avances por bloques y reanudar una conversión interrumpida. Compartir la lectura entre las dos versiones de Markdown.

**Cómo comprobarlo.** Interrumpir un PDF mixto y reanudarlo. Verificar que cada página seleccionada aparezca una vez, en orden, y que los bloques completos se reutilicen. Comparar tiempo, memoria y errores de lectura con la versión 0.2.0.

[Cómo se lee cada página](README.md#cómo-se-lee-cada-página) · [Cómo reanudar](README.md#reanudar-una-conversión) · [Cómo comparar versiones](CONTRIBUTING.md#comparar-versiones)

**Límite de la reanudación.** Al reanudar se vuelve a leer el bloque incompleto.

### 0.4.0 · Discrepancias en datos críticos

- [x] Contrastar artículos, folios, resoluciones exentas, fechas, plazos, nombres identificados, porcentajes y montos por página. Admitir una segunda lectura o una transcripción de referencia sin repetir la conversión.
- [x] Revisar las cifras de tablas editables por fila y columna cuando ambas lecturas permiten identificarlas. Distinguir los recortes de referencia y las tablas pendientes de revisión manual.
- [x] Conservar la primera lectura ante un desacuerdo sobre un dato ya leído. Mostrar los valores en un informe local opcional y señalar la falta de referencia por página.
- [x] Incorporar ejemplos ficticios en español y medir aciertos, omisiones y falsas alarmas en cada ejecución de las pruebas.

**Cómo comprobarlo.** Detectar el cambio del artículo 15 al 16, de 30 a 20 días y de $1.500.000 a $150.000. Intercambiar 25 y 75 entre filas y columnas. Omitir un párrafo con un plazo o moverlo a otra página. Verificar que cambiar el formato de una fecha o reordenar filas completas conserve los valores.

[Cómo comprobar datos críticos](README.md#comprobar-datos-críticos) · [Casos reproducibles y resultados](CONTRIBUTING.md#evaluar-la-detección-de-discrepancias)

**Límites actuales.** Las dos lecturas pueden compartir un error. Un recorte por sí solo no permite comprobar las celdas. Desde 1.0.0, `--check-paragraphs` también busca omisiones o traslados de prosa extensa. Las frases breves y los pasajes repetidos requieren revisión manual.

### 0.5.0 · Revisión visual y correcciones

- [x] Indicar por página el grado de confianza y la gravedad de los avisos. Explicar qué se pudo contrastar y separar la falta de evidencia de un desacuerdo. Validar el orden de prioridad con errores conocidos.
- [x] Abrir un informe HTML local con el recorte original, las lecturas y el motivo de cada aviso. Filtrar pendientes por gravedad.
- [x] Confirmar o corregir el dato y conservar las decisiones al regenerar contenido que no cambió.

**Cómo comprobarlo.** Resolver un desacuerdo, repetir la conversión y comprobar que la corrección se mantiene. Si cambia la fuente, pedir una nueva revisión del fragmento afectado.

[Cómo revisar y corregir](README.md#revisión-visual-y-correcciones) · [Pruebas de revisión visual](CONTRIBUTING.md#probar-la-revisión-visual)

**Límites actuales.** Cuando la ubicación es ambigua, se muestra la página completa. Si cambia la imagen de la página original, se vuelven a comprobar sus decisiones. La confianza describe los datos comparables y no garantiza la transcripción completa.

### Mejoras de conversión y evaluación incorporadas en 1.0.0

- [x] **Tablas de varias páginas.** Señalar posibles continuaciones por encabezados repetidos, filas partidas o cambios de columnas. Los datos conservan la página de origen. Las pruebas incluyen tablas contiguas sin relación. [Cómo interpretar los enlaces](EXPORT.md#formato-de-la-versión-1).
- [x] **Evaluación automática en español.** Comparar texto, celdas y datos críticos entre versiones. Detectar posibles omisiones y traslados de prosa. Medir errores sin aviso y falsas alarmas en ejemplos con respuesta conocida.
- [x] **Tiempo y memoria en documentos pequeños.** Evitar iniciar el análisis de diseño en texto digital sencillo cuando coinciden las líneas y su orden. Comparar ambas salidas byte por byte con 0.7.0 en documentos de una a cinco páginas.

### 0.6.0 · Procedencia y exportación

- [x] Vincular párrafos, tablas y figuras con el documento, la página y, cuando esté disponible, la zona del PDF.
- [x] Publicar un formato JSON documentado y un resumen de las revisiones de toda la colección.

**Cómo comprobarlo.** Localizar una cita y una celda de tabla en el PDF a partir de la exportación. Identificar los elementos cuya ubicación sea incierta.

[Cómo consultar el JSON](EXPORT.md) · [Prueba con los 19 PDF](CONTRIBUTING.md#probar-la-trazabilidad)

**Límites actuales.** Los escaneos sin texto digital conservan la referencia de página. Las tablas que se extienden por varias páginas se mantienen por separado y pueden incluir un enlace de continuidad. Si solo se localizaron algunas celdas, consulta sus zonas individuales.

### 0.7.0 · Integración con asistentes

- [x] Ofrecer un servidor MCP local y opcional para convertir y consultar documentos de una carpeta autorizada.
- [x] Entregar fragmentos con sus referencias y avisos pendientes para su uso en bases de conocimiento.

**Cómo comprobarlo.** Recuperar una cita con su página y comprobar que las solicitudes fuera de la carpeta autorizada se rechacen. Mantener la conversión por terminal independiente del servidor.

[Conectar un asistente](MCP.md) · [Prueba con los 19 PDF](CONTRIBUTING.md#probar-el-servidor-mcp)

**Límites actuales.** La búsqueda es literal y cubre las páginas exportadas o convertidas en la sesión. Las conversiones del asistente son temporales. Para conservarlas, usa la terminal.

### 1.0.0 · Estabilidad y evaluación reproducible

- [x] Incluir una [evaluación reproducible en español](EVALUACION.md) con transcripciones previas a la conversión y ejemplos con errores conocidos. De las 50 páginas ficticias iniciales, 40 sirvieron para desarrollo y 10 para la primera prueba. Se añadieron 10 páginas de confirmación después de corregir un fallo de la primera prueba.
- [x] Documentar [compatibilidad, actualización, límites y recuperación ante interrupciones](COMPATIBILIDAD.md).

**Cómo comprobarlo.** Ejecuta `python benchmarks/critical.py`, `python benchmarks/known.py` y `python benchmarks/replay.py`. Sigue la [guía de evaluación](EVALUACION.md) para medir por separado cuerpo, márgenes, celdas, errores sin aviso, utilidad de las alertas, tiempo de revisión, tiempo de conversión y memoria.

**Alcance de la revisión.** El asistente cotejó las referencias con las páginas renderizadas. La [prueba con personas](VALIDACION.md) sigue pendiente. Los datos de la colección privada de 19 PDF se informan por separado.
