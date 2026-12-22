# Seguridad y privacidad

La serie **1.0.x** recibe correcciones de seguridad. Usa la [última versión estable de este repositorio](https://github.com/k-dennett/pdf2md-ocr/releases/latest). Para actualizar desde 0.x consulta la [guía de compatibilidad](COMPATIBILIDAD.md).

## Comunicar una vulnerabilidad

1. Inicia sesión en GitHub y abre el [formulario privado de seguridad](https://github.com/k-dennett/pdf2md-ocr/security/advisories/new). También puedes entrar en **Security → Report a vulnerability**. Evita publicar el caso en una incidencia o una solicitud de cambios.
2. Indica la versión, el sistema operativo, la tarea afectada y qué información o acciones podrían quedar expuestas. Describe los pasos mínimos para reproducirlo con datos ficticios.
3. Revisa los archivos antes de compartirlos. Omite PDF reales, rutas personales, enlaces internos, credenciales e informes con contenido privado. Usa el mismo canal para coordinar la comprobación de la corrección antes de divulgar detalles.

Para un fallo de funcionamiento sin riesgo de seguridad, usa el [formulario de errores](https://github.com/k-dennett/pdf2md-ocr/issues/new?template=bug.yml).

## Trabajar con documentos privados

- Instala desde esta copia del proyecto con `python -m pip install .`. El [paquete del mismo nombre en PyPI](https://pypi.org/project/pdf2md-ocr/) pertenece a otro proyecto.
- Protege el Markdown, los recortes, los informes HTML, las decisiones y las exportaciones JSON igual que el PDF. El navegador puede conservar decisiones locales. En un equipo compartido, usa un perfil separado y ciérralo al terminar.
- Si conectas un [asistente MCP](MCP.md), comparte solo una carpeta con los documentos autorizados. Usa `--read-only` para consultar una colección ya exportada. El cliente puede enviar los fragmentos a su proveedor.

**English** · The 1.0.x series receives security fixes. [Report vulnerabilities privately](https://github.com/k-dennett/pdf2md-ocr/security/advisories/new) with your version, platform, impact and steps using fictional data. Keep original documents, private paths, logs and credentials out of public issues.
