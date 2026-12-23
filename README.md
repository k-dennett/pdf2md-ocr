# pdf2md-ocr

**Convierte PDF a Markdown y comprueba las cifras y citas frente al original.** Si dos cantidades cambian de columna, puedes ver la fila en el PDF, corregir la copia y guardar la decisión para la próxima revisión.

[1.0.0 estable](https://github.com/k-dennett/pdf2md-ocr/releases/tag/v1.0.0) · [En mantenimiento](ROADMAP.md) · [Guía de uso](docs/USO.md) · [Informar de un error](https://github.com/k-dennett/pdf2md-ocr/issues/new?template=bug.yml) · [Seguridad](SECURITY.md)

| Quiero… | Equipo | Por dónde empezar |
|---|---|---|
| Convertir un PDF o una carpeta | Mac con Apple Silicon y Metal | [Primera conversión](#primera-conversión) |
| Revisar un Markdown existente, incluso de otro conversor | Mac con Apple Silicon o Linux | [Ejemplo sin descargar modelos](#probar-la-revisión-en-cinco-páginas) |
| Buscar una cita o comprobar una celda desde otra aplicación | Mac con Apple Silicon o Linux | [Exportación JSON](EXPORT.md) · [Asistentes MCP](MCP.md) |

La conversión y la revisión se ejecutan localmente. Los mensajes y los informes están en español. Protege las copias y los informes igual que los PDF. Si conectas un asistente, comprueba qué información recibe.

## Instalación

Usa **Python 3.12** e instala desde este repositorio. El [paquete del mismo nombre en PyPI](https://pypi.org/project/pdf2md-ocr/) pertenece a otro proyecto.

```sh
git clone https://github.com/k-dennett/pdf2md-ocr.git
cd pdf2md-ocr
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --version
```

Si prefieres [descargar el ZIP](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip), descomprímelo y empieza en la tercera línea desde la carpeta que contiene `pyproject.toml`. En otra terminal, vuelve a esa carpeta y activa el entorno con `source .venv/bin/activate`.

[Requisitos para Mac y Linux](COMPATIBILIDAD.md#elegir-el-equipo) · [Instalar con uv](docs/USO.md#instalar-con-uv) · [Actualizar](#actualizar-a-la-versión-100)

## Probar la revisión en cinco páginas

Desde la carpeta del proyecto, compara un [PDF ficticio](benchmarks/es/desarrollo/pdf/biblioteca.pdf) con una [lectura con errores](benchmarks/es/errores/biblioteca.md) y una [transcripción de referencia](benchmarks/es/desarrollo/reference/biblioteca.md). Funciona en Mac y Linux sin descargar modelos.

```sh
pdf2md-ocr --input benchmarks/es/desarrollo/pdf/biblioteca.pdf \
  --audit benchmarks/es/errores/biblioteca.md \
  --reference benchmarks/es/desarrollo/reference/biblioteca.md \
  --check-paragraphs --visual-review --export-json --output revision-ejemplo
```

Abre **`revision-ejemplo/reports/critical/index.html`** en el navegador. Encontrarás **12 discrepancias en cuatro páginas**. En la primera, el PDF dice «artículo 15» y el Markdown dice «artículo 16». En la cuarta, las cantidades 25 y 75 están intercambiadas.

![Corrección del artículo 16 por el 15 tras comprobar la página original](examples/critical-review.gif)

<a name="revisión-visual-y-correcciones"></a>

Pulsa **Corregir** y luego **Descargar Markdown** para guardar una copia. Los originales quedan intactos. Para reutilizar las correcciones, elige **Decisiones → Exportar JSON** antes de cerrar.

[Ver una imagen fija](examples/critical-review.png) · [Volver a aplicar decisiones](docs/USO.md#revisión-visual-y-correcciones) · [Revisar una tabla sin transcripción](docs/USO.md#revisar-una-tabla-sin-transcripción)

## Primera conversión

En un Mac con Apple Silicon, prueba la [ficha de ciencias](examples/sample.pdf). El primer comando muestra el trabajo previsto sin escribir archivos ni descargar modelos. El segundo genera ambas versiones de Markdown y sus informes.

```sh
pdf2md-ocr --input examples/sample.pdf --model granite-docling --quality-report --page-markers --dry-run
pdf2md-ocr --input examples/sample.pdf --model granite-docling --quality-report --page-markers
```

La primera vez que se analiza el diseño se descargan unos 530 MB. El modelo visual se descarga solo si hace falta. Compara la tabla y la ilustración con el [resultado de ejemplo](examples/sample.md).

| Dentro de `output_markdown/` | Contenido |
|---|---|
| `text/sample.md` | Texto, tablas y marcadores de imagen |
| `with-images/sample.md` | El mismo documento con las imágenes incrustadas |
| `reports/with-images/sample.revision.md` | Método de lectura y avisos por página |

<a name="qué-aporta-frente-a-docling"></a>
<a name="qué-aporta-al-convertir-una-colección"></a>
<a name="cómo-se-lee-cada-página"></a>

El modo automático elige cómo leer cada página. Usa texto directo, [Docling](https://github.com/docling-project/docling), Apple Vision o un modelo visual según el contenido. En una carpeta conserva las subcarpetas y omite los documentos que ya están al día. [Cómo se lee cada página](docs/USO.md#cómo-se-lee-cada-página).

## Qué modelo elegir

| Memoria del Mac | Recomendación |
|---|---|
| 8 GB | Empieza con `--model granite-docling --pages 1` o prueba `--model smoldocling`. |
| 16 GB o más | Prueba `--model unlimited-ocr-2`, el predeterminado, para escaneos y tablas. |

<a name="qué-tan-bueno-es-el-ocr"></a>
<a name="prueba-local-en-español"></a>
<a name="comparación-con-otros-modelos-de-ia"></a>

En un M4 de 16 GB, Granite tardó 16,1 s y Unlimited-OCR 2 tardó 38,0 s en convertir tres PDF de una página. Es una muestra pequeña. [Mediciones de OCR](EVALUACION.md#prueba-local-en-español) · [Comparación de modelos](EVALUACION.md#comparación-con-otros-modelos-de-ia) · [Evaluación de 60 páginas](EVALUACION.md) · [Validación humana pendiente](VALIDACION.md).

## Revisar el resultado

<a name="comprobar-datos-críticos"></a>
<a name="comprobar-markdown-de-otro-conversor"></a>

Para revisar la conversión anterior, ejecuta este comando y abre `revision-ficha/reports/critical/index.html`. Para otros documentos, sustituye las rutas del PDF y del Markdown. Si hay varias páginas, conserva los marcadores de página.

```sh
pdf2md-ocr --input examples/sample.pdf --audit output_markdown/text/sample.md \
  --visual-review --output revision-ficha
```

**Comprueba las cifras y las citas en el PDF aunque no haya avisos.** En escaneos, añade una transcripción independiente con `--reference`. [Qué datos se comprueban](docs/USO.md#comprobar-datos-críticos) · [Markdown de otro conversor](docs/USO.md#comprobar-markdown-de-otro-conversor).

<a name="actualizar-desde-la-versión-010"></a>
<a name="actualizar-a-la-versión-030"></a>
<a name="actualizar-a-la-versión-040"></a>
<a name="actualizar-a-la-versión-050"></a>
<a name="actualizar-a-la-versión-060"></a>
<a name="actualizar-a-la-versión-070"></a>

## Actualizar a la versión 1.0.0

Antes de actualizar, exporta las decisiones y guarda tus ediciones manuales. Con el código actualizado y el entorno activo, ejecuta `python -m pip install --upgrade .` y comprueba la versión con `pdf2md-ocr --version`. [Actualizar desde 0.7.0, conservar correcciones y actualizar MCP](COMPATIBILIDAD.md#actualizar-desde-070).

## Más opciones

<a name="convertir-una-carpeta-o-elegir-páginas"></a>
<a name="reanudar-una-conversión"></a>
<a name="preparar-el-mac-para-trabajar-sin-conexión"></a>
<a name="recuperar-texto-con-un-segundo-modelo"></a>
<a name="localizar-citas-tablas-y-figuras"></a>
<a name="consultar-pdf-desde-un-asistente"></a>
<a name="si-algo-falla"></a>

- [Convertir carpetas o elegir páginas](docs/USO.md#convertir-una-carpeta-o-elegir-páginas) · [Reanudar sin perder avances](docs/USO.md#reanudar-una-conversión)
- [Trabajar sin conexión](docs/USO.md#preparar-el-mac-para-trabajar-sin-conexión) · [Recuperar texto con otro modelo](docs/USO.md#recuperar-texto-con-un-segundo-modelo)
- [Localizar citas y celdas](EXPORT.md#buscar-una-cita-y-una-celda) · [Conectar un asistente](MCP.md) · [Automatizar la revisión](COMPATIBILIDAD.md#automatizar-la-revisión)
- [Solución de problemas](docs/USO.md#si-algo-falla) · [Comparar herramientas](COMPARACION.md) · [Contribuir](CONTRIBUTING.md) · [Historial](CHANGELOG.md) · [Licencia MIT](LICENSE)
