# Hoja de ruta de pdf2md-ocr

El objetivo es mantener colecciones de PDF en Markdown en un Mac, detectar pérdidas de contenido y facilitar la comprobación de los datos contra el original. Las primeras pruebas se centran en documentos en español, incluidos formularios, circulares y tablas.

**Versión en preparación · 0.3.0.** Las versiones siguientes indican prioridades propuestas. Los resultados de las pruebas pueden cambiar el orden. Consulta el [historial de cambios](CHANGELOG.md) para conocer las funciones disponibles.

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

**Límites actuales.** Al reanudar se vuelve a leer el bloque incompleto. Dos lecturas pueden discrepar sobre una cifra sin generar un aviso. Comprueba los datos críticos en el PDF.

## 0.4.0 · Discrepancias en datos críticos

- [ ] Contrastar referencias a artículos, folios, fechas, plazos, nombres, porcentajes y montos cuando existan lecturas independientes.
- [ ] Revisar la asociación entre cada cifra y sus encabezados de fila y columna. Diferenciar tablas editables de recortes de referencia.
- [ ] Conservar la lectura original y señalar los desacuerdos para revisión.

**Cómo comprobarlo.** Detectar un artículo que cambia de 15 a 16, un plazo que cambia de 30 a 20 días y el intercambio de 25 y 75 entre filas. Comprobar también casos sin cambios. Medir errores que pasan sin aviso y falsas alarmas.

## 0.5.0 · Revisión visual y correcciones

- [ ] Abrir un informe HTML local con el recorte original, las lecturas y el motivo de cada aviso. Filtrar pendientes por gravedad.
- [ ] Confirmar o corregir el dato y conservar las decisiones al regenerar contenido que no cambió.

**Cómo comprobarlo.** Resolver un desacuerdo, repetir la conversión y comprobar que la corrección se mantiene. Si cambia la fuente, pedir una nueva revisión del fragmento afectado.

## 0.6.0 · Procedencia y exportación

- [ ] Vincular párrafos, tablas y figuras con el documento, la página y, cuando esté disponible, la zona del PDF.
- [ ] Publicar un formato JSON documentado y un resumen de las revisiones de toda la colección.

**Cómo comprobarlo.** Localizar una cita y una celda de tabla en el PDF a partir de la exportación. Identificar los elementos cuya ubicación sea incierta.

## 0.7.0 · Integración con asistentes

- [ ] Ofrecer un servidor MCP local y opcional para convertir y consultar documentos de una carpeta autorizada.
- [ ] Entregar fragmentos con sus referencias y avisos pendientes para su uso en bases de conocimiento.

**Cómo comprobarlo.** Recuperar una cita con su página y comprobar que las solicitudes fuera de la carpeta autorizada se rechacen. Mantener la conversión por terminal independiente del servidor.

## 1.0.0 · Estabilidad y evaluación reproducible

- [ ] Publicar una evaluación en español con referencias revisadas a mano, datos públicos o ficticios y ejemplos que se puedan redistribuir.
- [ ] Documentar compatibilidad, actualización, limitaciones y recuperación ante interrupciones.

**Cómo comprobarlo.** Partir de 50 páginas repartidas entre documentos digitales, escaneos difíciles, formularios, tablas numéricas y páginas con notas o firmas. Reservar una parte para la evaluación final. Medir por separado cuerpo y márgenes, exactitud por celda, errores críticos sin aviso, utilidad de las alertas, tiempo de revisión, tiempo de conversión y memoria.
