# Cómo contribuir

Puedes enviar informes de errores y propuestas de cambios en español o inglés.

## Informar de un problema

Incluye la versión de `pdf2md-ocr --version`, las versiones de macOS y Python, el comando utilizado y el resultado esperado. Revisa la salida de `--doctor` y `--verbose` antes de compartirla. Quita nombres y rutas privadas. Si necesitas incluir un documento, usa datos ficticios.

## Ejecutar las pruebas

Desde la raíz del proyecto, puedes probar la interfaz y la detección de texto sin GPU ni descargas de modelos. Estas pruebas simulan el OCR. El entorno ligero omite las pruebas que requieren Docling u otras dependencias de la instalación completa.

```sh
python3.12 -m venv .venv-test
source .venv-test/bin/activate
python -m pip install 'rich>=15,<16' 'pypdfium2>=5,<6'
python -m pip install --no-deps -e .
python -m unittest discover -s tests -v
pdf2md-ocr --input examples/sample.pdf --dry-run
deactivate
```

## Verificar la conversión en un Mac

Sigue la [guía de instalación](README.md#instalación) o la [versión en inglés](README.en.md#install). Para probar cambios del código sin reinstalar, usa `python -m pip install -e .` o `uv pip install -e .` en el entorno completo.

Con el entorno completo, ejecuta `HF_HUB_OFFLINE=1 python -m unittest discover -s tests -v`. Comprueba que no haya errores ni pruebas omitidas. El flujo de macOS en GitHub Actions también verifica el paquete instalado y la versión de la interfaz de terminal. Para probar el OCR real se necesita Metal y el modelo descargado.

```sh
pdf2md-ocr --doctor
pdf2md-ocr --input examples/sample.pdf --output output_markdown/prueba
pdf2md-ocr --input examples/sample.pdf --output output_markdown/prueba --verbose
```

Compara `output_markdown/prueba/text/sample.md` con [el resultado de referencia](examples/sample.md). Comprueba las tres mediciones y la imagen incrustada en la otra versión. Al repetir el comando debe haber cero archivos pendientes.

## Comparar los modelos

Para reproducir la [prueba local del README](README.md#prueba-local-en-español) en un Mac con Python 3.12, activa el entorno completo y prepara los tres modelos. Reserva unos 8 GB de disco para los modelos. La prueba usa el tipo de letra Arial de macOS.

```sh
pdf2md-ocr --download-model unlimited-ocr-2
pdf2md-ocr --download-model granite-docling
pdf2md-ocr --download-model smoldocling
python benchmarks/compare.py
```

Si tienes 8 GB de memoria, descarga solo Granite Docling y ejecuta `python benchmarks/compare.py --model granite-docling --runs 1`.

La prueba predeterminada reproduce las condiciones de la tabla del README. La referencia incluye 11 palabras y números del encabezado y el pie de la ficha que la exportación predeterminada omite. Para medir el efecto de incluir los márgenes, ejecuta las dos variantes con el mismo modelo.

```sh
python benchmarks/compare.py --model granite-docling --runs 1
python benchmarks/compare.py --model granite-docling --runs 1 --include-margins
```

Compara por separado las diferencias de la ficha, la carta y el comprobante. Las cifras de la tabla del README corresponden a la primera variante con tres rondas.

El [programa de prueba](benchmarks/compare.py) usa la ficha de ciencias del repositorio y genera una carta y un comprobante ficticios como PDF de imagen en una carpeta temporal. Cada ronda inicia un proceso por modelo, fuerza el OCR de las tres páginas y guarda ambas versiones. El orden de los modelos rota entre las tres rondas. Los documentos del usuario quedan fuera de la prueba.

- **Tiempo.** Se informa la mediana del tiempo total de los tres PDF, desde el inicio del proceso hasta su salida, con los modelos ya descargados.
- **Memoria.** Se toma el valor más alto de `peak memory footprint` que registra `/usr/bin/time -l` para el proceso en las tres rondas. Se expresa en GB decimales. No incluye el resto de macOS ni otras aplicaciones.
- **Texto.** Se compara el Markdown sin imágenes contra una transcripción de las palabras y números visibles, incluidos encabezados y pies de página. Cada omisión, inserción o sustitución suma un error. Se distinguen las tildes y se ignoran las mayúsculas, el formato y la puntuación, salvo puntos y comas entre dígitos. No se puntúan la posición de imágenes ni la estructura de las tablas.

La medición publicada se realizó en un Apple M4 con 16 GB, macOS 27.3, Python 3.12.12, Docling 2.150.0, MLX 0.32.4 y MLX-VLM 0.7.12.

| Modelo | Tiempo en las tres rondas | Errores en la ficha | Errores en la carta | Errores en el comprobante |
|---|---|---:|---:|---:|
| Unlimited-OCR 2 | 35,03 / 38,02 / 44,04 s | 11 | 0 | 0 |
| Granite Docling 258M | 16,12 / 14,46 / 18,84 s | 11 | 0 | 1 |
| SmolDocling 256M | 15,86 / 15,63 / 19,87 s | 12 | 1 | 1 |

Los conteos coincidieron en las tres rondas. La prueba de IBM que aparece en el README tiene su propia metodología y un conjunto distinto de documentos.

## Proponer cambios

Consulta la [hoja de ruta](ROADMAP.md) para ubicar la mejora y ver cómo comprobarla.

Incluye una prueba que reproduzca el problema corregido. Mantén sincronizadas las guías en español e inglés. Revisa `git diff --cached` y deja fuera documentos personales, modelos, registros y resultados generados.
