# Historial de cambios

## Cambios pendientes de publicación

- Guía principal en español, con [traducción al inglés](README.en.md) y recomendaciones para Mac de 8, 16 y 24 GB o más.
- Ayuda, diagnóstico y progreso de la conversión en español.
- Selección entre Unlimited-OCR 2, Granite Docling 258M y SmolDocling 256M con `--model`.
- Consulta de modelos con `--list-models` y descarga anticipada con `--download-model`.
- Lectura automática de PDF con texto sencillo. Usa `--mode ocr` para procesar todas las páginas seleccionadas con el modelo.
- Vista previa del método de conversión por archivo. Al cambiar de modelo se actualizan las versiones de OCR solicitadas.
- Prueba reproducible de tiempo, consumo de memoria y errores de lectura en español.

## 0.1.0 — 17 de diciembre de 2026

Primera versión pública para Mac con Apple Silicon, macOS 14 o posterior y Python 3.12.

- Conversión de PDF y carpetas con Docling y Unlimited-OCR 2.
- Markdown de texto y con imágenes en una sola pasada.
- Selección de páginas, vista previa y regeneración opcional.
- Detección de PDF modificados y de versiones pendientes.
- Diagnóstico del equipo, progreso y manejo de errores por documento.
- PDF de ejemplo en español, resultado en Markdown, guías y pruebas automatizadas.
