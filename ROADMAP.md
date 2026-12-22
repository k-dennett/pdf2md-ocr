# Hoja de ruta de pdf2md-ocr

El objetivo es mantener colecciones de PDF en Markdown en un Mac, detectar pérdidas de contenido y facilitar la comprobación de los datos contra el original. Las primeras pruebas se centran en documentos en español, incluidos formularios, circulares y tablas.

**Versión publicada · 0.6.0. En preparación · 0.7.0.** Las versiones siguientes indican prioridades propuestas. Los resultados de las pruebas pueden cambiar el orden. Consulta el [historial de cambios](CHANGELOG.md) para conocer las funciones disponibles.

## 0.2.0 · Revisión y recuperación de contenido

- [x] Leer directamente PDF sencillos o elegir entre tres modelos de OCR local.
- [x] Generar las versiones de texto y con imágenes, revisar cada página y guardar un informe por formato cuando se solicite.
- [x] Marcar las páginas del PDF y permitir incluir encabezados y pies de página.
- [x] Recuperar texto con un segundo modelo cuando haya indicios de omisión o repetición. Conservar la primera lectura si la segunda falla o la mejora es dudosa.
- [x] Conservar recortes de tablas y formularios difíciles de reconstruir. Mejorar firmas, títulos, leyendas, listas y notas al pie.
- [x] Validar el paquete instalado y comprobar la reutilización de los resultados anteriores.

