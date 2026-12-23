# Guía de uso de pdf2md-ocr

[Inicio e instalación](../README.md#instalación) · [Convertir carpetas](#convertir-una-carpeta-o-elegir-páginas) · [Reanudar](#reanudar-una-conversión) · [Comprobar datos](#comprobar-datos-críticos) · [Corregir](#revisión-visual-y-correcciones) · [Solución de problemas](#si-algo-falla)

Ejecuta los comandos desde la raíz del repositorio. La conversión requiere un Mac con Apple Silicon. Si ya tienes el Markdown, puedes [probar la revisión](#revisar-una-tabla-sin-transcripción) también en Linux.

## Instalar con uv

Si tienes [uv](https://docs.astral.sh/uv/), puede instalar Python 3.12 por ti. Desde la carpeta que contiene `pyproject.toml`, ejecuta lo siguiente en lugar de crear el entorno con `venv` e instalar con `pip`.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install .
pdf2md-ocr --list-models
```

Para actualizar con uv, usa `uv pip install .` o `uv pip install '.[mcp]'` si utilizas el servidor para asistentes. Al abrir otra terminal, activa el entorno con `source .venv/bin/activate`.

## Conversión en Mac

Empieza con la [primera conversión](../README.md#primera-conversión). Puedes comparar la ficha y el resultado que obtuvo Unlimited-OCR 2 en modo OCR.

<table>
<tr><th>PDF de ejemplo</th><th>Resultado con Unlimited-OCR 2</th></tr>
<tr>
<td width="38%"><a href="../examples/sample.pdf"><img src="../examples/sample.png" alt="Ficha de ciencias con una planta de poroto y una tabla de mediciones" width="260"></a></td>
<td valign="top">

**¿Cuánto creció el poroto?**

En el huerto del curso plantamos un poroto y medimos la altura del tallo cada tres días.

| Día | Altura del tallo | Observación |
|---|---|---|
| 1 | 1,5 cm | Asoma el primer brote. |
| 4 | 4,0 cm | Se abren las dos primeras hojas. |
| 7 | 8,5 cm | Se observan seis hojas. |

[Ver el PDF](../examples/sample.pdf) · [Leer el Markdown completo](../examples/sample.md)

</td></tr>
</table>

Para ver la ficha, ejecuta `open output_markdown/with-images/`. En Finder, haz clic derecho en `sample.md` y elige **Abrir con → FluxMarkdown** u otro visor que muestre imágenes incrustadas. Compara la ilustración de la planta y las tres filas de la tabla con el [PDF original](../examples/sample.pdf).

### Cómo se lee cada página

En `--mode auto`, el modo predeterminado, cada página de un mismo PDF puede seguir un método distinto. Para otros formatos o una selección más amplia de modelos, consulta la [interfaz de línea de comandos de Docling](https://docling-project.github.io/docling/reference/cli/).

| Tipo de página | Primera lectura |
|---|---|
| Texto sencillo | Extrae el texto del PDF directamente. |
| Texto aprovechable con tablas, columnas u otro diseño complejo | Docling analiza el diseño sin OCR. |
| Escaneo o texto dañado | Apple Vision reconoce la página completa en español e inglés. |
| Página sin contenido visible | Conserva el número de página en el informe y en los marcadores, sin aplicar OCR. |
| Fondo liso o decorativo repetido sin texto | Conserva el número y señala «fondo decorativo» en el informe. El fondo se omite en ambos formatos. |

Si una lectura falla o muestra problemas como texto cortado o repetido, el programa puede probar otro método y, en último término, recurrir al [modelo visual elegido](../README.md#qué-modelo-elegir). Por eso la vista previa puede diferir del informe final.

Usa **`--mode ocr`** para aplicar el modelo visual a todas las páginas seleccionadas. Por ejemplo, con 16 GB o más puedes comparar el resultado de Unlimited-OCR 2, el modelo predeterminado, con el de la primera conversión. Con 8 GB añade `--model granite-docling`.

```sh
pdf2md-ocr --input examples/sample.pdf --mode ocr --output prueba-ocr --quality-report
```

### Preparar el Mac para trabajar sin conexión

`--download-model` prepara solo el modelo visual. Para usar el modo automático sin conexión, completa también la [primera conversión](../README.md#primera-conversión) con internet para descargar los modelos de diseño adicionales. Antes de desconectarte, prueba en otra carpeta para que el programa vuelva a leer la ficha.

```sh
pdf2md-ocr --download-model granite-docling
pdf2md-ocr --doctor --model granite-docling
HF_HUB_OFFLINE=1 pdf2md-ocr --input examples/sample.pdf --model granite-docling --output prueba-sin-conexion
```

Indica el mismo `--model` en cada conversión. Si usas `--fallback-model`, descarga también ese modelo con `--download-model`.

## Convertir una carpeta o elegir páginas

```sh
# Revisa los archivos pendientes y cuántas páginas se prevén para cada método.
pdf2md-ocr --input "mis PDF" --model granite-docling --output resultados --dry-run --verbose

# Convierte la carpeta y sus subcarpetas.
pdf2md-ocr --input "mis PDF" --output resultados --model granite-docling

# Guarda solo el texto de las páginas 1, 3 y 7 a 10.
pdf2md-ocr --input informe.pdf --pages 1,3,7-10 --format text --page-markers
```

Sin `--input`, el programa busca PDF en `input_pdfs/`. Usa `--format images` para guardar solo la versión con imágenes o `--format both` para ambas.

**Selección de páginas.** Cuenta desde la primera página del PDF, incluida la portada. Usa `--pages 3` para una sola página o `--pages 2-5` para un rango inclusivo. Puedes combinar rangos y páginas sueltas. Cada página aparece una sola vez y en el orden del PDF. El último ejemplo reúne seis páginas en `output_markdown/text/informe.pages-1,3,7-10.md`.

**Al repetir el comando**, se omiten los resultados al día. Si falta una versión, se genera solo esa. Los archivos pueden reemplazarse si cambias el PDF, el método, cualquiera de los modelos o las opciones `--page-markers` y `--include-margins`. Guarda tus ediciones aparte y usa otro `--output` para comparar versiones. Con `--force` puedes regenerar los resultados solicitados.

## Reanudar una conversión

Si cierras Terminal o detienes el proceso con **Ctrl+C**, repite el mismo comando. Conserva el PDF, la carpeta de salida y las opciones originales. El programa reutiliza los bloques completos y vuelve a leer el bloque interrumpido. El Markdown final se guarda cuando se completa la selección.

Por defecto, se guarda el avance cada **8 páginas seleccionadas**. Para guardar con más frecuencia en un documento lento, elige un bloque menor desde el principio.

```sh
pdf2md-ocr --input informe.pdf --output resultados --block-size 2 --quality-report
```

Si interrumpes este ejemplo durante la página 5, añade `--dry-run` al comando para comprobar que se reutilizarían las cuatro primeras páginas. Quita `--dry-run` para continuar.

**Si empezaste con `--force`, quítalo para reanudar.** Cada vez que usas esa opción se descarta el avance y se vuelve a convertir la selección desde el principio.

## Recuperar texto con un segundo modelo

Si el modelo visual corta el texto, repite una línea o deja zonas sin leer, añade `--fallback-model` con un modelo distinto del principal. En un Mac con 16 GB o más puedes probar esta combinación. Cambia la ruta por la de tu PDF.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output resultados-segunda-lectura \
  --mode ocr --model granite-docling --fallback-model unlimited-ocr-2 \
  --format images --quality-report --page-markers
```

En este ejemplo, Granite procesa el documento y Unlimited-OCR 2 vuelve a leer solo las páginas con indicios de pérdida de texto. El segundo modelo se descarga la primera vez que se necesita.

En modo automático, el segundo modelo también puede revisar páginas donde Docling sin OCR o Apple Vision recuperaron contenido útil pero posiblemente incompleto. Si la lectura queda vacía o falla, el programa prueba primero el siguiente método disponible.

Abre el informe en `resultados-segunda-lectura/reports/with-images/`. En **Segunda lectura** verás qué páginas se intentaron recuperar y el resultado de cada una.

- Si Granite o SmolDocling solo repite una misma línea y deja de avanzar por la página, el programa puede detener esa lectura y pasar la página al segundo modelo. Esto requiere `--fallback-model`.
- Si el segundo modelo recupera el texto completo de un encabezado o pie omitido, el informe lo indica en **Segunda lectura** y retira ese aviso.
- El programa puede añadir párrafos al inicio o al final de una página, o recuperar el texto de una página vacía o atrapada en una repetición. Conserva las imágenes de la primera lectura. Si la mejora es dudosa, mantiene la versión inicial.
- Si falla el segundo modelo, se guarda la primera lectura de las páginas afectadas. Repite el comando para reintentar los bloques pendientes.

## Revisar el resultado

Cada conversión revisa las páginas automáticamente. La terminal avisa si detecta repeticiones, posibles cortes de texto, tablas sin reconstruir o imágenes completamente negras o blancas. En páginas escaneadas también señala zonas visibles que podrían haber quedado fuera del reconocimiento. Una ilustración o un fondo oscuro pueden provocar este aviso.

**Imágenes y formularios.** En `with-images/`, el programa deja un pequeño margen alrededor de cada figura cuando dispone de la página escaneada. Si hay trazos en bordes opuestos del recorte, comprueba que la imagen esté completa. Las leyendas se conservan y se omiten las etiquetas automáticas del modelo, como «Bar chart».

**Firmas.** Si los trazos continúan por arriba y por abajo de una imagen, el programa intenta ampliar el recorte hasta donde terminan. Cuando la firma cruza un párrafo o una lista, también puede verse parte de ese texto en la imagen. Si el informe sigue señalando bordes cortados, consulta el PDF.

**Tablas.** Si una tabla quedó vacía, perdió la mayoría de sus filas o se convirtió en texto suelto, el programa intenta incluir un recorte del PDF. También busca cuadrículas grandes que el OCR haya pasado por alto. Los recortes cuentan como imágenes en el informe.

- Si se leen varios rótulos seguidos de una columna de importes, el modo automático puede probar otro método. Comprueba en el PDF qué monto corresponde a cada fila, aunque se haya repetido la lectura.
- En formularios con filas numeradas en blanco, el OCR puede repetir un rótulo en todas las columnas de una celda combinada. El Markdown muestra ese rótulo una sola vez. Si el informe indica **Formulario editable con recorte de referencia**, compara los rótulos con la imagen que acompaña a la tabla. Pueden contener errores de lectura.
- Si una columna repite el mismo texto en filas casi vacías y la cuadrícula del PDF tiene menos filas, la versión con imágenes puede mostrar solo el recorte de esa tabla. Para consultar también la transcripción dudosa, usa `--format both` y busca el archivo en `text/`.
- Comprueba nombres, cifras, firmas y párrafos cercanos. Una tabla sin bordes o inclinada puede quedar incompleta incluso si aparece una imagen.

**Formato del Markdown.** El OCR recupera leyendas numeradas cuando puede asociarlas a una sola figura o tabla, corrige viñetas duplicadas y agrupa sublistas cuando se repite el mismo patrón. Si identifica una llamada y su nota al pie en la misma página, muestra el número en superíndice en ambas. Busca **Cambios de formato** en el informe para ver dónde se aplicaron estos ajustes.

**Títulos e índice.** Abre el índice del visor para navegar por los apartados. El programa marca como títulos los apartados con letras y subapartados numerados cuando forman una secuencia clara. Si detecta una línea aislada que el OCR omitió cerca de un formulario, vuelve a leer esa zona con el mismo modelo. Añade el título cuando reconoce su numeración y puede ubicar el párrafo siguiente. Al convertir solo unas páginas puede faltar el contexto para reconocer la secuencia.

Este ejemplo convierte un PDF que está fuera del proyecto y guarda solo la versión con imágenes y su informe. Sustituye `$HOME/Documents/Circular.pdf` por la ruta de tu archivo y conserva las comillas.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output resultados \
  --format images \
  --quality-report \
  --page-markers
```

1. Abre la carpeta con `open resultados/`. Consulta `reports/with-images/Circular.revision.md` para identificar las páginas que conviene revisar. En **Comparación por página**, la columna **Método** indica cómo se leyó cada página. Un guion en **Modelo** indica que no hubo una predicción del modelo visual.
2. Abre `with-images/Circular.md` en un editor de texto. Con `--page-markers`, puedes buscar, por ejemplo, `<!-- Página 25 -->`. Estos comentarios conservan la numeración del PDF y son invisibles en la vista renderizada.
3. Compara las páginas señaladas con el PDF. Revisa también nombres, cifras, notas al pie y tablas. **Puede haber omisiones o errores incluso si no aparecen avisos.**

El resumen indica cuántas páginas se reutilizaron al reanudar la conversión y cuánto tardaron la lectura principal, la segunda lectura si se usó y la revisión con el guardado. También puedes consultar estos tiempos en la terminal con `--verbose`.

Si falta un aviso, el título de una figura o una referencia, prueba `--include-margins` con otra carpeta de salida. Incluye los elementos que Docling reconoció como encabezados y pies de página. Puede añadir números de página o repetir títulos.

Al repetir el comando verás los avisos guardados de los archivos que se omiten por estar al día, incluso con `--dry-run`. Si ya hay una revisión guardada, puedes añadir `--quality-report` al comando de conversión para generar el informe sin repetir el OCR. El informe describe la conversión original y no evalúa tus ediciones posteriores.

Durante una conversión nueva, si dos métodos discrepan sobre un dato ya leído, el programa conserva la primera lectura y avisa del tipo de dato en la terminal y en `--quality-report`. Esta protección actúa cuando ya se está repitiendo la lectura de una página. Para contrastar todo el documento, usa `--audit`.

### Comprobar datos críticos

Para revisar una conversión con marcas de página, ejecuta este comando desde la carpeta del proyecto. También sirve si editaste el Markdown. Puedes usar `text/` o `with-images/` de una conversión anterior.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images --output revision
```

Abre **`revision/reports/critical/RESUMEN.md`**. Elige un documento para ver los valores que cambiaron o aparecen en una sola lectura. El número de página enlaza al PDF original. La revisión deja intactos los archivos de entrada. Los informes locales pueden contener nombres y otros datos sensibles.

El programa busca artículos, folios, números de resoluciones exentas, fechas, plazos, nombres con rótulo o tratamiento, porcentajes y montos. Si el Markdown dice «20 días» y la referencia dice «30 días», compara ambos con el PDF antes de decidir cuál usar.

**Escaneos y tablas.** Para revisar una página escaneada o comprobar a qué fila y columna corresponde una cifra, añade una transcripción revisada o una conversión hecha con otro modelo. Por ejemplo, para revisar la ficha de la [primera conversión](../README.md#primera-conversión) con el Markdown de ejemplo como referencia, ejecuta lo siguiente.

```sh
pdf2md-ocr --input examples/sample.pdf --audit output_markdown/text/sample.md \
  --reference examples/sample.md --output revision-ficha
```

- Para varios PDF, indica una carpeta en `--reference` y conserva los nombres y subcarpetas, con extensión `.md`. Para un PDF de varias páginas usa `--page-markers` al convertir. Si transcribes a mano, empieza cada página con `<!-- Página 3 -->` en una línea aparte, cambiando el 3 por el número del PDF. Puedes revisar una selección con `--pages 1,3,7-10`.
- Si falta una referencia para una página, se aprovecha el texto legible del PDF. Esto permite detectar pérdidas al exportar. El texto digital puede compartir errores con el Markdown. Las dos versiones de una misma conversión también comparten la lectura.
- Para tablas numéricas sencillas con rótulos únicos se pueden cotejar las columnas con su posición en el PDF digital. Al convertir, solo se realinean filas mal formadas cuando se conservan todas las cifras. Comprueba cada ajuste en el informe. Para tablas complejas, añade una segunda tabla editable. Revisa a mano las cifras manuscritas, las celdas sin rótulos claros y las tablas que solo aparecen como recortes.
- Si dos tablas parecen continuar entre páginas, el informe del documento enlaza las dos páginas. Una fila partida o un cambio de columnas requiere revisión. Cada celda conserva su página de origen.

### Comprobar Markdown de otro conversor

Conserva las páginas completas. Se aceptan tanto `<!-- Página 3 -->` como `<!-- pdf-page: 3 -->`. Si usas [maehr/pdf2md](https://github.com/maehr/pdf2md), conserva `--preserve-pages --split none`. Luego ejecuta, por ejemplo, el siguiente comando con tus archivos.

```sh
pdf2md-ocr --input informe.pdf --audit informe.md --output control \
  --check-paragraphs --visual-review --export-json --fail-on critical
```

`--check-paragraphs` busca fragmentos largos de prosa omitidos o trasladados a otra página de la selección. Los pasajes breves o repetidos pueden pasar inadvertidos. En escaneos, añade `--reference` para cotejar con otra lectura.

Con `--fail-on critical` se escriben los informes y el programa devuelve **3** si quedan avisos críticos sin resolver. `important` añade los importantes y `any` incluye también los leves. Si la revisión falla o faltan páginas solicitadas, el código es **1**. Consulta los [códigos de salida y límites](../COMPATIBILIDAD.md#automatizar-la-revisión). Una ejecución satisfactoria puede incluir páginas sin datos comparables.

### Revisar una tabla sin transcripción

**Si ya tienes Markdown**, puedes comprobarlo sin convertir de nuevo. En esta [salida de maehr/pdf2md `fast`](../benchmarks/es/resultados/final/maehr/faros.md), el rótulo «Borde norte» acabó repartido entre dos celdas. El siguiente comando compara la tabla con la [página 4 del PDF](../benchmarks/es/final/pdf/faros.pdf#page=4), sin otra transcripción.

```sh
pdf2md-ocr --input benchmarks/es/final/pdf/faros.pdf \
  --audit benchmarks/es/resultados/final/maehr/faros.md --pages 4 \
  --visual-review --export-json --output control-faros --fail-on critical
```

El código de salida **3** es el esperado. Abre `control-faros/reports/critical/index.html`. Encontrarás seis avisos con la fila y columna afectadas. En «Borde norte», el PDF muestra **101** por la tarde y **83** de madrugada. En tablas sin rótulos claros o sin posiciones legibles, el informe indica qué queda por comprobar.

### Revisión visual y correcciones

Para ver el original y las lecturas lado a lado, añade `--visual-review` a la comprobación. Si tienes una segunda lectura, incluye también `--reference`.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --visual-review --output revision
```

Abre **`revision/reports/critical/index.html`** en el navegador. Funciona sin conexión. Conserva la carpeta `pages/` junto al HTML. El informe contiene el texto y las imágenes de los documentos, así que guárdalo en un lugar privado.

1. En **Pendientes**, elige **Crítica** para empezar por las discrepancias y posibles pérdidas de contenido. Cada página aparece según su aviso pendiente más grave. En **Todas** puedes filtrar por cualquier aviso y consultar incluso páginas sin avisos.
2. Comprueba el dato en el recorte. Si no se pudo localizar una zona única, amplía la página o pulsa el nombre del PDF. **Ver cobertura** indica qué se contrastó.
3. Pulsa **Confirmar** para conservar el Markdown o **Corregir** para cambiarlo. Busca o selecciona el fragmento exacto, escribe el texto correcto y pulsa **Guardar corrección**. **Reabrir** permite deshacer esa decisión.
4. **Descargar Markdown** guarda una copia del documento seleccionado. Si usaste `--pages`, incluye solo esas páginas. Para conservar el trabajo de toda la colección, elige **Decisiones → Exportar JSON** antes de cerrar.

Para cronometrar el trabajo, pulsa **Decisiones → Medir revisión**. El reloj se pausa al ocultar la pestaña. Elige **Reanudar** para seguir. Exporta el JSON antes de cerrar para guardar los segundos de la sesión en `review_seconds`.

La **confianza** describe los datos que se pudieron comprobar. Una página con confianza alta aún puede contener errores. La **gravedad** indica qué conviene revisar primero.

| Confianza | Qué se pudo comprobar |
|---|---|
| Alta | Los datos coinciden con otra lectura y no hay avisos. |
| Media | Coinciden con el texto del propio PDF o quedan avisos de menor gravedad. |
| Baja | Hay discrepancias o señales graves de pérdida de contenido. |
| Sin contraste | Falta otra lectura o no se identificaron datos comparables. |
| No aplica | La página está en blanco o solo tiene un fondo decorativo. |

El navegador intenta recordar las decisiones en la misma ruta. Para recuperarlas en otro navegador, usa **Decisiones → Importar JSON**. Para generar las copias después de repetir una conversión, usa las mismas carpetas de entrada y la misma referencia, si la había.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --apply-review decisiones.json --output revision
```

Encontrarás las copias en **`revision/reviewed/`**. El PDF y el Markdown de entrada se conservan intactos. Si cambia la página original o el fragmento comparado, el informe pide revisarlo de nuevo y omite la decisión anterior. Comprueba los avisos pendientes antes de usar las copias.

## Consultar una colección revisada

- [Exporta la colección a JSON](../EXPORT.md#revisar-una-colección) para localizar citas, tablas y figuras. Con `--apply-review decisiones.json` y la misma referencia que usaste al revisar, se incluyen las decisiones compatibles. [Consulta el formato](../EXPORT.md#formato-de-la-versión-1) y el [esquema JSON](../src/pdf2md_ocr/collection.schema.json).
- [Conecta un asistente por MCP](../MCP.md) si quieres consultar los documentos desde otra aplicación. Limita `--root` a la carpeta autorizada. Para consultar la colección sin convertir archivos, usa `--collection` con `--read-only`. El asistente recibe el contenido que consulta.

## Si algo falla

Consulta las opciones con `pdf2md-ocr --help`. Añade `--verbose` a la conversión para ver el detalle de los errores.

- **No se encuentra el comando.** Activa el entorno con `source .venv/bin/activate` o ejecuta `.venv/bin/pdf2md-ocr --help`.
- **Falla la descarga.** Revisa la conexión y el espacio libre. Ejecuta `unset HF_HUB_OFFLINE` y repite la conversión. Si faltan los modelos de diseño, sigue los pasos para [preparar el Mac](#preparar-el-mac-para-trabajar-sin-conexión).
- **Falla Metal o falta memoria.** Ejecuta `pdf2md-ocr --doctor --model granite-docling` en Terminal. Comprueba que Python sea nativo para arm64. Cierra aplicaciones pesadas y prueba `--model granite-docling --pages 1`.
- **No se recuperó el avance.** Revisa que uses la misma carpeta de salida, selección de páginas, tamaño de bloque y opciones, sin `--force`. Si se interrumpió el primer bloque, todavía no hay páginas guardadas.
- **Aparece «Sin revisión previa».** Elige otra carpeta de salida para generar el informe de una conversión antigua sin reemplazar tus ediciones.

Para problemas de recuperación, espacio en disco o cambios de equipo, consulta [cómo recuperar el trabajo](../COMPATIBILIDAD.md#recuperar-el-trabajo).
