# Cómo contribuir

La serie 1.0.x está [en mantenimiento](ROADMAP.md). Puedes enviar informes y propuestas en español o inglés.

## Informar de un problema

Usa el [formulario de errores](https://github.com/k-dennett/pdf2md-ocr/issues/new?template=bug.yml). Si el fallo afecta a la seguridad o expone documentos, sigue el [procedimiento privado](SECURITY.md).

Incluye la versión de `pdf2md-ocr --version`, el sistema operativo, Python, el comando utilizado y el resultado esperado. Para problemas de conversión en Mac, revisa la salida de `--doctor` y `--verbose` antes de compartirla. Quita nombres y rutas privadas. Si necesitas incluir un documento, usa datos ficticios.

## Proponer y revisar cambios

En una [propuesta de mejora](https://github.com/k-dennett/pdf2md-ocr/issues/new?template=feature.yml) describe una tarea real, con qué frecuencia se presenta y cómo comprobarías el resultado. Para participar en el cotejo de las referencias o medir el tiempo de revisión, consulta la [guía para coordinar la validación humana](VALIDACION.md).

Para corregir un error incluye un ejemplo mínimo que falle antes del cambio. Comprueba las pruebas en Mac y Linux. Si afecta al OCR, repite la conversión relevante en un Mac con los modelos instalados. Si afecta a las correcciones o la exportación, prueba también decisiones y colecciones anteriores.

Dependabot comprueba semanalmente las dependencias de Python y GitHub Actions. Antes de aceptar una actualización, revisa su compatibilidad con Python 3.12 y las pruebas de instalación. Para cambios en las acciones, comprueba también los permisos que requieren. La integración es manual.

## Ejecutar las pruebas

Desde la raíz del proyecto, puedes probar la interfaz y la detección de texto sin descargar modelos. En Linux se omiten las pruebas que requieren Docling o el entorno de Apple. En Mac con Apple Silicon se instala el entorno completo.

```sh
python3.12 -m venv .venv-test
source .venv-test/bin/activate
python -m pip install -e '.[mcp]'
python -m unittest discover -s tests -v
python benchmarks/critical.py
python benchmarks/known.py
python benchmarks/replay.py
pdf2md-ocr --input examples/sample.pdf --dry-run
deactivate
```

## Comparar conversiones de la versión 1.0.0

La [evaluación en español](EVALUACION.md) incluye los comandos, las referencias y las lecturas de cinco configuraciones. `replay.py` vuelve a puntuar los Markdown guardados sin ejecutar OCR. Si falla, usa `evaluate.py --markdown` sobre la carpeta indicada para localizar las diferencias. Trabaja con las 40 páginas de desarrollo. Mantén aparte las pruebas reservadas. Las 60 páginas de 1.0.0 ya se han medido. Introduce una nueva muestra antes de hacer afirmaciones sobre documentos inéditos. Registra los cambios intencionales en las referencias o las reglas y calcula de nuevo la comparación.

Para comprobar una mejora de extracción, ejecuta `benchmarks/evaluate.py` sobre el mismo grupo y añade `--baseline` con el resumen anterior. Revisa en `results.json` las páginas afectadas antes de aceptar el cambio. Comprueba los errores sin aviso y las celdas sin ubicación, además de los errores de texto. Las pruebas en GitHub utilizan los ejemplos limpios y los que contienen errores, sin descargar modelos ni compartir documentos privados.

## Evaluar la detección de discrepancias

Con el entorno de pruebas activo, ejecuta desde la raíz del proyecto `python benchmarks/critical.py`. No necesitas descargar modelos ni tener los PDF de la colección. El comando muestra los aciertos, las omisiones y las falsas alarmas por tipo. Si alguna cifra difiere de la esperada, termina con un código de error.

Para añadir un caso, escribe dos lecturas ficticias de la misma página en [benchmarks/critical.py](benchmarks/critical.py). Especifica el tipo de dato y los valores esperados en el orden Markdown y referencia. Para una celda, incluye también la fila y la columna. Añade un control con otra presentación del mismo contenido. Una tabla que no se pudo alinear se registra como pendiente de revisión y no cuenta como acierto.

### Resultados de la prueba de 0.4.0

- **38 ejemplos ficticios.** Detectó los 29 cambios previstos en 23 ejemplos, sin omisiones ni avisos adicionales. Los 15 controles quedaron sin falsas alarmas. Se probaron, entre otros casos, un cero perdido en un importe, un cambio de artículo, un párrafo omitido y el intercambio de cifras entre filas y columnas.
- **19 PDF y 720 páginas.** Revisamos por separado los dos formatos generados con 0.3.0 y marcas de página, sin repetir la conversión. Usamos el texto de 588 páginas digitales, RapidOCR local para las 78 que se habían leído con Apple Vision y una transcripción manual de los datos de otra página con dos tablas. RapidOCR no devolvió texto en una contraportada. Las otras 53 páginas estaban en blanco o tenían un fondo decorativo.
- **Cobertura.** Se compararon 1.339 datos de texto y 19 celdas en 219 páginas con datos reconocidos. Solo dos de las 96 tablas editables tenían una segunda tabla con rótulos comparables. En ambos formatos aparecieron los mismos cuatro avisos. La inspección del original confirmó tres problemas en el Markdown y uno en la lectura auxiliar.
- **Errores sembrados.** En copias temporales cambiamos un artículo, una fecha, dos plazos y un porcentaje e intercambiamos cuatro celdas. Se detectaron los nueve cambios además de los cuatro avisos originales.

Estas cifras describen la muestra. Para medir omisiones en toda la colección hace falta una transcripción independiente completa. El texto del propio PDF permite evaluar la exportación, pero puede compartir errores con el Markdown.

## Probar la revisión visual

Ejecuta `python -m unittest discover -s tests -p 'test_visual_review.py'`. Las pruebas comprueban la prioridad de los 38 casos conocidos, el tratamiento de páginas sin evidencia, los recortes, las correcciones y la conservación de las imágenes.

Para comprobar los filtros, abre el [ejemplo de cinco páginas](README.md#probar-la-revisión-en-cinco-páginas) sin decisiones previas. En **Pendientes**, comprueba que hay cuatro páginas críticas y cero importantes. Al pasar a **Todas** con **Importante** seleccionado, debe aparecer la primera página. Tiene dos avisos importantes y tres críticos. Tras corregir los tres datos críticos, esa página debe pasar a prioridad importante. La suma de las tres prioridades pendientes debe coincidir con el total de páginas por revisar.

Para probar el navegador, usa la [revisión visual](README.md#revisión-visual-y-correcciones) con una copia del ejemplo en la que hayas cambiado una cifra. Filtra por gravedad crítica, corrige el valor y descarga el Markdown. Exporta las decisiones, vuelve a generar el informe y comprueba que `--apply-review` genera la misma copia. Cambia la cifra de la referencia y verifica que el programa solicite una nueva revisión. Conserva las muestras con información privada fuera de Git.

### Resultados de la prueba de 0.5.0

- Los 29 cambios conocidos recibieron prioridad crítica. Los 15 controles quedaron sin avisos críticos.
- En los 19 PDF de la prueba de 0.4.0 se revisaron 720 páginas en cada formato. Las cuatro discrepancias quedaron al principio de ambas listas con recortes de las cuatro zonas. En la versión con imágenes hubo otras 96 páginas con avisos importantes y 147 con avisos leves. Una página en la que solo se detectó su número quedó entre los avisos leves.
- En ambos formatos hubo 37 páginas con confianza alta, 178 con media y 4 con baja. En 448 faltaron datos comparables y 53 eran páginas en blanco o decorativas. Estos niveles describen la evidencia disponible para los datos críticos de cada página.
- En el navegador se corrigieron un número de resolución y dos fechas y se confirmó otra fecha que ya estaba bien. Las dos copias que se descargaron coincidieron con las que produjo la terminal. Al repetir el OCR de la página del número corregido y de la fecha confirmada se conservaron las dos decisiones.

## Probar la trazabilidad

Con el entorno activo, instala `jsonschema` para validar el formato y ejecuta `python -m unittest discover -s tests -p 'test_collection.py'`. Sigue el [ejemplo de la ficha de ciencias](EXPORT.md#buscar-una-cita-y-una-celda). Comprueba que el recorte de la segunda fila de datos muestre 4,0 cm y que una marca de figura sin imagen conserve la página sin inventar coordenadas.

### Resultados de la prueba de 0.6.0

Se reutilizaron los Markdown de 0.3.0 y las referencias de 0.4.0. Se validaron los dos JSON contra el esquema y se comprobaron las rutas, el orden y los límites de las coordenadas en los 19 PDF y sus 720 páginas por formato. Las cifras miden cuántas zonas se localizaron. Solo se cotejó visualmente una muestra.

- **Con imágenes y las cuatro decisiones de ejemplo de 0.5.0.** Se localizaron 10.972 de 13.667 párrafos, 1.278 de 2.091 celdas incluidos los encabezados y 269 de 275 figuras. Hubo 23 tablas con todas sus celdas con contenido localizadas, 64 con ubicación parcial y 9 con referencia solo a la página.
- **Solo texto, sin decisiones.** Se localizaron 10.972 de 13.668 párrafos y las mismas celdas. Las 262 marcas de imagen conservaron la página. La diferencia de un párrafo se debe a una corrección que reunió un enlace partido.
- **Revisión.** La versión con imágenes contó tres correcciones y una confirmación en cuatro páginas. Quedaron 243 páginas pendientes, ninguna con prioridad crítica. Se recuperaron desde el JSON una cita, una celda y una figura y se contrastaron los recortes con el original.

## Probar el servidor MCP

Ejecuta `python -m unittest discover -s tests -p 'test_mcp.py' -v` en el entorno de pruebas. Los casos comprueban las referencias, los avisos, la paginación y el rechazo de rutas externas, enlaces simbólicos y archivos sustituidos. Para probar la conexión sin entregar documentos a un asistente, sigue el [ejemplo con la ficha de ciencias](MCP.md#2-probarlo-con-la-ficha-de-ciencias).

Con la instalación completa y el complemento MCP, puedes repetir la prueba con tu [colección exportada](EXPORT.md). Sustituye la ruta del JSON por la tuya.

```sh
python benchmarks/mcp_review.py --root input_pdfs \
  --collection output_markdown/prueba-0.6.0/reports/critical/collection.json --convert
```

El cliente consulta las páginas por MCP y compara el contenido, las referencias, las ubicaciones y las páginas pendientes con la exportación. Busca una cita y consulta una celda en cada PDF que tenga esos datos. Con `--convert` también convierte la primera página exportada de cada documento, recupera su Markdown y comprueba que la consulta predeterminada siga mostrando la fuente revisada. Omite esa opción para probar el modo de solo lectura.

### Resultados de la prueba de 0.7.0

- En los 19 PDF de la colección revisada de 0.6.0 coincidieron las 720 páginas, incluidas 54 sin fragmentos. Se recuperaron 13.667 párrafos, 2.091 celdas y 275 figuras.
- Se recuperaron las 243 páginas pendientes, 96 con prioridad importante y 147 con prioridad leve. La búsqueda localizó una cita en cada PDF. Se consultó una celda en cada uno de los seis documentos con tablas editables.
- Las 19 conversiones temporales de la primera página funcionaron. Esta prueba evalúa el acceso a los resultados y la conversión desde el asistente. La exactitud de la transcripción requiere contrastarla con el PDF.

## Verificar la conversión en un Mac

Sigue la [guía de instalación](README.md#instalación) o la [versión en inglés](README.en.md#install). Para probar cambios del código sin reinstalar, usa `python -m pip install -e .` o `uv pip install -e .` en el entorno completo.

Con el entorno completo y el [complemento MCP](MCP.md), ejecuta `HF_HUB_OFFLINE=1 python -m unittest discover -s tests -v`. Comprueba que no haya errores ni pruebas omitidas. El flujo de macOS en GitHub Actions también verifica el paquete instalado y la versión de la interfaz de terminal. Para probar el OCR real se necesita Metal y el modelo descargado.

```sh
pdf2md-ocr --doctor
pdf2md-ocr --input examples/sample.pdf --mode ocr --output output_markdown/prueba
pdf2md-ocr --input examples/sample.pdf --mode ocr --output output_markdown/prueba --verbose
```

Compara `output_markdown/prueba/text/sample.md` con [el resultado de referencia](examples/sample.md). Comprueba las tres mediciones y la imagen incrustada en la otra versión. Al repetir el comando debe haber cero archivos pendientes.

## Comparar versiones

Para comprobar la reanudación, elige un PDF de al menos diez páginas que combine texto digital y escaneos. En una carpeta nueva, interrumpe con Ctrl+C mientras se procesa el tercer bloque.

```sh
pdf2md-ocr --input informe.pdf --output prueba-03 --pages 1,3,6-10 \
  --block-size 2 --page-markers --quality-report --model granite-docling
```

Repite con `--dry-run` y comprueba que se reutilizarían cuatro páginas. Vuelve a ejecutar el comando original. En ambos Markdown deben aparecer, una sola vez y en este orden, las páginas 1, 3, 6, 7, 8, 9 y 10. Los informes deben identificar el método de cada página y las cuatro reutilizadas. Comprueba que una nueva ejecución omita ambas salidas.

Para medir el tiempo, la memoria y los errores de lectura, instala cada versión en su propio entorno. Descarga Granite Docling y completa la [primera conversión](README.md#primera-conversión) en la 0.3.0 para preparar los modelos de diseño. Ejecuta el siguiente comando en ambos entornos usando **el programa de prueba de la versión 0.3.0** y el ejecutable instalado de cada versión.

```sh
python benchmarks/compare.py --mode auto --model granite-docling --include-margins --runs 1
```

Para contrastar una colección, cronometra el mismo comando de conversión con `/usr/bin/time -l` y una salida nueva por versión. Mantén las opciones y los PDF constantes. Un aviso indica qué revisar. Para medir errores hace falta una transcripción de referencia.

### Resultados de la prueba de 0.3.0

En un M4 con 16 GB ejecutamos una ronda por versión con los modelos ya descargados. Usamos las tres referencias en español, incluimos los márgenes y seleccionamos Granite Docling como modelo visual. Los tiempos incluyen el arranque y la generación de ambos formatos.

| Versión en modo automático | Tiempo | Pico de memoria | Ficha | Carta | Comprobante | Diferencias totales |
|---|---:|---:|---:|---:|---:|---:|
| 0.2.0 | 21,81 s | 3,02 GB | 0 | 0 | 1 | 1 de 316 |
| 0.3.0 | 62,07 s | 4,35 GB | 0 | 1 | 1 | 2 de 316 |

En esta muestra pequeña iniciar varios motores resultó más lento. En la carta se perdió una tilde. En el comprobante, la primera lectura agrupó los importes en una columna separada de los rótulos. El programa volvió a leer la página con Granite y señaló las filas para revisión.

También probamos una colección local de **19 PDF y 720 páginas** con `--page-markers --include-margins --quality-report --model granite-docling`. El programa extrajo 144 páginas directamente, analizó 445 con Docling sin OCR, leyó 78 con Apple Vision y distinguió 43 en blanco y 10 fondos decorativos.

Interrumpimos un documento mixto de 372 páginas después de las primeras 16. Al reanudar se reutilizaron los dos bloques y se retomó la lectura en la página 17. Los marcadores y las filas de los informes coincidieron con la numeración física en los 38 archivos de salida. Se verificaron 275 imágenes incrustadas. Al repetir el comando quedaron cero PDF pendientes.

La conversión completa sumó 14 min 47 s entre ambas ejecuciones, con un pico de 4,63 GB. El tiempo varía con la carga del Mac. Quedaron avisos en 165 páginas de 15 PDF. Esta colección carece de transcripción de referencia, así que esos avisos no permiten calcular una tasa de error.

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
