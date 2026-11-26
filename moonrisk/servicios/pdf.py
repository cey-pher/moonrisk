# Moonrisk — © 2026 Raquel Menjívar, Diego Salinas y Johann Sáenz. Todos los derechos reservados (ver LICENSE).
"""Exportación del informe a PDF con ReportLab (sección 3.2).

ReportLab arma el documento por código, así que el informe se construye aquí
con los mismos datos que alimentan la vista HTML.
"""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .calculo import celdas_matriz

COLOR_NIVEL = {
    "Bajo": colors.HexColor("#E5F4E4"),
    "Medio": colors.HexColor("#F9EEDA"),
    "Alto": colors.HexColor("#F9ECE7"),
    "Crítico": colors.HexColor("#FBEBEB"),
}
TINTA = colors.HexColor("#1A1A1A")
GRIS = colors.HexColor("#6B6B6B")
LINEA = colors.HexColor("#CFCFCF")


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle(
            "titulo", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=20, leading=24, textColor=TINTA, alignment=TA_LEFT, spaceAfter=4,
        ),
        "subtitulo": ParagraphStyle(
            "subtitulo", parent=base["Normal"], fontName="Helvetica",
            fontSize=10.5, leading=14, textColor=GRIS, spaceAfter=16,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=13, leading=16, textColor=TINTA, spaceBefore=16, spaceAfter=8,
        ),
        "cuerpo": ParagraphStyle(
            "cuerpo", parent=base["Normal"], fontName="Helvetica",
            fontSize=10, leading=14, textColor=TINTA, spaceAfter=6,
        ),
        "celda": ParagraphStyle(
            "celda", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, leading=10.5, textColor=TINTA,
        ),
        "celda_negrita": ParagraphStyle(
            "celda_negrita", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=8, leading=10.5, textColor=TINTA,
        ),
        "pie": ParagraphStyle(
            "pie", parent=base["Normal"], fontName="Helvetica",
            fontSize=8, leading=11, textColor=GRIS,
        ),
    }


def _numeracion(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GRIS)
    canvas.drawString(2 * cm, 1.4 * cm, "Moonrisk — borrador sujeto a revisión humana")
    canvas.drawRightString(letter[0] - 2 * cm, 1.4 * cm, str(canvas.getPageNumber()))
    canvas.restoreState()


def _tabla_matriz(matriz, est):
    """Mapa de calor 5×5: impacto en el eje horizontal, probabilidad en el vertical."""
    datos = [[Paragraph("P \\ I", est["celda_negrita"])]
             + [Paragraph(str(i), est["celda_negrita"]) for i in range(1, 6)]]
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, LINEA),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for f, fila in enumerate(celdas_matriz(), start=1):
        linea = [Paragraph(str(fila[0]["p"]), est["celda_negrita"])]
        for c, celda in enumerate(fila, start=1):
            n = matriz.get((celda["p"], celda["i"]), 0)
            texto = f"{n}" if n else "·"
            linea.append(Paragraph(texto, est["celda_negrita"] if n else est["celda"]))
            estilo.append(("BACKGROUND", (c, f), (c, f), COLOR_NIVEL[celda["nivel"]]))
        datos.append(linea)
    tabla = Table(datos, colWidths=[1.6 * cm] + [2.2 * cm] * 5, rowHeights=[0.9 * cm] * 6)
    tabla.setStyle(TableStyle(estilo))
    return tabla


def _tabla_riesgos(riesgos, est):
    encabezado = ["Activo", "Amenaza", "P", "I", "R", "Nivel", "Control NIST CSF 2.0", "Estado"]
    datos = [[Paragraph(c, est["celda_negrita"]) for c in encabezado]]
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.4, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (2, 1), (5, -1), "CENTER"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0EFEC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for n, r in enumerate(riesgos, start=1):
        control = r["control"] or "—"
        if r["control"] and r["control_titulo"]:
            control = f"<b>{r['control']}</b><br/>{r['control_titulo']}"
        elif r["control_rechazado"]:
            control = "— (identificador rechazado)"
        datos.append(
            [
                Paragraph(r["activo"], est["celda"]),
                Paragraph(r["amenaza"], est["celda"]),
                Paragraph(str(r["probabilidad"]), est["celda"]),
                Paragraph(str(r["impacto"]), est["celda"]),
                Paragraph(str(r["nivel_r"]), est["celda_negrita"]),
                Paragraph(r["nivel"], est["celda"]),
                Paragraph(control, est["celda"]),
                Paragraph(r["estado"].capitalize(), est["celda"]),
            ]
        )
        estilo.append(("BACKGROUND", (5, n), (5, n), COLOR_NIVEL[r["nivel"]]))
    tabla = Table(
        datos,
        colWidths=[2.3 * cm, 4.6 * cm, 0.7 * cm, 0.7 * cm, 0.8 * cm, 1.4 * cm, 5.2 * cm, 1.7 * cm],
        repeatRows=1,
    )
    tabla.setStyle(TableStyle(estilo))
    return tabla


