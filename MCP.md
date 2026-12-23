# Consultar PDF desde un asistente

El servidor opcional **pdf2md-ocr-mcp** permite buscar una cita, recuperar una celda y consultar los avisos de una página desde un asistente compatible con MCP. Puedes darle acceso de solo lectura a una colección revisada o permitir conversiones temporales.

Elige una carpeta que contenga únicamente los PDF que quieres poner a disposición del asistente. El servidor funciona en tu equipo. El asistente recibe los fragmentos que solicite y puede enviarlos a su proveedor según su configuración. Evita compartir documentos privados con asistentes que no estén autorizados para recibirlos.

## 1. Instalar el complemento

En Mac puedes convertir y consultar. En Linux usa `--read-only` con una colección que ya hayas [exportado en JSON](EXPORT.md). Puedes generarla con `--audit` y `--export-json` en el propio equipo a partir de los PDF y el Markdown por página. Consulta la [guía de compatibilidad](COMPATIBILIDAD.md).

Desde la raíz del repositorio, activa el entorno de Python 3.12 de la [instalación habitual](README.md#instalación).

```sh
source .venv/bin/activate
python -m pip install --upgrade '.[mcp]'
pdf2md-ocr-mcp --version
```

Con uv puedes usar `uv pip install '.[mcp]'`. El comando habitual `pdf2md-ocr` funciona también sin este complemento.

## 2. Probarlo con la ficha de ciencias

Genera la colección con los archivos de ejemplo. No hace falta descargar modelos para esta prueba.

```sh
pdf2md-ocr --input examples/sample.pdf --audit examples/sample.md \
  --export-json --output revision-ficha
python benchmarks/mcp_review.py --root examples \
  --collection revision-ficha/reports/critical/collection.json
```

La segunda orden abre una sesión MCP, consulta el documento, compara los fragmentos y avisos con el JSON y cierra la sesión. Debe informar de un documento, una página y doce celdas, incluidos los encabezados.

## 3. Conectar el asistente

En la configuración de servidores MCP locales de tu asistente, elige el transporte `stdio`. El asistente inicia el proceso. Si lo ejecutas directamente, quedará esperando mensajes de protocolo en la terminal.

Usa rutas absolutas. Puedes obtenerlas con `command -v pdf2md-ocr-mcp` y `pwd`. Este ejemplo sirve para clientes que aceptan la clave `mcpServers`. Sustituye `/ruta/pdf2md-ocr` por la ruta del repositorio. Si tu cliente pide los campos por separado, usa el mismo comando y argumentos.

```json
{
  "mcpServers": {
    "pdf2md-ocr": {
      "command": "/ruta/pdf2md-ocr/.venv/bin/pdf2md-ocr-mcp",
      "args": [
        "--root", "/ruta/pdf2md-ocr/examples",
        "--collection", "/ruta/pdf2md-ocr/revision-ficha/reports/critical/collection.json",
        "--read-only"
      ]
    }
  }
}
```

Prueba estas solicitudes en el asistente.

- «Busca “medimos la altura” y cita el documento y la página. Indica si queda algo por revisar».
- «En la primera tabla de la página 1 de sample.pdf, ¿qué altura alcanzó la planta el día 4? Comprueba la fila y la columna».

La segunda respuesta debe incluir **4,0 cm**, página 1, tabla 1, fila 2, columna 2. Puedes [recortar esa celda desde el PDF](EXPORT.md#buscar-una-cita-y-una-celda) para comprobar el resultado.

## Usar tu colección

Genera una [exportación JSON](EXPORT.md) con `--input input_pdfs` y cambia las dos rutas del ejemplo a la carpeta de PDF y al archivo `collection.json` resultante. Para conservar las revisiones, usa `--apply-review decisiones.json` al exportar y añade la misma referencia que utilizaste para comparar los documentos.

- **Solo consultas.** Mantén `--read-only` y `--collection`. Únicamente se ofrecen consultas. Las páginas disponibles son las que se exportaron.
- **Conversión y consultas.** Quita `--read-only`. Puedes prescindir de `--collection` si quieres empezar solo con la carpeta de PDF. En ese caso, pide al asistente que convierta las páginas que quieres consultar. Por ejemplo, «Lista los documentos, convierte las páginas 1 y 3 del acta y devuelve el Markdown de la página 3».
- **Cambios en los archivos.** La colección se carga al inicio. Si agregas o cambias PDF, o guardas decisiones nuevas, vuelve a exportar cuando corresponda y reinicia el servidor desde el cliente. Si mueves los PDF o el JSON, comprueba que los enlaces de la exportación sigan apuntando a los originales.

La conversión usa la lectura automática de la herramienta de terminal, con los modelos disponibles en el Mac. [Prepara los modelos antes de trabajar sin conexión](docs/USO.md#preparar-el-mac-para-trabajar-sin-conexión). Los resultados nuevos son de texto y duran hasta cerrar la sesión. Para guardar Markdown o revisar imágenes de forma permanente, usa la terminal. Para documentos largos, pide páginas concretas.

## Herramientas disponibles

| Herramienta | Para qué sirve |
|---|---|
| `list_documents` | Lista los nombres relativos autorizados y cuántas páginas hay en la colección y en la sesión. |
| `search` | Busca una frase literal con `query`. Ignora mayúsculas y espacios repetidos. Admite filtros por `document`, `page` y `kind` (`paragraph`, `cell` o `figure`). Para figuras busca en el texto alternativo. |
| `read_page` | Devuelve los fragmentos de `document` y `page` en orden de lectura. Incluso una página vacía conserva su referencia. |
| `get_cell` | Recupera una celda por `document`, `page`, `table`, `row` y `column`. Tabla y columna comienzan en 1. La fila 0 es el encabezado. |
| `list_pending` | Devuelve las páginas pendientes y sus avisos completos. Admite `document`, `page` y `min_priority` de 1 (leve) a 3 (crítica). |
| `convert_pdf` | Convierte `document` y devuelve un resumen y la primera página. `pages` admite selecciones como `"1,3,7-10"`. Si lo omites, convierte todo el PDF. |
| `read_markdown` | Lee el texto de una página convertida en la sesión, en bloques de hasta 8.000 caracteres. |

Las consultas de contenido aceptan `source`. El valor predeterminado `auto` da prioridad a las páginas de `collection` y usa `conversion` para las demás. Elige `conversion` para examinar la nueva lectura aunque ya haya una página revisada. `read_markdown` siempre lee la conversión temporal.

Los listados y las búsquedas admiten `limit` de 1 a 25, con 10 resultados por defecto. Para continuar, pasa `next_offset` como `offset` hasta recibir `null`. Una búsqueda puede devolver un extracto de un párrafo largo. Usa `read_page` para recuperar todas sus partes.

Cada fragmento conserva el documento, el número físico de página, la fuente de la lectura, el enlace relativo a la carpeta autorizada, el identificador del elemento y la zona cuando se conoce. Si `bbox` es `null`, consulta la página completa. El bloque `review` incluye la confianza, el estado, el número de avisos pendientes y hasta cinco motivos resumidos. Usa `list_pending` para ver el detalle. Las páginas sin convertir ni exportar quedan fuera de la búsqueda.

## Alcance del acceso

La carpeta se fija al iniciar el servidor mediante `--root`. Elige el nombre exacto entregado por `list_documents`. Se rechazan rutas externas, enlaces simbólicos y archivos sustituidos tras iniciar la sesión. El asistente no puede elegir una carpeta de salida, modificar las decisiones de revisión ni cargar otros archivos de colección. Proporciona únicamente un JSON de confianza generado para esos PDF.

El servidor utiliza el [SDK de Python de MCP](https://github.com/modelcontextprotocol/python-sdk) y el [transporte local por entrada y salida estándar](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports#stdio). No abre un puerto de red.
