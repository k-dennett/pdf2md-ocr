# Hoja de ruta de pdf2md-ocr

El objetivo es obtener y mantener colecciones de PDF en Markdown, detectar pérdidas de contenido y comprobar cifras o citas frente al original. La conversión se ejecuta en Mac con Apple Silicon. La revisión de los archivos existentes funciona también en Linux.

**[1.0.0 estable](https://github.com/k-dennett/pdf2md-ocr/releases/tag/v1.0.0) · En mantenimiento.** Se completó el desarrollo previsto hasta 1.0.0. El repositorio sigue abierto para [informes de errores y propuestas](CONTRIBUTING.md), [avisos privados de seguridad](SECURITY.md) y mejoras de la documentación.

[Qué se puede comprobar](EVALUACION.md) · [Cuándo elegir este proyecto](COMPARACION.md) · [Cómo actualizar](COMPATIBILIDAD.md)

## Mantenimiento de la serie 1.0.x

- Priorizar pérdidas de contenido, correcciones mal aplicadas, problemas de seguridad y fallos de instalación o compatibilidad. Para cada corrección, reproducir el problema con datos ficticios y añadir una prueba.
- Revisar las propuestas de Dependabot para Python y GitHub Actions. Comprobar la instalación, las pruebas en Mac y Linux y los resultados de referencia antes de integrar cambios. Publicar parches cuando haya correcciones que entregar.
- Mantener la distribución desde GitHub. El [nombre en PyPI](https://pypi.org/project/pdf2md-ocr/) corresponde a otro proyecto. Si instalar desde GitHub resulta una barrera frecuente, valorar un nombre distinto y probar la instalación y la actualización en entornos limpios.

**Una versión 1.1 solo se planteará ante una necesidad de uso documentada y una prueba que permita medir la mejora.** Por ahora no hay nuevos motores ni interfaces en el plan.

## Validación humana pendiente

La [guía de validación](VALIDACION.md) permite preparar el material sin compartir la colección privada. Estas tareas requieren participantes independientes y se mantienen abiertas durante el mantenimiento.

- [ ] Cotejar las 60 páginas, los 180 datos y las 72 celdas con los PDF. Documentar las diferencias y resolverlas antes de usar las referencias como validadas.
- [ ] Completar los cuatro turnos con y sin visor. Comparar tiempos, aciertos, omisiones, correcciones equivocadas y falsas alarmas.
- [ ] Publicar en [EVALUACION.md](EVALUACION.md) los resultados agregados, los límites del piloto y las mejoras justificadas por las observaciones.

## Hitos completados

El [historial de cambios](CHANGELOG.md) describe las funciones incorporadas en cada versión. Para comprobar que se mantienen al publicar un parche, usa estas pruebas.

| Desde | Qué comprobar | Pruebas y resultados |
|---|---|---|
| 0.2.0 | Comparar el texto y las tablas de los tres modelos. Revisar las imágenes y la recuperación con una [segunda lectura](docs/USO.md#recuperar-texto-con-un-segundo-modelo). | [Comparar los modelos](CONTRIBUTING.md#comparar-los-modelos) |
| 0.3.0 | Interrumpir y reanudar un PDF mixto. Solo se repite el bloque incompleto y cada página seleccionada aparece una vez, en orden. | [Comparar versiones](CONTRIBUTING.md#comparar-versiones) |
| 0.4.0 | Detectar cambios de artículo, plazo, monto y posición de las cifras. Cambiar el formato de una fecha o reordenar filas completas debe conservar los valores. | [Casos conocidos](CONTRIBUTING.md#evaluar-la-detección-de-discrepancias) |
| 0.5.0 | Conservar las correcciones al repetir la conversión y pedir otra revisión si cambia la evidencia. | [Revisión visual](CONTRIBUTING.md#probar-la-revisión-visual) |
| 0.6.0 | Localizar una cita y una celda desde el JSON. Las ubicaciones ambiguas deben conservar la referencia a la página. | [Trazabilidad](CONTRIBUTING.md#probar-la-trazabilidad) |
| 0.7.0 | Recuperar una cita con su página por MCP y rechazar solicitudes fuera de la carpeta autorizada. | [Servidor MCP](CONTRIBUTING.md#probar-el-servidor-mcp) |
| 1.0.0 | Medir errores sin aviso y falsas alarmas, comprobar las [continuaciones de tablas](EXPORT.md#formato-de-la-versión-1) y comparar ambas salidas con 0.7.0 en [documentos pequeños](EVALUACION.md#documentos-digitales-de-una-a-cinco-páginas). | [Controles reproducibles](EVALUACION.md#repetir-los-controles-en-mac-o-linux) |

La [muestra pública](EVALUACION.md#muestra-pública) incluye 40 páginas de desarrollo, 10 de primera prueba y 10 de confirmación. El asistente cotejó las referencias con las páginas renderizadas. El cotejo humano independiente sigue pendiente. Los [resultados de los 19 PDF privados](EVALUACION.md#prueba-de-funcionamiento-con-los-19-pdf-locales) se informan por separado.
