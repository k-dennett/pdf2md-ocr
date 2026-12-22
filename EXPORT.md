# Localizar datos en el PDF desde una exportación JSON

Desde la raíz del proyecto, con el entorno activado, prueba la ficha de ciencias incluida en el repositorio. Puedes usar el Markdown de ejemplo sin descargar modelos ni volver a convertir el PDF.

```sh
pdf2md-ocr --input examples/sample.pdf --audit examples/sample.md --export-json --output revision-ficha
```

Abre [el PDF original](examples/sample.pdf) para cotejar los resultados. Los archivos de revisión aparecen en `revision-ficha/reports/critical/`.

- **REVISIONES.md** reúne los pendientes por prioridad, las decisiones aplicadas y la cobertura de las ubicaciones. Elige un documento para ver su informe o una página para abrir el original.
- **collection.json** contiene los datos para consultar la colección desde otro programa. Es una instantánea. Para incluir las decisiones del navegador, expórtalas y vuelve a ejecutar la revisión con `--apply-review decisiones.json`.
- **RESUMEN.md** enumera las discrepancias del Markdown de entrada. Una corrección aceptada puede seguir figurando aquí aunque ya se cuente como resuelta en la revisión de la colección.

## Buscar una cita y una celda

El [ejemplo de consulta](examples/locate.py) busca en el JSON y permite guardar un recorte del PDF original. Ejecuta lo siguiente desde la raíz del repositorio.

```sh
archivo=revision-ficha/reports/critical/collection.json
python examples/locate.py "$archivo" --find "medimos la altura" --input examples --crop cita.png
python examples/locate.py "$archivo" --id 'sample.pdf#p1-6' --cell 2 2 --input examples --crop altura.png
```

El primer comando recupera el párrafo sobre las mediciones. El segundo devuelve **4,0 cm**, la altura registrada el día 4. La fila 0 contiene los encabezados, la primera fila de datos es la 1 y las columnas empiezan en 1.

Omite `--crop` para enumerar las coincidencias. Usa `--id` para elegir una de ellas o localizar una figura. Si falta una zona fiable, revisa la página indicada. El ejemplo guarda el recorte solo si hay una coincidencia con coordenadas y el archivo de destino es nuevo. Usa los mismos PDF que al exportar.

