# pdf2md-ocr

Convierte PDF escaneados o digitales a Markdown en un **Mac con Apple Silicon**. Procesa una página o una carpeta completa y obtén dos versiones en una sola pasada, una de texto y otra con imágenes. Los documentos se procesan en tu Mac.

[Instalación](#instalación) · [Qué modelo elegir](#qué-modelo-elegir) · [Pruebas de OCR](#qué-tan-bueno-es-el-ocr) · [English](README.en.md)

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

**Al repetir el comando**, se omiten los resultados al día. Si falta una versión, se genera solo esa. Cambiar el PDF, el método o el modelo de OCR utilizado puede reemplazar archivos. Guarda tus ediciones aparte y usa otro `--output` para comparar modelos. Con `--force` puedes regenerar los resultados solicitados.

## Qué tan bueno es el OCR

### Prueba local en español

Convertimos tres PDF de una página en un **M4 con 16 GB**. Usamos la ficha de ciencias, una carta y un comprobante inclinado de bajo contraste. Medimos la conversión completa de los tres documentos, incluida la carga del modelo y las dos versiones de Markdown, sin contar la descarga.

| Modelo disponible | Descarga | Pico de memoria | Tiempo del lote | Errores en 316 palabras y números |
|---|---:|---:|---:|---:|
| [Unlimited-OCR 2](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) | 6,85 GB | 10,3 GB | 38,0 s | 11 |
| [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M-mlx) | 640 MB | 3,0 GB | 16,1 s | 12 |
| [SmolDocling 256M](https://huggingface.co/docling-project/SmolDocling-256M-preview-mlx-bf16) | 518 MB | 2,8 GB | 15,9 s | 14 |

**Granite Docling** tardó menos de la mitad que Unlimited-OCR 2 y cometió un error más. Solo **Unlimited-OCR 2** escribió «Ñuñoa» correctamente. Los tres recuperaron las tres filas de la tabla y omitieron el encabezado y el pie de la ficha. Compara nombres, cifras y tablas con el original antes de usar el resultado.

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
