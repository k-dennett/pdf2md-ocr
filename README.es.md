# pdf2md-ocr

[English](README.md) · [PDF de ejemplo](examples/sample.pdf) · [Resultado en Markdown](examples/sample.md) · [Historial de cambios](CHANGELOG.md)

Convierte PDF escaneados o digitales a Markdown en un **Mac con Apple Silicon**. Puedes procesar una página, un documento o una carpeta completa. Una sola pasada de OCR produce una versión de texto y otra con las imágenes incrustadas.

<table>
<tr><th>PDF original</th><th>Markdown obtenido</th></tr>
<tr>
<td width="42%"><a href="examples/sample.pdf"><img src="examples/sample.png" alt="Ficha de ciencias con la ilustración de un poroto y una tabla de mediciones" width="310"></a></td>
<td valign="top">

```markdown
# ¿Cuánto creció el poroto?

En el huerto del curso plantamos un poroto
y medimos la altura del tallo cada tres días.
```

El ejemplo es una ficha de ciencias de una página con datos ficticios. El OCR detectó la ilustración y recuperó la tabla.

| Día | Altura del tallo | Observación |
|---|---|---|
| 1 | 1,5 cm | Asoma el primer brote. |
| 4 | 4,0 cm | Se abren las dos primeras hojas. |
| 7 | 8,5 cm | Se observan seis hojas. |

[Leer el resultado completo](examples/sample.md)

</td></tr>
</table>

## Qué necesitas antes de instalar

