# Validación humana de pdf2md-ocr 1.0.0

**Pendiente de ejecución.** Los controles automáticos y la inspección visual del asistente están [documentados](EVALUACION.md). Faltan dos comprobaciones independientes. ¿Son fieles las referencias? ¿Ayuda el visor a encontrar y corregir errores en menos tiempo?

Esta guía es para quien coordina la prueba. **Entrega a cada participante solo su ZIP.** Los paquetes incluyen instrucciones, PDF ficticios, lecturas y una hoja en blanco. Se pueden usar sin instalar el programa, con un lector de PDF, un editor de texto o de tablas y un navegador. Conviene que las personas que hacen la prueba cronometrada desconozcan las referencias y los errores introducidos.

## Preparar los paquetes

Usa la [copia actual del repositorio](https://github.com/k-dennett/pdf2md-ocr/tree/main) con [Python 3.12 y el programa instalado](COMPATIBILIDAD.md#instalación-para-revisar). Desde la raíz ejecuta lo siguiente en Mac o Linux.

```sh
python benchmarks/human.py preparar
```

Se crean cinco ZIP en `output_markdown/validacion/`. Para repetir la preparación, elige otra carpeta con `--output output_markdown/segunda-ronda`. El comando funciona sin conexión ni modelos y conserva los originales. Los 19 PDF privados quedan fuera de estos paquetes.

| Entrega | Destinatario | Primer bloque | Segundo bloque |
|---|---|---|---|
| `referencias.zip` | Persona independiente del desarrollo y de los turnos | Cotejo de 12 PDF | — |
| `turno-1.zip` | Participante 1 | A manual | B con visor |
| `turno-2.zip` | Participante 2 | A con visor | B manual |
| `turno-3.zip` | Participante 3 | B manual | A con visor |
| `turno-4.zip` | Participante 4 | B con visor | A manual |

Cada persona descomprime el ZIP completo y abre `LEEME.txt`. Recoge solo los CSV en una carpeta local como `output_markdown/validacion/`. Guárdalos en UTF-8, separados por punto y coma o coma, con las filas y columnas originales. Conserva los datos individuales fuera del repositorio.

## 1. Cotejar las 60 páginas

La persona revisora compara cada PDF con el Markdown y los datos anotados. En `cotejo.csv` indica `ok` o `revisar` para el cuerpo, los márgenes, los datos y las celdas que correspondan. Deja los guiones donde el criterio no se aplica. Documenta toda duda con su ubicación y ambos textos.

```sh
python benchmarks/human.py cotejar output_markdown/validacion/cotejo.csv
```

El comando cuenta las páginas conformes, con dudas e incompletas. Mientras haya diferencias o casillas vacías devuelve un estado de error. Comprueba que las 60 páginas se hayan cotejado de verdad, incluidas las diez de confirmación. El programa solo comprueba la hoja.

Resuelve las dudas con otra persona consultando el PDF. Conserva el registro original. Si cambia una referencia, identifica la nueva muestra, repite la [evaluación de los cinco métodos](EVALUACION.md) y vuelve a preparar los turnos afectados antes de interpretar sus resultados.

## 2. Comparar el tiempo y los errores

Asigna al azar los cuatro turnos a cuatro personas distintas. Para practicar, todas pueden usar antes el [ejemplo de la biblioteca](README.md#probar-la-revisión-en-cinco-páginas), que queda fuera del ensayo. Evita que intercambien respuestas. Usa el mismo equipo y condiciones para ambos bloques de cada persona.

- Cada bloque incluye tres documentos diferentes. Se cotejan el número del artículo, la cantidad del plazo y seis celdas por documento. Hay **5 cambios conocidos y 19 campos correctos** por bloque. Reserva esta información hasta que terminen.
- En ambos métodos se comparan las lecturas con el PDF. En el asistido se dispone además del informe visual generado con el texto del PDF, sin pasarle la transcripción de referencia. La respuesta se anota siempre en el CSV. Se escribe `ok` si coincide o el número correcto si hay una diferencia.
- Usa un cronómetro externo para incluir también los cambios de ventana y la anotación. Mide desde que se abre el primer documento o el visor hasta la última respuesta del bloque. Excluye preparación, práctica y descansos. Registra por separado las interrupciones, el conocimiento previo de los casos y los comentarios sobre la utilidad del visor.

Al recibir cada `respuestas.csv`, renómbralo según el turno. Puedes comprobar una sola hoja o la ronda completa.

```sh
python benchmarks/human.py resumir output_markdown/validacion/turno-[1-4].csv
```

El resumen separa los cambios corregidos, las omisiones (marcar `ok` ante un error), las correcciones equivocadas y las falsas alarmas (intentar corregir un dato que ya coincidía). Son decisiones de la persona. Los [avisos del programa](EVALUACION.md) se miden aparte. Se rechazan los turnos repetidos y las hojas con filas alteradas, respuestas vacías o tiempos inválidos.

Una diferencia positiva de segundos significa que el bloque con visor fue más rápido para esa persona. Revisa también si hubo más omisiones, correcciones equivocadas o falsas alarmas. Una ronda incompleta sirve para ensayar el procedimiento. Para informar del piloto reúne los cuatro turnos y conserva los resultados por método y orden.

## 3. Dejar constancia del resultado

Registra en [EVALUACION.md](EVALUACION.md) la fecha, la versión, la muestra, las páginas cotejadas y cualquier discrepancia resuelta o pendiente. Para la comparación incluye el número de participantes, las exclusiones y sus motivos, los tiempos por método, la mediana de las diferencias individuales y los cuatro recuentos de calidad. Resume qué ayudó y qué dificultó la revisión. Publica únicamente información agregada.

Este ensayo mide la revisión de datos concretos en páginas digitales y tablas con errores preparados. Sus resultados son exploratorios. El tiempo de conversión, la lectura de escaneos y el trabajo con documentos reales requieren mediciones separadas. Para contrastar el resultado en la colección privada, incluye también páginas sin avisos y tablas sin contraste automático. Revisa los originales localmente y omite rutas, citas e imágenes de los informes públicos.
