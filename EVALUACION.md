# Evaluación en español de pdf2md-ocr 1.0.0

Esta prueba responde a tres preguntas. ¿Se conserva lo que está escrito en el PDF? ¿Cada cantidad queda bajo la columna correcta? ¿Los avisos permiten encontrar los errores que quedan?

**Validación humana pendiente.** El [protocolo de revisión independiente](VALIDACION.md) incluye el cotejo de las 60 páginas y una prueba cronometrada con y sin visor. Los paquetes usan solo documentos ficticios. Aún no hay una medida de ahorro de tiempo para personas.

[Resultados](#resultados-de-la-versión-100) · [Primera reserva](#qué-ocurrió-en-la-primera-reserva) · [Colección de 19 PDF](#prueba-de-funcionamiento-con-los-19-pdf-locales) · [Cómo se mide](#cómo-se-mide) · [Volver a convertir](#repetir-las-conversiones) · [Modelos de OCR](#prueba-local-en-español)

## Repetir los controles en Mac o Linux

Con [Python 3.12 y el proyecto instalado](COMPATIBILIDAD.md#instalación-para-revisar), ejecuta estos comandos desde la raíz del repositorio. Los tres funcionan sin modelos ni conexión.

```sh
python benchmarks/critical.py
python benchmarks/known.py
python benchmarks/replay.py
```

| Control | Resultado esperado |
|---|---|
| [Casos breves](benchmarks/critical.py) | 29 discrepancias detectadas en 38 ejemplos, 15 controles sin falsas alarmas. Un ejemplo puede contener varios cambios. |
| [Documento con cambios conocidos](benchmarks/es/errores/biblioteca.md) | 12 de 12 cambios identificados en la página correcta y cero avisos extra. |
| Referencias limpias comparadas con copias idénticas | 60 páginas, 180 valores y 72 celdas numéricas. Ninguna discrepancia ni hueco en la comparación. |
| [Lecturas de cinco configuraciones](benchmarks/es/resultados) | Los 15 resultados de calidad coinciden con la puntuación guardada. |

Los controles fallan si se pierde un caso o aparece una alerta inesperada. En la [demostración visual](README.md#probar-la-revisión-en-cinco-páginas) se puede comprobar cada cambio en el PDF. El programa conserva las marcas de página de otros conversores.

| Página del ejemplo | Errores introducidos |
|---|---|
| 1 | Artículo 15 cambiado a 16, folio 0017-A a 0071-A, plazo de 30 a 20 días hábiles, una frase suprimida y otra trasladada a la página 2. |
| 2 | Resolución 412 cambiada a 421, fecha 06/03/2025 a 08/03/2025 y monto $1.500.000 a $150.000. |
| 3 | 75 % cambiado a 57 % e Inés Rojas a Inés Rosas. |
| 4 | Dos cantidades de la fila Costa, 25 y 75, intercambiadas entre Préstamos y Reservas. |
| 5 | Control sin cambios. |

Una referencia limpia comprueba que el evaluador reconoce sus datos y que el auditor respeta las coincidencias. La prueba de conversión usa el PDF como entrada. La referencia se entrega al auditor después de obtener el Markdown.

## Muestra pública

Los doce PDF y sus transcripciones son ficticios y se distribuyen con la [licencia MIT del proyecto](LICENSE). Cada documento incluye cinco páginas en el mismo orden. Hay una comunicación digital, un escaneo sin texto digital con ruido e inclinación, un formulario, una tabla numérica y un acta con nota y firma simulada. No se puntúa el trazo de la firma.

| Grupo | Uso | Material |
|---|---|---|
| Desarrollo, 40 páginas | Diagnosticar errores y comprobar modificaciones | [8 PDF](benchmarks/es/desarrollo/pdf) y [referencias](benchmarks/es/desarrollo/reference) |
| Primera reserva, 10 páginas (`final`) | Prueba inicial con el método y la puntuación fijados en `2d3bad4`. Una de sus tablas reveló un fallo. | [2 PDF](benchmarks/es/final/pdf) y [referencias](benchmarks/es/final/reference) |
| Confirmación, 10 páginas (`confirmacion`) | Comprobar la corrección en documentos nuevos, fijados en `3a5555d` antes de convertirlos. | [2 PDF](benchmarks/es/confirmacion/pdf) y [referencias](benchmarks/es/confirmacion/reference) |

Las transcripciones se prepararon antes de convertir los documentos. El asistente cotejó visualmente cada página con su contenido y comprobó los [datos anotados](benchmarks/es/cases.json). No hubo una validación humana independiente. Las páginas de confirmación usan otros textos, cifras, rótulos, alineaciones de tabla y tipos de letra. Comparten familias de diseño con las de desarrollo. En futuras versiones, las 60 páginas serán una prueba de regresión conocida.

El programa comprueba que los PDF y las referencias coincidan con la muestra registrada. Para verificar una referencia manualmente, abre el PDF y el Markdown del mismo nombre. Coteja primero el cuerpo, después el encabezado y el pie. Sigue cada fila en el PDF de izquierda a derecha y confirma las dos cantidades bajo su rótulo. Si corriges la muestra, identifica el cambio y vuelve a ejecutar todas las versiones sobre esa misma muestra.

## Resultados de la versión 1.0.0

**El beneficio principal es saber qué revisar.** En esta muestra pdf2md-ocr conservó los 180 datos anotados y ubicó bien 68 de 72 cantidades. Señaló las otras cuatro con su fila y columna. El modo `best` de maehr/pdf2md ubicó las 72 y perdió tres datos de texto. El modo `fast` fue el más rápido en esta ejecución. Los resultados dependen de los documentos y del equipo.

### Comparación automática

Se usaron las mismas 60 páginas con los cinco métodos. Se incluyen 40 páginas de desarrollo y 10 que ya habían revelado un problema. Los totales describen la muestra completa. **Las diez páginas de confirmación son la prueba con material nuevo.** Las cifras siguientes corresponden a la conversión antes de corregir a mano.

| Conversor | Errores de cuerpo / 3.027 palabras | Errores de margen / 545 palabras | Datos correctos / 180 | Celdas correctas / 72 | Conversión | Pico |
|---|---:|---:|---:|---:|---:|---:|
| pdf2md-ocr 1.0.0 | 4 (0,13 %) | 2 | 180 | 68 | 82,4 s | 2.673 MB |
| pdf2md-ocr 0.7.0 | 56 (1,85 %) | 2 | 180 | 4 | 81,2 s | 2.672 MB |
| maehr/pdf2md `fast` | 56 (1,85 %) | 185 | 180 | 4 | 76,7 s | 2.562 MB |
| maehr/pdf2md `best` | 49 (1,62 %) | 166 | 177 | 72 | 278,1 s | 4.097 MB |
| Docling con Apple Vision | 58 (1,92 %) | 3 | 179 | 4 | 88,0 s | 3.511 MB |

[Markdown y recuentos por grupo y conversor](benchmarks/es/resultados/README.md). Los tiempos suman doce procesos nuevos por configuración. Se midió la serie completa tras terminar los ajustes, en orden secuencial, con los modelos disponibles localmente. La carga del equipo varió. Cada tiempo es una observación y las diferencias pequeñas se deben interpretar con cautela. El tratamiento de los márgenes también responde a distintas preferencias de lectura. Por ejemplo, maehr/pdf2md elimina algunos encabezados repetidos.

| Errores en el cuerpo | Digital, 932 palabras | Escaneo, 607 | Formulario, 368 | Página de tabla, 514 | Nota y firma, 606 |
|---|---:|---:|---:|---:|---:|
| pdf2md-ocr 1.0.0 | 0 | 0 | 0 | 4 | 0 |
| pdf2md-ocr 0.7.0 | 0 | 0 | 0 | 56 | 0 |
| maehr/pdf2md `fast` | 0 | 0 | 0 | 56 | 0 |
| maehr/pdf2md `best` | 10 | 31 | 2 | 4 | 2 |
| Docling con Apple Vision | 0 | 2 | 0 | 56 | 0 |

**La mejora frente a 0.7.0 y `fast` se concentra en las tablas.** Los tres tuvieron los mismos resultados en el resto del cuerpo. En el texto de los escaneos se midieron solo 607 palabras en español con ruido simulado. Conviene probar otros diseños antes de elegir un motor para una colección nueva.

| Datos correctos y celdas correctas | [Desarrollo](benchmarks/es/resultados/desarrollo) | [Primera reserva repetida](benchmarks/es/resultados/final) | [Confirmación](benchmarks/es/resultados/confirmacion) |
|---|---:|---:|---:|
| pdf2md-ocr 1.0.0 | 120/120 · 44/48 | 30/30 · 12/12 | 30/30 · 12/12 |
| pdf2md-ocr 0.7.0 | 120/120 · 4/48 | 30/30 · 0/12 | 30/30 · 0/12 |
| maehr/pdf2md `fast` | 120/120 · 4/48 | 30/30 · 0/12 | 30/30 · 0/12 |
| maehr/pdf2md `best` | 119/120 · 48/48 | 29/30 · 12/12 | 29/30 · 12/12 |
| Docling con Apple Vision | 119/120 · 4/48 | 30/30 · 0/12 | 30/30 · 0/12 |

Se conserva un [ensayo anterior con una incidencia de GPU](benchmarks/es/resultados/incidencia-mlx). En el documento `feria` se agotó el tiempo de espera de Metal. El modo `best` usó Docling como respaldo en las páginas 3, 4 y 5, y obtuvo 42 de 48 celdas correctas en desarrollo. En la serie completa se verificó que `best` empleara el modelo visual en las 60 páginas. Se informan los resultados de esa serie íntegra, sin combinar páginas de ejecuciones distintas.

### Utilidad de los avisos

Una vez convertido cada PDF se pasó la salida por **el mismo auditor de 1.0.0**. La comprobación con referencia compara los datos de la transcripción y las celdas. La última columna mide otra tarea, buscar errores de tabla usando únicamente el PDF y el Markdown. Los avisos de esta tabla los genera pdf2md-ocr.

| Markdown de entrada | Errores de datos y celdas | Con aviso específico | Sin aviso | Avisos específicos adicionales | Errores de celda localizados solo con el PDF |
|---|---:|---:|---:|---:|---:|
| pdf2md-ocr 1.0.0 | 4 | 4 | 0 | 0 | 4/4 |
| pdf2md-ocr 0.7.0 | 68 | 68 | 0 | 0 | 68/68 |
| maehr/pdf2md `fast` | 68 | 68 | 0 | 0 | 68/68 |
| maehr/pdf2md `best` | 3 | 3 | 0 | 0 | Sin errores de celda |
| Docling con Apple Vision | 69 | 69 | 0 | 0 | 68/68 |

En 0.7.0, `fast` y Docling, 58 de las 68 cantidades con error carecían de una ubicación única. Un número presente en el texto puede haber quedado bajo el rótulo de otro grupo. Se comprobaron las 72 posiciones de las doce tablas de cada lectura con el PDF, sin la transcripción. Los doce PDF usan tablas simples, digitales, con rótulos únicos y tres columnas. La muestra contiene varias salidas con los mismos errores. Los recuentos de los cinco métodos no son pruebas independientes.

En `best` faltó un [monto de $302.600 en la página 2](benchmarks/es/resultados/desarrollo/best/agua.md), se leyó [0081-1 en lugar de 0081-T en la página 3](benchmarks/es/resultados/final/best/telar.md) y se escribió [«7 días hÆbiles» en la página 1](benchmarks/es/resultados/confirmacion/best/oficios.md). El auditor reconoció «7 días» y pidió cotejarlo con «7 días hábiles». En Docling se perdió parte de [un folio en la página 2](benchmarks/es/resultados/desarrollo/docling/bicicletas.md). Las dos diferencias de margen de 1.0.0 son una letra adicional en el pie de `radio` y la lectura «MANIO» por «MAÑÍO» en el encabezado de `telar`.

**Carga de revisión en 1.0.0.** Además de los cuatro avisos de celda hubo otros motivos para abrir páginas. Se cuentan por separado y pueden coincidir en una página.

- En 12 formularios el Markdown usó una tabla y la referencia usó campos de texto. Se indicó la falta de una segunda tabla. Los datos anotados se conservaron.
- Hubo 12 avisos de realineación de columnas. Dos de esas páginas conservaron las cuatro discrepancias de celda que había que resolver.
- Se advirtió sobre zonas posiblemente omitidas en 38 páginas. Dos tuvieron diferencias de margen y las otras 36 no presentaron errores en las métricas de texto o celdas. Si solo te interesan los datos críticos, empieza por las discrepancias concretas. Los avisos generales requieren más trabajo y pueden incluir zonas gráficas sin texto.

Se midieron entre 0,036 y 0,049 segundos de auditoría automática por colección de 60 páginas con referencia, sin generar el visor. Los avisos generales no se contabilizan como aciertos sobre un dato conocido. Un informe sin discrepancias de datos no garantiza que todo el contenido sea correcto.

### Qué ocurrió en la primera reserva

Con las primeras 50 páginas, la reserva de 10 detectó un problema que el desarrollo no había mostrado. En [la tabla de la página 4](benchmarks/es/final/pdf/faros.pdf#page=4), «Borde norte» quedó dividido entre dos celdas. El informe pedía comprobar la tabla, pero **ninguna de las seis cifras desplazadas recibió un aviso específico**. La [primera lectura](benchmarks/es/resultados/primera-reserva-2d3bad4/faros.md) y los [cinco resultados originales](benchmarks/es/resultados/primera-reserva-2d3bad4) se conservan aparte.

| Prueba de pdf2md-ocr | Errores de cuerpo | Errores de margen | Datos correctos | Celdas correctas | Errores de datos o celdas sin aviso |
|---|---:|---:|---:|---:|---:|
| [Primera reserva antes de corregir](benchmarks/es/resultados/primera-reserva-2d3bad4/local.json) | 6/499 | 1/85 | 30/30 | 6/12 | 6 |
| [Mismas páginas tras la corrección](benchmarks/es/resultados/final/local.json) | 0/499 | 1/85 | 30/30 | 12/12 | 0 |
| [Confirmación con diez páginas nuevas](benchmarks/es/resultados/confirmacion/local.json) | 0/506 | 0/95 | 30/30 | 12/12 | 0 |

La versión corregida reconoce el rótulo si sus partes permiten identificar una única fila. Si la posición impresa es clara y la fila conserva todos sus valores, puede volver a situarlos al convertir. Si dos rótulos son posibles o hay un valor diferente, deja la comparación pendiente. Se mantuvieron las reglas de puntuación. Solo la última fila mide páginas inéditas para la versión corregida. Diez páginas de dos documentos aportan evidencia limitada.

### Del aviso a la corrección

En las 40 páginas de desarrollo se conservaron **44 de 48 cantidades** en su celda. Hubo dos filas completas con las cifras intercambiadas. Cuando una fila parece válida pero contradice el PDF, el conversor conserva la lectura para revisarla.

| Documento y página | Fila | Lectura del conversor | Comprobación visual del PDF |
|---|---|---|---|
| [Archivo, 4](benchmarks/es/desarrollo/pdf/archivo.pdf#page=4) | Puente Sur | 95 fotos y 112 copias | 112 fotos y 95 copias |
| [Huerto, 4](benchmarks/es/desarrollo/pdf/huerto.pdf#page=4) | Haba | 68 semillas y 94 brotes | 94 semillas y 68 brotes |

El auditor identificó las cuatro celdas usando solo los PDF y el Markdown. La primera ejecución con `--fail-on critical` devolvió 3. Tras cotejar las filas y aplicar [las cuatro correcciones](benchmarks/es/resultados/decisiones-tablas.json) devolvió 0. Al volver a puntuar la copia con las referencias, [las 48 celdas quedaron correctas](benchmarks/es/resultados/revisado.json). Esta medición asistida se excluye de la comparación automática.

Para repetir el ejercicio desde la raíz del repositorio, ejecuta primero la revisión. Se espera el código 3. Elige después el archivo de decisiones del sistema que estás usando. En Linux, cambia `decisiones-tablas.json` por [`decisiones-tablas-linux.json`](benchmarks/es/resultados/decisiones-tablas-linux.json).

```sh
pdf2md-ocr --input benchmarks/es/desarrollo/pdf \
  --audit benchmarks/es/resultados/desarrollo/local \
  --visual-review --export-json --fail-on critical --output revision-tablas

pdf2md-ocr --input benchmarks/es/desarrollo/pdf \
  --audit benchmarks/es/resultados/desarrollo/local \
  --apply-review benchmarks/es/resultados/decisiones-tablas.json \
  --export-json --fail-on critical --output revision-tablas
```

Abre `revision-tablas/reports/critical/REVISIONES.md`. Con las cuatro correcciones vigentes se resuelven las dos páginas críticas. Siguen pendientes ocho escaneos sin otra lectura y ocho formularios. Si eliges `--fail-on important` se obtiene el código 3 por esas 16 páginas. Usa las copias de `revision-tablas/reviewed/` para los documentos corregidos y conserva el resto de las lecturas.

Las decisiones se comprobaron en macOS y en un contenedor Linux arm64. Los sistemas mostraron diferencias al dibujar las páginas. Por eso las cuatro decisiones de Mac quedaron pendientes al aplicarlas en Linux, incluso usando la misma versión del lector. Se cotejaron de nuevo en el visor generado por Linux y se exportaron las decisiones de ese entorno. Las copias corregidas resultaron idénticas en los dos sistemas. Si la imagen de la página cambia en tu equipo o si aportas otra referencia, vuelve a revisar los avisos que lo requieran.

### Tiempo de revisión

Para [comparar los dos métodos](VALIDACION.md#2-comparar-el-tiempo-y-los-errores) usa el mismo cronómetro externo en ambos. Así se incluye el tiempo dedicado a consultar el PDF y registrar las respuestas fuera del visor.

En el ejemplo con errores conocidos se midieron **17,6 segundos** para cotejar el recorte del artículo, cambiar 16 por 15 y guardar una decisión desde el navegador. Al aplicarla por terminal se obtuvo el mismo Markdown que al descargar la copia. En el visor generado en Linux se midieron **60 segundos** para comprobar dos filas y corregir cuatro celdas. Fueron pruebas operativas realizadas por el asistente con casos conocidos. No hay todavía una medición independiente con revisores humanos.

Para medir tu trabajo abre **Decisiones → Medir revisión**, revisa los avisos y pulsa **Pausar** antes de exportar el JSON. El cronómetro se detiene si la pestaña queda oculta. Registra el número de páginas y de decisiones, los segundos activos y las correcciones que otra persona confirme. Separa el tiempo que tarda la herramienta en crear el informe del tiempo que tardas en leer y decidir.

### Documentos digitales de una a cinco páginas

Se prepararon cinco documentos con la primera página de uno a cinco PDF de desarrollo. Se alternó qué versión se ejecutaba primero y se midió una conversión por tamaño y versión. Se comprobaron las dos salidas de cada documento. Los diez Markdown resultaron idénticos byte por byte a los de 0.7.0 y no hubo errores de cuerpo ni de márgenes.

| Mediana de los cinco documentos | 0.7.0 | 1.0.0 |
|---|---:|---:|
| Inicio hasta informar los PDF encontrados | 0,150 s | 0,239 s |
| Tiempo total | 3,421 s | 0,328 s |
| Pico de memoria | 299 MB | 28 MB |

El tiempo inicial aumentó en esta corrida. El ahorro total proviene de evitar el análisis de diseño cuando las líneas de texto digital se leen en orden sin ambigüedad. Estos [resultados por tamaño](benchmarks/es/resultados/pequenos.json) no predicen el coste de un escaneo ni de una página con tablas.

## Prueba de funcionamiento con los 19 PDF locales

La colección tiene **720 páginas**. Se probó aparte porque no hay una transcripción independiente de cada página. Por privacidad, el repositorio solo incluye cifras agregadas. Esta prueba mide continuidad, cobertura y errores que se conocen. No permite estimar la exactitud de todo el texto.

| Comprobación | Resultado |
|---|---|
| Conversión local con ambos formatos y marcas de página | 19 de 19 PDF completos. 38 Markdown con las páginas en orden, sin omisiones ni duplicados. 275 imágenes incrustadas legibles. |
| Lectura por página | 144 con texto directo, 445 con análisis del diseño sin OCR, 78 con Apple Vision, 43 en blanco y 10 con fondo decorativo. |
| Interrupción y reanudación | Se interrumpió un documento de 372 páginas. Se reutilizaron las 16 primeras y se retomó la lectura en la 17. Las dos salidas coincidieron byte por byte con la ejecución sin interrupción. Al repetir el comando quedaron cero PDF pendientes. |
| Tiempo y memoria del paquete instalado | 15,18 s hasta interrumpir y 299,67 s al reanudar. Pico de 4,62 GB. La repetición tardó 1,51 s. El contraste de la salida con imágenes, incluida la generación del visor, tardó 20,08 s. |
| Contraste de datos | 588 páginas con texto del PDF y 78 con otra lectura. Una sin referencia legible y 53 en blanco o decorativas. Se compararon 1.335 datos de texto y 19 celdas en 218 páginas. |
| Errores originales | Cuatro discrepancias críticas. El cotejo visual confirmó tres errores en el Markdown y uno en la otra lectura. Se reutilizaron las tres correcciones y una confirmación guardadas en 0.5.0. Al contrastar las copias corregidas sin cargar las decisiones, solo se detectó el error de la otra lectura. |
| Errores introducidos en copias temporales | Se hallaron los 11 añadidos y se conservaron los cuatro avisos originales. Se probaron un artículo, un porcentaje, dos plazos, una fecha, cuatro celdas intercambiadas, una omisión y un traslado de texto. |
| Revisión de la versión con imágenes | 473 páginas sin avisos, 4 revisadas y 243 con pendientes. Quedaron 96 importantes y 147 leves, sin pendientes críticos. Se comprobaron las 720 vistas de página. |
| Trazabilidad y consultas | Los dos JSON pasaron la validación. La versión con imágenes contiene 13.667 párrafos, 2.091 celdas y 275 figuras. Mediante MCP se comprobaron todas las páginas, se recuperó una cita por documento, se consultó una celda en cada uno de los seis PDF con tablas y se convirtió la primera página de cada PDF. |

**Límite de la comparación de tablas.** De las 96 tablas editables, 94 quedaron sin contraste por celda. Hay índices, texto, formularios y cuadrículas vacías. En 28 tablas al menos una celda fuera del encabezado contenía solo un número, con signo, separador o porcentaje opcional. Solo una presentaba al menos dos filas con dos cantidades de ese tipo. El recuento describe el Markdown obtenido y no sustituye una inspección del PDF. La exactitud de las tablas ficticias no se puede extrapolar a esta colección.

Se señalaron tres posibles continuaciones entre páginas. Las dos partes de cada una conservaron su página. La comprobación también incluyó tablas contiguas sin relación que se mantuvieron separadas. La sugerencia de continuidad no autoriza a sumar cifras ni a unir filas automáticamente.

**Qué significa cero pendientes críticos.** Se atendieron los desacuerdos detectados. En 449 páginas no se pudo contrastar ningún dato crítico. La confianza no acredita la fidelidad de la transcripción completa. El visor, el resumen y MCP cuentan cada página pendiente una vez, por su prioridad más alta. De las 158 páginas con avisos leves, 11 tenían también un aviso importante. [Cómo revisar la cobertura y los pendientes](COMPATIBILIDAD.md#automatizar-la-revisión).

## Cómo se mide

- **Cuerpo y márgenes.** Se cuentan sustituciones, inserciones y omisiones de palabras o números en el orden de lectura de cada página. El primer bloque de referencia es el encabezado y el último es el pie. La tabla también forma parte del cuerpo. Una misma discrepancia puede afectar al texto y a una celda. No sumes ambas columnas. El porcentaje de error es el número de ediciones dividido por el número de palabras de referencia.
- **Comparación de texto.** Se ignoran el formato Markdown, la puntuación general y las mayúsculas. Se conservan las tildes, la ñ y los separadores internos de los números. A igualdad de errores totales se elige la alineación con menos errores de cuerpo. Las inserciones se asignan a la siguiente palabra o al pie si van al final.
- **Datos anotados.** Se comprueba la presencia de 15 valores por documento, con su forma escrita. Los artículos y resoluciones se buscan junto a sus rótulos. Se aceptan variaciones de espacios en porcentajes. Un valor transcrito con otro formato puede perder crédito aunque signifique lo mismo.
- **Exactitud de celdas.** Se comparan seis cantidades por tabla, cada una por rótulo de fila y de columna. Se permite reordenar filas o columnas completas. La falta de una coincidencia única se cuenta como error. Si el Markdown pierde una tabla, se contabilizan todas sus cantidades. El [programa que puntúa](benchmarks/metrics.py) lee las tablas por separado del detector.
- **Errores sin aviso.** Un error anotado cuenta como detectado si el aviso identifica la página, el tipo, el valor de referencia y, para las celdas, la fila y la columna. Cada aviso se utiliza una vez. El evaluador compara los resultados de todos los conversores con el mismo auditor de 1.0.0. Los 12 errores sembrados también exigen que coincida el valor leído.
- **Utilidad de las alertas.** Se separan los aciertos sobre los errores conocidos, los fallos sin aviso y los avisos que no corresponden a esos errores. Un aviso adicional puede señalar otro problema real. Solo se llama falsa alarma a una discrepancia injustificada frente a un control conocido. Se informan aparte las lagunas de cobertura y los avisos de conversión propios de pdf2md-ocr.
- **Segunda prueba de tablas.** Se repite la auditoría de la página 4 sin pasarle la transcripción. Solo después se cotejan sus avisos con los errores de celdas conocidos. Esta prueba mide si se puede revisar una salida ajena sin disponer de otra versión de la tabla.
- **Tiempos y memoria.** Cada PDF se convierte en un proceso nuevo, con los modelos ya disponibles sin conexión. Se mide el tiempo total hasta que termina el proceso y el máximo de memoria comunicado por `/usr/bin/time -l` en macOS. La auditoría se cronometra por separado, sin generar imágenes del visor ni medir el tiempo de una persona. Los archivos de resultados dan los tiempos por documento y el mayor pico observado. Los MB se expresan en millones de bytes.

## Repetir las conversiones

Se usó un Mac M4 con 16 GB, macOS 27.3 arm64 y Python 3.12.12. Las [versiones del entorno](benchmarks/es/versiones-macos.txt) permiten acotar las dependencias en un entorno independiente con `python -m pip install -c benchmarks/es/versiones-macos.txt .` en Mac. El archivo describe el entorno de esta prueba, sin exigir esas versiones en otros usos.

Prepara primero los motores [para trabajar sin conexión](docs/USO.md#preparar-el-mac-para-trabajar-sin-conexión). El evaluador activa `HF_HUB_OFFLINE=1`. Prueba primero un PDF de desarrollo con cada motor para completar cualquier descarga inicial. Las carpetas de resultados deben ser nuevas para evitar confundir conversiones anteriores con mediciones nuevas.

```sh
python benchmarks/evaluate.py --split desarrollo --engine pdf2md-ocr \
  --label "pdf2md-ocr 1.0.0" --output output_markdown/evaluacion/desarrollo

python benchmarks/evaluate.py --split final --engine pdf2md-ocr \
  --label "pdf2md-ocr 1.0.0" --output output_markdown/evaluacion/final

python benchmarks/evaluate.py --split confirmacion --engine pdf2md-ocr \
  --label "pdf2md-ocr 1.0.0" --output output_markdown/evaluacion/confirmacion
```

Para comparar versiones, ejecuta cada versión por separado con el **mismo evaluador de 1.0.0**. Este ejemplo instala la etiqueta anterior en un entorno aparte.

```sh
python3.12 -m venv .venv-test
.venv-test/bin/python -m pip install -c benchmarks/es/versiones-macos.txt \
  'git+https://github.com/k-dennett/pdf2md-ocr.git@v0.7.0'

python benchmarks/evaluate.py --split desarrollo --engine pdf2md-ocr \
  --command .venv-test/bin/pdf2md-ocr --label "pdf2md-ocr 0.7.0" \
  --output output_markdown/evaluacion/anterior
python benchmarks/evaluate.py --split desarrollo --engine pdf2md-ocr \
  --label "pdf2md-ocr 1.0.0" --output output_markdown/evaluacion/nueva \
  --baseline output_markdown/evaluacion/anterior/summary.json
python benchmarks/small.py --before .venv-test/bin/pdf2md-ocr \
  --after pdf2md-ocr --output output_markdown/evaluacion/pequenos
```

En ambas versiones se usó el modo automático, con marcas, márgenes, informe y salida de texto. `--model granite-docling` elige el modelo de respaldo si la primera lectura es insuficiente. Las pruebas de documentos pequeños generan las dos salidas.

### Otros conversores

La prueba con [Docling](https://github.com/docling-project/docling) usa su [lector estándar con Apple Vision en español e inglés](benchmarks/docling_reference.py), detección automática de las regiones de OCR y exportación de cuerpo y márgenes. Para [maehr/pdf2md](https://github.com/maehr/pdf2md/tree/0568b71fc82ddb39f71a43a3ae7989730557a44d) se usaron sus dependencias fijadas, en otro entorno, con marcas de página completa e informe. Se probó `fast` y `best` por separado. Ambos eliminan algunos márgenes de forma deliberada.

```sh
python benchmarks/evaluate.py --engine docling --label "Docling 2.150.0" \
  --split desarrollo --output output_markdown/evaluacion/docling

git clone https://github.com/maehr/pdf2md.git ../pdf2md-maehr
git -C ../pdf2md-maehr checkout --detach 0568b71fc82ddb39f71a43a3ae7989730557a44d
(cd ../pdf2md-maehr && uv sync --locked --no-dev --python 3.12)
python benchmarks/evaluate.py --engine maehr \
  --command ../pdf2md-maehr/.venv/bin/pdf2md --label "maehr/pdf2md 0.3.0 fast" \
  --split desarrollo --output output_markdown/evaluacion/maehr-fast
python benchmarks/evaluate.py --engine maehr-best \
  --command ../pdf2md-maehr/.venv/bin/pdf2md --label "maehr/pdf2md 0.3.0 best" \
  --split desarrollo --output output_markdown/evaluacion/maehr-best
```

Para las otras dos selecciones, cambia `--split desarrollo` por `--split final` o `--split confirmacion` y elige otras carpetas de salida. Mantén separados los tres grupos.

### Puntuar archivos existentes en Mac o Linux

`python benchmarks/replay.py --split confirmacion` comprueba la calidad de las cinco lecturas de las diez páginas nuevas. Recalcula los datos de cada categoría y el contraste de las tablas con el PDF. Los tiempos, la memoria y los avisos propios del conversor requieren volver a convertir. Los archivos conservan el Markdown de cada herramienta, salvo las líneas vacías sobrantes al final.

Para ver el detalle por página, prueba la lectura de `maehr/pdf2md fast` que acompaña a la muestra. Puedes sustituirla por tu propia carpeta.

```sh
python benchmarks/evaluate.py --split desarrollo \
  --markdown benchmarks/es/resultados/desarrollo/maehr \
  --label "maehr/pdf2md fast" --output output_markdown/evaluacion/copia \
  --baseline benchmarks/es/resultados/desarrollo/maehr.json
```

La carpeta debe contener los mismos nombres que los PDF con extensión `.md` y marcas de página completa. No se ejecuta OCR. El evaluador tampoco atribuye tiempos de conversión a esa carpeta.

- `results.json` permite localizar los errores de cada página. `summary.json` reúne métricas por categoría y tiempos por documento, sin reproducir el texto. Se puede usar cualquiera de los dos como `--baseline`.
- `delta` resta los recuentos de la ejecución de referencia a los de la actual. Un valor negativo en `cell_errors` significa que se perdieron menos celdas. La comparación exige la misma muestra y versión de las métricas.
- Un archivo de entrada ausente, una medición fallida o una selección incompleta produce código 1. Las discrepancias de calidad se informan aunque el proceso termine correctamente. Para condicionar una entrega a los avisos pendientes, usa [`--fail-on`](COMPATIBILIDAD.md#automatizar-la-revisión).

## Modelos de OCR

Estas mediciones complementan la evaluación de 60 páginas. Usan otros documentos y otras métricas.

### Prueba local en español

Convertimos tres PDF de una página con `--mode ocr` en un **M4 con 16 GB**. Usamos la ficha de ciencias, una carta y un comprobante inclinado de bajo contraste. Medimos la conversión completa de los tres documentos, incluida la carga del modelo y las dos versiones de Markdown, sin contar la descarga.

| Modelo disponible | Descarga | Pico de memoria | Tiempo del lote | Diferencias en 316 palabras y números |
|---|---:|---:|---:|---:|
| [Unlimited-OCR 2](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) | 6,85 GB | 10,3 GB | 38,0 s | 11 |
| [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M-mlx) | 640 MB | 3,0 GB | 16,1 s | 12 |
| [SmolDocling 256M](https://huggingface.co/docling-project/SmolDocling-256M-preview-mlx-bf16) | 518 MB | 2,8 GB | 15,9 s | 14 |

**Granite Docling** tardó menos de la mitad que Unlimited-OCR 2 y tuvo una diferencia más. Solo **Unlimited-OCR 2** escribió «Ñuñoa» correctamente. Los tres recuperaron las tres filas de la tabla. En los tres casos, 11 diferencias corresponden al encabezado y al pie de la ficha, excluidos de la salida predeterminada. Para evaluar la página completa, repite la prueba con `--include-margins`.

Usamos la mediana de tres rondas y el mayor consumo del proceso observado en macOS. Contamos palabras y números omitidos, añadidos o cambiados, incluidas las tildes. Es una muestra pequeña con datos ficticios. [Cómo repetir la prueba](CONTRIBUTING.md#comparar-los-modelos).

Solo medimos el M4 de 16 GB. Como referencia, [okraPDF probó Granite Docling con Docling en un M1 de 8 GB](https://okrapdf.com/blog/parse-pdf-offline-docling-chandra-ollama/). El consumo depende del documento y de las demás aplicaciones abiertas.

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
