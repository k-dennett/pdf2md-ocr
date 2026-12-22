"""Explain confidence in the evidence available for each physical page."""

from dataclasses import dataclass

from .critical import LABELS


SEVERITY = ("Sin aviso", "Leve", "Importante", "Crítica")
PASSAGE_LABELS = {"omitted": "Posible omisión de texto", "moved": "Posible cambio de página"}
AUDIT_LABELS = LABELS | PASSAGE_LABELS


@dataclass(frozen=True)
class Notice:
    code: str
    severity: int
    title: str
    reason: str
    primary: str = ""
    reference: str = ""
    context: str = ""


def severity(code: str) -> int:
    if code in {"critical", "missing", "invalid", "detached_amounts", "truncated",
                "parse_loss", "export_loss", "repetition", "column", "black"}:
        return 3
    if code in {"sparse", "uncovered", "edges", "excluded_header_footer"}:
        return 1
    return 2


def conversion_status(page) -> tuple[str, int]:
    """A conversion alone cannot establish agreement with a second source."""
    level = max((severity(code) for code in page.issues), default=2 if page.warnings else 0)
    if level == 3:
        return "Baja", level
    if not level and page.method in {"en blanco", "fondo decorativo"}:
        return "No aplica", level
    return "Sin contraste", level


def notices(page) -> list[Notice]:
    alerts = []
    for diff in page.changes:
        if diff.kind in PASSAGE_LABELS:
            reason = ("Comprueba el fragmento junto al salto de página antes de citarlo."
                      if diff.kind == "moved" else
                      "No se encontró suficiente texto de este fragmento. Comprueba la transcripción en el PDF.")
            alerts.append(Notice(diff.kind, 2, PASSAGE_LABELS[diff.kind], reason, "", diff.reference, diff.context))
            continue
        if diff.primary and diff.reference:
            reason = "Las lecturas dan valores distintos. Comprueba cuál figura en el PDF."
        elif diff.reference:
            reason = "El dato solo se reconoció en la referencia. Busca una omisión o un error de lectura."
        else:
            reason = "El dato solo se reconoció en el Markdown. Comprueba si aparece en el original."
        alerts.append(Notice(diff.kind, 3, LABELS[diff.kind], reason,
                             diff.primary, diff.reference, diff.context))
    if page.source == "missing":
        alerts.append(Notice("missing", 3, "Falta la página",
                             "Vuelve a convertir esta página con --page-markers para poder revisarla y descargar el documento."))
    elif page.source == "unavailable":
        alerts.append(Notice("unavailable", 2, "Sin referencia",
                             "Falta una segunda lectura legible. Coteja la transcripción con el PDF."))
    for reason in page.gaps:
        if reason.startswith("Solo se detectó el número de página"):
            level, title = 1, "Numeración"
        elif reason.startswith(("Tabla ", "Sin referencia")):
            level, title = 2, "Tabla sin verificar"
        else:
            level, title = 3, "Texto por comprobar"
        alerts.append(Notice("gap", level, title, reason))
    if page.crop:
        alerts.append(Notice("crop", 2, "Recorte de referencia",
                             "La conversión incluye un recorte. Comprueba las filas y los encabezados."))
    for code, message in page.warnings:
        if page.crop and code in {"backup", "table"}:
            continue
        alerts.append(Notice("conversion-" + code, severity(code), "Aviso de conversión", message))
    return sorted(alerts, key=lambda item: -item.severity)


def confidence(page, alerts: list[Notice]) -> tuple[str, str]:
    """Qualitative levels only. A missing comparison is never evidence of accuracy."""
    level = max((a.severity for a in alerts), default=0)
    if level == 3:
        return "Baja", "Hay un desacuerdo o señales de pérdida de contenido."
    if page.source in {"blank", "background"}:
        return "No aplica", "El PDF no contiene texto que contrastar en esta página."
    if page.source == "unavailable" or not (page.observations or page.cells):
        return "Sin contraste", ("Falta una referencia legible." if page.source == "unavailable"
                                 else "No se identificaron datos críticos comparables.")
    if level:
        return "Media", "Hay datos comparables y queda contenido por comprobar."
    if page.source == "pdf":
        return "Media", "Coincide con el texto digital, que puede compartir errores con el Markdown."
    return "Alta", "Los datos contrastados coinciden con otra lectura y no hay avisos."