def generar(evaluacion, riesgos, resumen, matriz, generado_por, total_controles):
    """Devuelve el PDF del informe como bytes."""
    buffer = io.BytesIO()
    est = _estilos()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2.2 * cm,
        title=f"Moonrisk — {evaluacion['empresa']}",
        author="Moonrisk",
    )

    partes = [
        Paragraph("Matriz de riesgos de seguridad de la información", est["titulo"]),
        Paragraph(
            f"{evaluacion['empresa']} · generado por {generado_por} · "
            f"{datetime.now().strftime('%d/%m/%Y %H:%M')}",
            est["subtitulo"],
        ),
        Paragraph("Resumen ejecutivo", est["h2"]),
    ]

    por_nivel = resumen["por_nivel"]
    criticos = por_nivel["Crítico"] + por_nivel["Alto"]
    partes.append(
        Paragraph(
            f"La evaluación identificó {resumen['total']} riesgos sobre los activos "
            f"cargados. De ellos, {criticos} se ubican en los niveles Alto o Crítico y "
            f"concentran la atención inmediata. {resumen['por_estado'].get('aprobado', 0)} "
            f"riesgos fueron aprobados por un revisor y "
            f"{resumen['por_estado'].get('pendiente', 0)} siguen pendientes de revisión.",
            est["cuerpo"],
        )
    )
    partes.append(
        Paragraph(
            "Este documento es un borrador generado con apoyo de un modelo de lenguaje y "
            "revisado por una persona. No certifica el cumplimiento de ISO/IEC 27005 ni de "
            "ninguna otra norma.",
            est["cuerpo"],
        )
    )

    tabla_niveles = Table(
        [
            [Paragraph(n, est["celda_negrita"]) for n in ("Bajo", "Medio", "Alto", "Crítico")],
            [Paragraph(str(por_nivel[n]), est["celda"]) for n in ("Bajo", "Medio", "Alto", "Crítico")],
        ],
        colWidths=[3.2 * cm] * 4,
    )
    tabla_niveles.setStyle(
        TableStyle(
            [("GRID", (0, 0), (-1, -1), 0.4, LINEA), ("ALIGN", (0, 0), (-1, -1), "CENTER")]
            + [
                ("BACKGROUND", (c, 0), (c, 0), COLOR_NIVEL[n])
                for c, n in enumerate(("Bajo", "Medio", "Alto", "Crítico"))
            ]
        )
    )
    partes += [Spacer(1, 8), tabla_niveles]

    partes.append(Paragraph("Matriz 5×5", est["h2"]))
    partes.append(
        Paragraph(
            "Cada celda indica cuántos riesgos tienen esa combinación de probabilidad (P) "
            "e impacto (I). El nivel de riesgo es R = P × I.",
            est["cuerpo"],
        )
    )
    partes += [Spacer(1, 6), _tabla_matriz(matriz, est), PageBreak()]

    partes.append(Paragraph("Riesgos identificados", est["h2"]))
    if riesgos:
        partes.append(_tabla_riesgos(riesgos, est))
    else:
        partes.append(Paragraph("La evaluación no tiene riesgos registrados.", est["cuerpo"]))

    partes.append(Paragraph("Nota sobre los controles", est["h2"]))
    partes.append(
        Paragraph(
            f"Los controles sugeridos provienen del catálogo oficial de NIST CSF 2.0 "
            f"({total_controles} subcategorías) cargado en el sistema. Cada identificador "
            "se verificó contra ese catálogo antes de guardarse; los que no existen se "
            "rechazaron y su riesgo quedó marcado para revisión.",
            est["cuerpo"],
        )
    )

    doc.build(partes, onFirstPage=_numeracion, onLaterPages=_numeracion)
    return buffer.getvalue()
