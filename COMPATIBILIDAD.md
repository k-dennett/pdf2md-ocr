# Usar y actualizar pdf2md-ocr 1.0.0

## Elegir el equipo

Usa **Python 3.12**. Para comprobar el entorno, ejecuta `python --version` y `pdf2md-ocr --version` con el entorno activado.

| Tarea | Mac con Apple Silicon | Linux |
|---|---|---|
| Crear Markdown a partir de los PDF | Sí, con Metal y Python arm64. Consulta los requisitos de macOS abajo. | Sin soporte para la conversión |
| Previsualizar el trabajo con `--dry-run` | Sí | Sí |
| Revisar Markdown existente, guardar correcciones y exportar JSON | Sí | Sí, sin instalar Docling ni MLX |
| Consultar una colección por MCP | Con el complemento | Con el complemento y `--read-only` |
| Repetir los controles con errores conocidos | Sí | Sí |
| Medir conversión y memoria con los motores de la prueba | Sí | Puedes puntuar Markdown ya generado |

El diagnóstico del programa exige macOS 14 o posterior. Comprueba también [qué versión de macOS requiere MLX](https://ml-explore.github.io/mlx/build/html/install.html) para la instalación con pip. Puede exigir una versión posterior. Usa Python 3.12 nativo para Apple Silicon, disponible en [Python.org](https://www.python.org/downloads/macos/) o con `brew install python@3.12`. Reserva unos 10 GB para instalar el programa y el modelo predeterminado, además de espacio para tus archivos.

La prueba local usó un Mac M4 de 16 GB y un contenedor Linux arm64 con Python 3.12. La instalación en Windows y Mac Intel queda sin validar. El diagnóstico `--doctor` comprueba las condiciones para **convertir** en Mac. Para comprobar la **revisión** en Linux usa el ejemplo de abajo.

## Instalación para revisar

Descarga el [repositorio de GitHub](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip) y descomprímelo. El [paquete homónimo de PyPI](https://pypi.org/project/pdf2md-ocr/) pertenece a otro proyecto. Desde la carpeta que contiene `pyproject.toml`, con Python 3.12 disponible, ejecuta lo siguiente.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --version
python benchmarks/known.py
```

El control debe detectar los **12 cambios** y dejar limpias las **60 páginas** de referencia. Con `python benchmarks/replay.py` puedes comprobar las cifras de los cinco métodos sin ejecutar OCR. Para abrir el ejemplo en tu equipo sigue [la demostración de revisión](README.md#probar-la-revisión-en-cinco-páginas). Para convertir PDF en Mac consulta la [instalación completa](README.md#instalación). El [servidor para asistentes](MCP.md) se instala por separado con `python -m pip install '.[mcp]'`.

## Actualizar desde 0.7.0

1. Exporta tus decisiones desde **Decisiones → Exportar JSON**. Conserva también el Markdown que editaste a mano. Si estás a mitad de una conversión, conviene terminarla antes de cambiar de versión.
2. Obtén el código actualizado y activa el entorno. Ejecuta `python -m pip install --upgrade .` o `python -m pip install --upgrade '.[mcp]'` si usas el servidor. Con uv puedes usar `uv pip install .` o `uv pip install '.[mcp]'`. Comprueba que `pdf2md-ocr --version` indique `1.0.0`.
3. Añade `--dry-run --verbose` al comando habitual. Con los mismos PDF y opciones se reutilizan los documentos ya terminados en 0.7.0. Una conversión interrumpida puede tener que volver a leer bloques al actualizar.
4. Para aprovechar la nueva lectura de tablas, genera una copia en otra carpeta. Si solo necesitas revisar resultados anteriores, pasa directamente a `--audit`.

```sh
pdf2md-ocr --input input_pdfs --output salida-1 --page-markers --quality-report
pdf2md-ocr --input input_pdfs --audit salida-1/with-images \
  --output revision-1 --visual-review --export-json --check-paragraphs
```

Usa las mismas referencias al volver a aplicar tus decisiones. Añade `--apply-review decisiones.json` al último comando. Las decisiones siguen en formato 1. Al aplicar una corrección pendiente de verificación, comprueba el estado en `revision-1/reports/critical/REVISIONES.md`. Las correcciones incompatibles se dejan pendientes. Los archivos revisados se guardan en `revision-1/reviewed/`.

**Al cambiar de equipo**, conserva una copia del Markdown revisado junto al JSON. El mismo PDF puede verse ligeramente distinto si cambia el sistema o el lector. En la [prueba entre Mac y Linux](EVALUACION.md#del-aviso-a-la-corrección), hubo que confirmar de nuevo las cuatro correcciones en el segundo equipo. El programa evita aplicar decisiones antiguas si ha cambiado la página visible o la lectura que las sustentaba.

El [JSON de la colección](EXPORT.md) mantiene la versión 1. Se admite un enlace opcional a la tabla de la página anterior. Los lectores deben tolerar campos adicionales y nuevos motivos de revisión. El cronómetro añade `review_seconds` al archivo de decisiones solo si se utilizó. Los comandos y formatos documentados son la interfaz de uso. Los informes de texto están pensados para personas. Para integrar el resultado usa el JSON y el código de salida.

## Recuperar el trabajo

| Problema | Qué hacer |
|---|---|
| Cierre, corte de corriente o Ctrl+C | Repite el mismo comando, con el mismo PDF, selección, modelos, tamaño de bloque y destino. Usa antes `--dry-run` para ver las páginas reutilizables. Se repite el bloque incompleto. |
| Cambió el original mientras se leía | Espera a que termine la escritura del PDF. Verifica que sea la versión correcta y vuelve a ejecutar el comando. |
| Cambió un Markdown durante la conversión | Conserva esa edición y repite el comando con otro `--output`. |
| Quedó una salida pendiente | Repite la conversión. Si ya se guardó una de las dos versiones, la otra se puede completar por separado. |
| Falta espacio o memoria | Libera espacio, prueba `--format text`, reduce la selección o elige `--model granite-docling`. Para nuevos trabajos largos puedes usar `--block-size 2`. |
| Falta un modelo sin conexión | En Mac, con conexión, usa `--doctor` y prepara los modelos que requiera tu comando. La primera lectura con análisis de diseño también puede descargarlos. |
| Faltan páginas o marcadores | Usa una línea `<!-- Página 3 -->` por página física o vuelve a convertir con `--page-markers`. Las marcas completas `<!-- pdf-page: 3 -->` también son válidas. En maehr/pdf2md usa `--split none --preserve-pages`. |
| El navegador perdió los cambios | Importa el JSON de decisiones o regenera el informe con `--apply-review`. El historial local del navegador depende de la ruta. |

Usa `--force` solo cuando quieras volver a generar los resultados solicitados. Hace que se descarte el avance reutilizable de esa ejecución.

## Automatizar la revisión

```sh
pdf2md-ocr --input input_pdfs --audit salida-1/text --output control \
  --export-json --check-paragraphs --fail-on critical
```

| Código de salida | Significado |
|---|---|
| `0` | Ejecución completada. Si elegiste un umbral, no quedan avisos que lo alcancen. |
| `1` | Falló la operación o faltan páginas solicitadas en el Markdown. Revisa los archivos indicados antes de usar el resultado. |
| `2` | Argumentos o plataforma incompatibles. |
| `3` | Se generaron los informes y quedan revisiones pendientes que alcanzan el umbral elegido. |
| `130` | Interrupción con Ctrl+C. |

Con `--fail-on critical` se detiene la entrega por avisos críticos. `important` incluye también avisos importantes, como una tabla que no se pudo verificar, un escaneo sin otra lectura o una posible omisión. `any` incluye los leves. El umbral se comprueba después de aplicar las decisiones compatibles. Sin esa opción, una discrepancia por sí sola no cambia el código de salida. La consola puede contar discrepancias originales ya resueltas. Para ver lo que aún requiere atención, consulta `REVISIONES.md`.

## Qué queda fuera de la comprobación automática

- Un texto digital puede repetir los errores de la exportación. Usa una lectura independiente para datos decisivos. Si falta una referencia para una página, se intenta usar el texto del PDF. Comprueba el origen y el número de celdas y datos contrastados.
- Una omisión breve, una reformulación o un error compartido por ambas lecturas puede pasar inadvertido. La búsqueda de párrafos ignora texto corto y repetido. Solo identifica traslados a páginas incluidas en la revisión.
- Las cifras manuscritas, tachaduras, celdas combinadas o filas sin rótulo requieren cotejo visual. Las continuaciones de tablas son sugerencias. Las dos partes conservan sus páginas.
- Se evalúa la transcripción. El contenido de una firma, la autenticidad del documento y la validez de lo escrito requieren otras verificaciones.
- Los informes, las imágenes y las decisiones pueden incluir todo el contenido original. Guárdalos con la misma privacidad que los PDF y comprueba qué recibe tu asistente antes de compartir extractos.