| Requisito | Cómo comprobarlo |
|---|---|
| Mac | Apple Silicon, macOS 14 o posterior y acceso a Metal. [Requisitos de MLX](https://ml-explore.github.io/mlx/build/html/install.html) |
| Python | Versión **3.12.x** nativa para arm64. El proyecto requiere esta versión de Python. |
| Almacenamiento | Reserva al menos 10 GB para la instalación, más espacio para tus archivos. El modelo ocupa unos 6,7 GB y el entorno probado utilizó unos 1,9 GB. |
| Memoria | Probado en un Apple M4 con 16 GB de memoria unificada. Aún no se ha medido el mínimo. |
| Internet | Para instalar las dependencias y descargar el modelo la primera vez. El OCR se ejecuta en tu Mac. |

La instalación incluye Docling, MLX-VLM y Rich. No necesitas Docker, Tesseract, Poppler, claves de API ni servicios de OCR de pago. Git es opcional si descargas el ZIP.

## Instalación

Abre Terminal. Puedes [descargar el ZIP](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip), descomprimirlo y entrar con `cd` a la carpeta que contiene `pyproject.toml`. Si tienes Git, también puedes ejecutar estos comandos.

```sh
git clone https://github.com/k-dennett/pdf2md-ocr.git
cd pdf2md-ocr
```

### Con Python y pip

Instala Python 3.12 desde [Python.org](https://www.python.org/downloads/macos/) o usa `brew install python@3.12` si ya tienes Homebrew. El primer comando debería mostrar `3.12.x arm64`.

```sh
python3.12 -c 'import platform; print(platform.python_version(), platform.machine())'
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --doctor
```

### Con uv

Si tienes [uv](https://docs.astral.sh/uv/), puedes elegir esta secuencia en lugar de la anterior. uv puede instalar Python 3.12 por ti.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install .
pdf2md-ocr --doctor
```

Cada vez que abras otra terminal, ejecuta `source .venv/bin/activate` desde la raíz del proyecto. También puedes usar directamente `.venv/bin/pdf2md-ocr`.

## Primera conversión

```sh
pdf2md-ocr --input examples/sample.pdf
```

La primera conversión descarga [Unlimited-OCR 2 en formato MLX](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) en la caché de Hugging Face. [Docling](https://docling-project.github.io/docling/usage/model_catalog/) usa la configuración `unlimited_ocr2_mlx` y una revisión fija de la variante derivada del [modelo original de Baidu](https://huggingface.co/baidu/Unlimited-OCR-2). El PDF se procesa localmente. Una vez descargado el modelo, puedes anteponer `HF_HUB_OFFLINE=1` al comando para trabajar sin conexión.

| Archivo | Contenido |
|---|---|
| `output_markdown/text/sample.md` | Texto y tablas con marcadores `<!-- image -->` |
| `output_markdown/with-images/sample.md` | Markdown con las imágenes detectadas incrustadas como URL de datos |

Compara el resultado con el original antes de utilizar nombres, cifras o tablas complejas. El OCR puede alterar el orden de lectura u omitir encabezados y pies de página.

## Conversión por lotes

```sh
# Crea la carpeta de entrada y coloca allí tus PDF y subcarpetas.
mkdir -p input_pdfs
pdf2md-ocr --dry-run --verbose
pdf2md-ocr

# Elige una carpeta y genera solo texto.
pdf2md-ocr --input "/ruta/a/mis PDF" --output "output_markdown/informes" --format text

# Extrae desde la página 2 hasta la 5 en informe.pages-2-5.md.
pdf2md-ocr --input informe.pdf --pages 2-5

# Vuelve a generar el ejemplo con imágenes.
pdf2md-ocr --input examples/sample.pdf --format images --force
```

| Opción | Función |
|---|---|
| `--input RUTA` | Un PDF o una carpeta con subcarpetas. Por defecto usa `input_pdfs/`. Reconoce extensiones en mayúsculas y minúsculas. |
| `--output CARPETA` | Por defecto usa `output_markdown/`. Conserva la estructura de subcarpetas de la entrada. |
| `--format both` | Genera ambas versiones por defecto. Usa `text` o `images` para pedir una sola. |
| `--pages INICIO-FIN` | Rango inclusivo desde 1. Usa `3-3` para una sola página. Cada rango tiene un nombre de archivo independiente. |
| `--dry-run` | Muestra las conversiones y rutas pendientes sin cargar el modelo ni escribir archivos. |
| `--force` | Reemplaza las versiones solicitadas aunque el PDF siga igual. |
| `--verbose` | Muestra los archivos omitidos y el detalle de los errores. |
| `--doctor` | Comprueba la plataforma, los paquetes, Metal y los pesos en caché sin descargar el modelo. |
| `--version`, `--help` | Muestran la versión instalada o las opciones disponibles. |

**Al repetir la conversión.** Para cada salida se guarda una huella SHA-256 del PDF en `.pdf2md-ocr/` dentro de la carpeta de salida. Si el PDF sigue igual, solo se generan los formatos que faltan. Si cambia, se regeneran las versiones solicitadas y se pueden sobrescribir las ediciones manuales. Para resultados antiguos sin huella se comparan fechas de modificación. Usa carpetas de salida distintas para documentos de igual nombre y diferente procedencia.

**Progreso y errores.** La estimación del tiempo restante aparece tras procesar al menos cinco páginas y acumular 30 segundos de OCR. Si rediriges la salida a un archivo, se registra el avance cada 30 segundos. Un PDF defectuoso permite continuar con el lote. Si falla la carga del modelo, el proceso se detiene. Tras interrumpir con Ctrl+C, repite el comando para reiniciar el documento o rango interrumpido. El código de salida es `0` si todo salió bien, `1` ante fallos del procesamiento o diagnóstico, `2` para argumentos inválidos y `130` al interrumpir.

## Solución de problemas

- **Falta Python o aparece `x86_64`.** Abre una terminal nativa. Si utilizas pyenv, revisa `pyenv versions` y selecciona una versión 3.12 instalada. Por ejemplo, `PYENV_VERSION=3.12.2 python3.12 -m venv .venv`. También puedes seguir los pasos de uv.
- **Aparece `No module named pip` en un entorno de uv.** Activa el entorno y usa `uv pip install .`.
- **Falla Metal o MLX.** Ejecuta `pdf2md-ocr --doctor` en una terminal con acceso a la GPU. Algunas sesiones aisladas ocultan Metal aunque MLX esté instalado.
- **Faltan los pesos.** El aviso informativo antes de la primera ejecución es normal. Comprueba el espacio libre y la conexión, ejecuta `unset HF_HUB_OFFLINE` y vuelve a intentarlo.
- **No se encuentra la entrada.** Usa `--input examples/sample.pdf` o crea `input_pdfs/`. Las rutas relativas parten de la carpeta actual.

## Desarrollo y licencia

Consulta la [guía de contribución](CONTRIBUTING.md) para preparar el entorno de desarrollo y ejecutar las pruebas. El proyecto se distribuye bajo la [licencia MIT](LICENSE). Las dependencias y los pesos del modelo conservan sus propias licencias.