## Revisar una colección

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --export-json --visual-review --output revision
```

Los documentos de varias páginas necesitan las marcas de `--page-markers`. Puedes elegir páginas con `--pages 1,3,7-10` y aportar otra lectura con `--reference`. Para solo texto, cambia `with-images` por `text`. Las marcas de figura sin imagen conservan la página y el orden.

El JSON contiene texto, valores comparados, rutas relativas y posibles correcciones. Guárdalo en un lugar privado. Las imágenes incrustadas se conservan en el Markdown y los recortes se obtienen del PDF.

## Formato de la versión 1

[Esquema JSON para validar la exportación](src/pdf2md_ocr/collection.schema.json) · UTF-8 · JSON Schema 2020-12

| Campo | Uso |
|---|---|
| `schema_version` | Versión entera del formato, independiente de la versión del programa. |
| `summary` | Totales de la selección. `documents` cuenta los PDF procesados y `failed` los que fallaron. |
| `failed` | Lista de rutas de los PDF que no se pudieron procesar. Consulta los motivos en RESUMEN.md. |
| `documents[]` | Un registro por PDF procesado, con su propio `summary` y sus `pages` en orden físico. |
| `pdf`, `href` | Nombre relativo a la entrada y enlace al PDF. Los enlaces se resuelven desde la carpeta del JSON. |
| `markdown`, `reviewed`, `report` | Enlaces al Markdown de entrada, la copia revisada si se generó o `null`, y el informe de discrepancias. |
| `pages[].number`, `href` | Número físico desde 1 y enlace a esa página. La selección conserva la numeración original. |
| `pages[].elements[]` | Bloques de la página en orden de lectura, con las correcciones vigentes aplicadas. |
| `pages[].review` | Cobertura de la lectura inicial, avisos y estado tras aplicar las decisiones. |

### Elementos y ubicaciones

Cada elemento tiene `id`, `type`, `line`, `location` y `bbox`. El identificador combina el nombre del PDF, la página y la posición del bloque. Puede cambiar si añades o quitas bloques. La línea se cuenta desde 1 dentro de la página del Markdown, después de su marca, incluidas las líneas vacías.

| Tipo | Contenido |
|---|---|
| `paragraph` | `text` contiene el texto de un párrafo, título o elemento de lista. Se omiten los bloques de código cercados. |
| `table` | `regular` indica si el ancho de las filas coincide con el encabezado. Cada entrada de `cells` tiene `row`, `column`, `text`, `location` y `bbox`. Las tablas se separan por página. |
| `figure` | `figure` es el ordinal dentro de la página desde 1 y `alt` el texto alternativo disponible. |

Si dos tablas parecen continuar entre páginas físicas consecutivas, la segunda puede incluir `possible_continuation`. Sigue `previous_id` hasta el `id` de la tabla anterior y coteja las dos páginas. `kind` indica el motivo de la asociación.

| Valor | Qué comprobar |
|---|---|
| `repeated_header` | Encabezados repetidos junto al salto de página. Dos tablas distintas pueden tener las mismas columnas. |
| `split_row` | La última fila y la primera de la página siguiente tienen celdas que podrían completarse entre sí. |
| `changed_columns` | Cambió un encabezado o el orden de las columnas. Verifica la correspondencia de cada cifra. |

El enlace es una sugerencia. Los encabezados, filas, coordenadas y páginas se conservan por separado. Al pedir solo la segunda página, el enlace se omite. El campo es opcional en el formato 1 y los lectores anteriores pueden ignorarlo.

`bbox` representa **[izquierda, arriba, derecha, abajo]**, de 0 a 1 sobre la página visible con su rotación aplicada. El origen está arriba a la izquierda. Multiplica las posiciones horizontales por el ancho y las verticales por el alto de la página renderizada. El rectángulo de una tabla abarca el texto de sus celdas y puede excluir los bordes.

| `location` | Interpretación |
|---|---|
| `pdf_text` | Texto localizado en la capa digital. Puede incluir varias líneas. |
| `pdf_image` | Figura identificada entre las imágenes del PDF. |
| `crop` | Zona estimada por coincidencia visual de un recorte incrustado. |
| `partial` | Solo se localizaron algunas celdas. Consulta sus coordenadas individuales. |
| `ambiguous` | Hay varias coincidencias o falta contexto para elegir una con seguridad. |
| `unlocated` | Sin coincidencia suficiente. Es habitual en escaneos sin capa de texto o figuras sin imagen. |

En los tres últimos casos `bbox` vale `null`. Una zona localizada sirve para inspeccionar la lectura. Comprueba el valor antes de citarlo.

### Revisiones y recuentos

- `review.source` indica texto del PDF (`pdf`), segunda lectura (`reference`), página en blanco (`blank`), decorativa (`background`), sin referencia legible (`unavailable`) o ausente en el Markdown (`missing`). En este último caso se conserva la página con una lista vacía de elementos.
- `confidence` y `reason` explican la evidencia inicial. `observations` y `cells_checked` cuentan los datos de texto y las celdas contrastadas. Localizar una celda en la página y comprobar su valor con otra lectura son operaciones independientes.
- `status` puede ser `pending`, `reviewed` o `clear`. `priority` indica la mayor gravedad pendiente, de 0 (ninguna) a 3 (crítica). Los niveles 1 y 2 son leve e importante. `stale` cuenta decisiones que requieren una nueva revisión.
- `items[]` contiene el tipo de aviso (`code`, `title`), gravedad inicial (`severity`), motivo, contexto y lecturas (`reason`, `context`, `primary`, `reference`). El estado es `pending`, `confirm` o `correct`. Las correcciones incluyen el fragmento anterior (`old`) y el reemplazo (`value`).
- En cada `summary`, `pages` equivale a `pending` + `reviewed` + `clear`. Las páginas pendientes se reparten entre `critical`, `important` y `minor`. Los avisos y decisiones se cuentan por separado en `pending_items`, `confirmed`, `corrected` y `stale`. `confidence` agrupa páginas por nivel. `elements` incluye `total` y `located` para párrafos, tablas, celdas y figuras.