[Cómo revisar una conversión](README.md#revisar-el-resultado) · [Cómo probar los modelos](CONTRIBUTING.md#comparar-los-modelos)

## 0.3.0 · Lectura por página y reanudación

- [x] Distinguir texto sencillo, diseño complejo con texto aprovechable, escaneos y páginas en blanco. Evaluar Docling sin OCR y Apple Vision antes de recurrir a un modelo visual.
- [x] Mostrar en la vista previa cuántas páginas irían a cada método. Admitir páginas sueltas y rangos combinados.
- [x] Guardar avances por bloques y reanudar una conversión interrumpida. Compartir la lectura entre las dos versiones de Markdown.

**Cómo comprobarlo.** Interrumpir un PDF mixto y reanudarlo. Verificar que cada página seleccionada aparezca una vez, en orden, y que los bloques completos se reutilicen. Comparar tiempo, memoria y errores de lectura con la versión 0.2.0.

[Cómo se lee cada página](README.md#cómo-se-lee-cada-página) · [Cómo reanudar](README.md#reanudar-una-conversión) · [Cómo comparar versiones](CONTRIBUTING.md#comparar-versiones)

**Límite de la reanudación.** Al reanudar se vuelve a leer el bloque incompleto.

## 0.4.0 · Discrepancias en datos críticos

- [x] Contrastar artículos, folios, resoluciones exentas, fechas, plazos, nombres identificados, porcentajes y montos por página. Admitir una segunda lectura o una transcripción de referencia sin repetir la conversión.
- [x] Revisar las cifras de tablas editables por fila y columna cuando ambas lecturas permiten identificarlas. Distinguir los recortes de referencia y las tablas pendientes de revisión manual.
- [x] Conservar la primera lectura ante un desacuerdo sobre un dato ya leído. Mostrar los valores en un informe local opcional y señalar la falta de referencia por página.
- [x] Incorporar ejemplos ficticios en español y medir aciertos, omisiones y falsas alarmas en cada ejecución de las pruebas.

**Cómo comprobarlo.** Detectar el cambio del artículo 15 al 16, de 30 a 20 días y de $1.500.000 a $150.000. Intercambiar 25 y 75 entre filas y columnas. Omitir un párrafo con un plazo o moverlo a otra página. Verificar que cambiar el formato de una fecha o reordenar filas completas conserve los valores.

[Cómo comprobar datos críticos](README.md#comprobar-datos-críticos) · [Casos reproducibles y resultados](CONTRIBUTING.md#evaluar-la-detección-de-discrepancias)

**Límites actuales.** Las dos lecturas pueden compartir un error. Un recorte por sí solo no permite comprobar las celdas. Queda pendiente reconocer pérdidas de párrafos sin datos críticos.

## 0.5.0 · Revisión visual y correcciones

- [x] Indicar por página el grado de confianza y la gravedad de los avisos. Explicar qué se pudo contrastar y separar la falta de evidencia de un desacuerdo. Validar el orden de prioridad con errores conocidos.
- [x] Abrir un informe HTML local con el recorte original, las lecturas y el motivo de cada aviso. Filtrar pendientes por gravedad.
- [x] Confirmar o corregir el dato y conservar las decisiones al regenerar contenido que no cambió.

**Cómo comprobarlo.** Resolver un desacuerdo, repetir la conversión y comprobar que la corrección se mantiene. Si cambia la fuente, pedir una nueva revisión del fragmento afectado.

[Cómo revisar y corregir](README.md#revisión-visual-y-correcciones) · [Pruebas de revisión visual](CONTRIBUTING.md#probar-la-revisión-visual)

**Límites actuales.** Cuando la ubicación es ambigua, se muestra la página completa. Si cambia la imagen de la página original, se vuelven a comprobar sus decisiones. La confianza describe los datos comparables y no garantiza la transcripción completa.

## Próximas mejoras de conversión y evaluación

- [ ] **Tablas de varias páginas.** Reconocer encabezados repetidos y filas partidas, conservar la página de origen y pedir revisión si cambian las columnas. Probar tablas contiguas sin relación para evitar uniones incorrectas.
- [ ] **Evaluación automática en español.** Ampliar las pruebas de 0.4.0 con PDF y transcripciones revisadas, incluidos párrafos omitidos y desplazados. Comparar por versión los errores en el texto, las celdas y los datos críticos, además de los avisos injustificados.
- [ ] **Tiempo y memoria en documentos pequeños.** Reducir el coste de iniciar varios motores en una misma conversión. Medir arranque, tiempo total y memoria máxima en los mismos documentos de una a cinco páginas y comprobar que se conserva la calidad.

## 0.6.0 · Procedencia y exportación

- [x] Vincular párrafos, tablas y figuras con el documento, la página y, cuando esté disponible, la zona del PDF.
- [x] Publicar un formato JSON documentado y un resumen de las revisiones de toda la colección.

**Cómo comprobarlo.** Localizar una cita y una celda de tabla en el PDF a partir de la exportación. Identificar los elementos cuya ubicación sea incierta.

[Cómo consultar el JSON](EXPORT.md) · [Prueba con los 19 PDF](CONTRIBUTING.md#probar-la-trazabilidad)

**Límites actuales.** Los escaneos sin texto digital conservan la referencia de página. Las tablas que se extienden por varias páginas se identifican por separado. Si solo se localizaron algunas celdas, consulta sus zonas individuales.

## 0.7.0 · Integración con asistentes

- [x] Ofrecer un servidor MCP local y opcional para convertir y consultar documentos de una carpeta autorizada.
- [x] Entregar fragmentos con sus referencias y avisos pendientes para su uso en bases de conocimiento.

**Cómo comprobarlo.** Recuperar una cita con su página y comprobar que las solicitudes fuera de la carpeta autorizada se rechacen. Mantener la conversión por terminal independiente del servidor.

[Conectar un asistente](MCP.md) · [Prueba con los 19 PDF](CONTRIBUTING.md#probar-el-servidor-mcp)

**Límites actuales.** La búsqueda es literal y cubre las páginas exportadas o convertidas en la sesión. Las conversiones del asistente son temporales. Para conservarlas, usa la terminal.

## 1.0.0 · Estabilidad y evaluación reproducible

- [ ] Publicar una evaluación en español con referencias revisadas a mano, datos públicos o ficticios y ejemplos que se puedan redistribuir.
- [ ] Documentar compatibilidad, actualización, limitaciones y recuperación ante interrupciones.

**Cómo comprobarlo.** Partir de 50 páginas repartidas entre documentos digitales, escaneos difíciles, formularios, tablas numéricas y páginas con notas o firmas. Reservar una parte para la evaluación final. Medir por separado cuerpo y márgenes, exactitud por celda, errores críticos sin aviso, utilidad de las alertas, tiempo de revisión, tiempo de conversión y memoria.
