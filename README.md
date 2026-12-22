# pdf2md-ocr

Convierte PDF escaneados o digitales a Markdown en un **Mac con Apple Silicon**. Procesa una página o una carpeta completa y obtén dos versiones en una sola pasada, una de texto y otra con imágenes. Los documentos se procesan en tu Mac.

[Instalación](#instalación) · [Qué modelo elegir](#qué-modelo-elegir) · [Revisar el resultado](#revisar-el-resultado) · [Pruebas de OCR](#qué-tan-bueno-es-el-ocr) · [Hoja de ruta](ROADMAP.md) · [English](README.en.md)

## Qué aporta frente a Docling

[Docling](https://docling-project.github.io/docling/reference/cli/) hace la conversión y permite elegir entre muchos modelos y formatos. **pdf2md-ocr** te ayuda a mantener al día una colección de documentos en Markdown.

Si ya convertiste 500 documentos y agregas cinco, vuelve a ejecutar el mismo comando. Solo procesa los cinco nuevos, conserva las subcarpetas y genera ambas versiones sin repetir el OCR. Con `--dry-run` puedes revisar el trabajo pendiente antes de empezar. Si necesitas otros formatos de salida o más modelos, conviene usar Docling directamente.

<table>
<tr><th>PDF de ejemplo</th><th>Resultado con Unlimited-OCR 2</th></tr>
<tr>
<td width="38%"><a href="examples/sample.pdf"><img src="examples/sample.png" alt="Ficha de ciencias con una planta de poroto y una tabla de mediciones" width="260"></a></td>
<td valign="top">

**¿Cuánto creció el poroto?**

En el huerto del curso plantamos un poroto y medimos la altura del tallo cada tres días.

| Día | Altura del tallo | Observación |
|---|---|---|
| 1 | 1,5 cm | Asoma el primer brote. |
| 4 | 4,0 cm | Se abren las dos primeras hojas. |
| 7 | 8,5 cm | Se observan seis hojas. |

[Ver el PDF](examples/sample.pdf) · [Leer el Markdown completo](examples/sample.md)

</td></tr>
</table>

## Qué modelo elegir

Necesitas un Mac con chip **M1 o posterior**, [macOS 14 o posterior y acceso a Metal](https://ml-explore.github.io/mlx/build/html/install.html). Puede ser un MacBook Air, MacBook Pro, iMac, Mac mini, Mac Studio o Mac Pro con Apple Silicon. Los Mac con Intel quedan fuera.

| Memoria unificada | Recomendación |
|---|---|
| **8 GB** | Empieza con `--model granite-docling` y una página. También puedes probar SmolDocling. Evita Unlimited-OCR 2, que superó los 10 GB en nuestra prueba. |
| **16 GB** | Recomendados para Unlimited-OCR 2 si trabajas con escaneos, nombres o tablas. Probamos los tres modelos en un M4 de 16 GB. |
| **24 GB o más** | Más margen para documentos largos, muchas imágenes o varias aplicaciones abiertas. |

Solo medimos el M4 de 16 GB. Como referencia, [okraPDF probó Granite Docling con Docling en un M1 de 8 GB](https://okrapdf.com/blog/parse-pdf-offline-docling-chandra-ollama/). El consumo depende del documento y de las demás aplicaciones abiertas.

## Instalación

Usa **Python 3.12** para Apple Silicon. Puedes instalarlo desde [Python.org](https://www.python.org/downloads/macos/) o con `brew install python@3.12`. Reserva unos 10 GB de disco para instalar el programa y el modelo predeterminado, además del espacio para tus archivos.

Abre Terminal y descarga el proyecto. También puedes [descargar el ZIP](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip), descomprimirlo y entrar en la carpeta que contiene `pyproject.toml`.

```sh
git clone https://github.com/k-dennett/pdf2md-ocr.git
cd pdf2md-ocr
```

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --list-models
```

<details>
<summary>Instalar con uv en lugar de pip</summary>

Si tienes [uv](https://docs.astral.sh/uv/), puede instalar Python 3.12 por ti. Desde la carpeta del proyecto ejecuta este bloque en lugar del anterior.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install .
pdf2md-ocr --list-models
```

</details>

Al abrir otra terminal, vuelve a la carpeta del proyecto y ejecuta `source .venv/bin/activate`.

### Actualizar desde la versión 0.1.0

En la carpeta con el código actualizado, activa el entorno y reinstala el programa. Si instalaste con uv, usa `uv pip install .` en lugar de la segunda línea.

```sh
source .venv/bin/activate
python -m pip install --upgrade .
pdf2md-ocr --version
```

Comprueba que aparezca `pdf2md-ocr 0.2.0`. Antes de actualizar una colección, ejecuta tu comando habitual con `--dry-run --verbose`. Los PDF sencillos ahora pueden leerse directamente y ese cambio de método puede reemplazar resultados.

Si una conversión antigua se omite y aparece **Sin revisión previa**, usa otra carpeta para obtener el informe sin tocar tus ediciones. Puedes probarlo con la ficha de ejemplo.

```sh
pdf2md-ocr --input examples/sample.pdf --output output_markdown/prueba-0.2.0 \
  --model granite-docling --quality-report --page-markers
```

Abre `output_markdown/prueba-0.2.0/reports/with-images/sample.revision.md` y compara los avisos con la ficha original.

## Primera conversión

**Con 8 GB o si prefieres una descarga pequeña**, prueba Granite Docling.

```sh
pdf2md-ocr --doctor --model granite-docling
pdf2md-ocr --input examples/sample.pdf --model granite-docling
```

**Con 16 GB o más**, prueba Unlimited-OCR 2 de Baidu, el modelo predeterminado.

```sh
pdf2md-ocr --doctor
pdf2md-ocr --input examples/sample.pdf
```

`--doctor` revisa el equipo y avisa si falta el modelo. La primera conversión que necesita OCR lo descarga de Hugging Face y lo carga automáticamente. No necesitas una clave de API ni iniciar un servidor. Indica `--model` en cada comando si prefieres un modelo distinto al predeterminado.

| Archivo generado | Contenido |
|---|---|
| `output_markdown/text/sample.md` | Texto y tablas con un marcador donde se detectó una imagen |
| `output_markdown/with-images/sample.md` | El mismo documento con las imágenes detectadas incrustadas |

Para ver la ficha, ejecuta `open output_markdown/with-images/`. En Finder, haz clic derecho en `sample.md` y elige **Abrir con → FluxMarkdown** u otro visor que muestre imágenes incrustadas. Compara la ilustración de la planta y las tres filas de la tabla con el [PDF original](examples/sample.pdf).

### Preparar el Mac para trabajar sin conexión

Con `pdf2md-ocr --download-model` descargas el modelo predeterminado. Para descargar solo Granite Docling, indica su nombre. Puedes sustituir `granite-docling` por `unlimited-ocr-2` o `smoldocling` en ambos comandos.

```sh
pdf2md-ocr --download-model granite-docling
HF_HUB_OFFLINE=1 pdf2md-ocr --input examples/sample.pdf --model granite-docling --output prueba-sin-conexion
```

## Convertir una carpeta o un rango de páginas

```sh
# Revisa qué archivos se procesarían y con qué método.
pdf2md-ocr --input "mis PDF" --model granite-docling --output resultados --dry-run --verbose

# Convierte la carpeta y sus subcarpetas con el modelo liviano.
pdf2md-ocr --input "mis PDF" --output resultados --model granite-docling

# Guarda solo el texto de las páginas 2 a 5.
pdf2md-ocr --input informe.pdf --pages 2-5 --format text --model granite-docling
```

Sin `--input`, el programa busca PDF en `input_pdfs/`. Para una sola página usa `--pages 3-3`. Cada rango genera archivos independientes. Usa `--format images` para obtener solo la versión con imágenes.

**PDF con texto seleccionable.** En el modo automático se lee el texto directamente si todas las páginas elegidas tienen una estructura sencilla. Si alguna parece un escaneo o tiene una composición compleja, el modelo procesa todo el rango. Para recuperar mejor títulos o tablas, prueba `--mode ocr`.

**Al repetir el comando**, se omiten los resultados al día. Si falta una versión, se genera solo esa. Los archivos pueden reemplazarse si cambias el PDF, el método, cualquiera de los modelos o las opciones `--page-markers` y `--include-margins`. Guarda tus ediciones aparte y usa otro `--output` para comparar versiones. Con `--force` puedes regenerar los resultados solicitados.

## Revisar el resultado

Cada conversión revisa las páginas automáticamente. La terminal avisa si detecta repeticiones, posibles cortes de texto, tablas sin reconstruir o imágenes completamente negras o blancas. En páginas escaneadas también señala zonas visibles que podrían haber quedado fuera del reconocimiento. Una ilustración o un fondo oscuro pueden provocar este aviso.

**Imágenes y formularios.** En `with-images/`, el programa deja un pequeño margen alrededor de cada figura cuando dispone de la página escaneada. Si hay trazos en bordes opuestos del recorte, comprueba que la imagen esté completa. Las leyendas se conservan y se omiten las etiquetas automáticas del modelo, como «Bar chart».

**Firmas.** Si los trazos continúan por arriba y por abajo de una imagen, el programa intenta ampliar el recorte hasta donde terminan. Cuando la firma cruza un párrafo o una lista, también puede verse parte de ese texto en la imagen. Si el informe sigue señalando bordes cortados, consulta el PDF.

**Tablas.** Si una tabla quedó vacía, perdió la mayoría de sus filas o se convirtió en texto suelto, el programa intenta incluir un recorte del PDF. También busca cuadrículas grandes que el OCR haya pasado por alto. Los recortes cuentan como imágenes en el informe.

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

1. Abre la carpeta con `open resultados/`. Consulta `reports/with-images/Circular.revision.md` para identificar las páginas que conviene revisar. El resumen muestra cuánto tardaron la lectura principal, la segunda lectura si se usó y la revisión con el guardado. También puedes ver estos tiempos en la terminal con `--verbose`. Si generas la versión de texto, su informe queda en `reports/text/`.
2. Abre `with-images/Circular.md` en un editor de texto. Con `--page-markers`, puedes buscar, por ejemplo, `<!-- Página 25 -->`. Estos comentarios conservan la numeración del PDF y son invisibles en la vista renderizada.
3. Compara las páginas señaladas con el PDF. Revisa también nombres, cifras, notas al pie y tablas. **Puede haber omisiones o errores incluso si no aparecen avisos.**

Si falta un aviso, el título de una figura o una referencia, prueba `--include-margins` con otra carpeta de salida. Incluye los elementos que Docling reconoció como encabezados y pies de página. Puede añadir números de página o repetir títulos.

Al repetir el comando verás los avisos guardados de los archivos que se omiten por estar al día, incluso con `--dry-run`. Si ya hay una revisión guardada, puedes añadir `--quality-report` al comando de conversión para generar el informe sin repetir el OCR. El informe describe la conversión original y no evalúa tus ediciones posteriores.

Para aplicar estas mejoras a un PDF que ya convertiste, elige una carpeta nueva con `--output` o usa `--force` si quieres reemplazar los archivos existentes.

### Recuperar texto con un segundo modelo

Si el OCR se interrumpe, repite una línea o deja zonas sin leer, añade `--fallback-model` con un modelo distinto del principal. En un Mac con 16 GB o más puedes probar esta combinación. Cambia la ruta por la de tu PDF.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output resultados-segunda-lectura \
  --model granite-docling --fallback-model unlimited-ocr-2 \
  --format images --quality-report --page-markers
```

Granite procesa el documento y Unlimited-OCR 2 vuelve a leer solo las páginas con indicios de pérdida de texto. La primera vez que se necesite el segundo modelo, puede descargarse. La lectura directa de PDF con texto sencillo sigue sin usar OCR.

Abre el informe en `resultados-segunda-lectura/reports/with-images/`. En **Segunda lectura** verás qué páginas se intentaron recuperar y el resultado de cada una.

- Si Granite o SmolDocling solo repite una misma línea y deja de avanzar por la página, el programa puede detener esa lectura y pasar la página al segundo modelo. Esto requiere `--fallback-model`.
- Si el segundo modelo recupera el texto completo de un encabezado o pie omitido, el informe lo indica en **Segunda lectura** y retira ese aviso.
- El programa puede añadir párrafos al inicio o al final de una página, o recuperar el texto de una página vacía o atrapada en una repetición. Conserva las imágenes de la primera lectura. Si la mejora es dudosa, mantiene la versión inicial.
- Si falla el segundo modelo, se guarda la primera lectura de las páginas afectadas. Al repetir el comando se vuelve a procesar el PDF pendiente.

## Qué tan bueno es el OCR

### Prueba local en español

Convertimos tres PDF de una página en un **M4 con 16 GB**. Usamos la ficha de ciencias, una carta y un comprobante inclinado de bajo contraste. Medimos la conversión completa de los tres documentos, incluida la carga del modelo y las dos versiones de Markdown, sin contar la descarga.

| Modelo disponible | Descarga | Pico de memoria | Tiempo del lote | Diferencias en 316 palabras y números |
|---|---:|---:|---:|---:|
| [Unlimited-OCR 2](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) | 6,85 GB | 10,3 GB | 38,0 s | 11 |
| [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M-mlx) | 640 MB | 3,0 GB | 16,1 s | 12 |
| [SmolDocling 256M](https://huggingface.co/docling-project/SmolDocling-256M-preview-mlx-bf16) | 518 MB | 2,8 GB | 15,9 s | 14 |

**Granite Docling** tardó menos de la mitad que Unlimited-OCR 2 y tuvo una diferencia más. Solo **Unlimited-OCR 2** escribió «Ñuñoa» correctamente. Los tres recuperaron las tres filas de la tabla. En los tres casos, 11 diferencias corresponden al encabezado y al pie de la ficha, excluidos de la salida predeterminada. Para evaluar la página completa, repite la prueba con `--include-margins`.

Usamos la mediana de tres rondas y el mayor consumo del proceso observado en macOS. Contamos palabras y números omitidos, añadidos o cambiados, incluidas las tildes. Es una muestra pequeña con datos ficticios. [Cómo repetir la prueba](CONTRIBUTING.md#comparar-los-modelos).

### Comparación con otros modelos de IA

En una [evaluación de IBM de 20.502 páginas y 12.671 tablas](https://arxiv.org/html/2611.37727v1#S9), Unlimited-OCR 2 superó a Granite Docling 258M en texto y detección de tablas. Los modelos más recientes de IBM lograron mayor similitud de texto. En ambas columnas, un valor más alto es mejor.

| Modelo | Similitud con el texto de referencia | Tablas localizadas | Disponible aquí |
|---|---:|---:|---|
| Granite Docling V2 2B | 95,8 % | 70,6 % | No |
| Granite Docling V2 500M | 94,0 % | 67,7 % | No |
| MinerU 2.5 Pro | 93,0 % | 72,0 % | No |
| **Unlimited-OCR 2** | **88,2 %** | **69,2 %** | Sí |
| Granite Docling 258M | 76,7 % | 50,5 % | Sí |

IBM comparó el texto completo de cada página, incluidas las celdas de tablas. Localizar una tabla no garantiza que cada celda sea correcta. Este estudio usa documentos y criterios distintos de la prueba local. IBM no incluyó SmolDocling en esas dos tablas.

## Si algo falla

- **No se encuentra el comando.** Activa el entorno con `source .venv/bin/activate` o ejecuta `.venv/bin/pdf2md-ocr --help`.
- **Falla la descarga.** Revisa la conexión y el espacio libre. Ejecuta `unset HF_HUB_OFFLINE` y repite `--download-model` con el nombre elegido.
- **Falla Metal o falta memoria.** Ejecuta `pdf2md-ocr --doctor` en Terminal. Comprueba que Python sea nativo para arm64. Cierra aplicaciones pesadas y prueba `--model granite-docling --pages 1-1`.
- **Se interrumpió un lote.** Repite el comando para retomar los documentos pendientes. El documento interrumpido comienza de nuevo. Usa `--verbose` para revisar los errores.

[Guía de contribución](CONTRIBUTING.md) · [Historial de cambios](CHANGELOG.md) · [Licencia MIT](LICENSE). Las dependencias y los modelos conservan sus propias licencias.
