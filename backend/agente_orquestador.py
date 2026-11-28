"""
agente_orquestador.py — Agente Orquestador STACKFORGE
======================================================
Capa de enrutamiento por intención que expone las funciones existentes
del proyecto como "herramientas" (tools) de un agente.  No modifica ningún
módulo previo; sólo los importa y los invoca según el contexto de la consulta.

Herramientas disponibles
------------------------
- tool_ranking_temas   → analisis_academico.calcular_temas_a_repasar()
- tool_generar_pdf     → generar_pdf_reporte.generar_reporte_pdf()
- tool_rag_pedagógico  → asistente_rag.consultar_asistente_rag()
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

log = logging.getLogger("stackforge.orquestador")

# ── Rutas de proyecto ─────────────────────────────────────────────────────────
_RAIZ = Path(__file__).resolve().parent.parent
_RUTA_CSV = _RAIZ / "data" / "xAPI-Edu-Data_enriched.csv"
_RUTA_PDF = _RAIZ / "reports" / "Reporte_Alertas_Docente.pdf"

# ── Importaciones lazy (para no romper si un módulo falla en frío) ─────────────

def _importar_calcular_temas():
    from analisis_academico import calcular_temas_a_repasar  # noqa: PLC0415
    return calcular_temas_a_repasar

def _importar_generar_pdf():
    from generar_pdf_reporte import generar_reporte_pdf  # noqa: PLC0415
    return generar_reporte_pdf

def _importar_rag():
    from asistente_rag import consultar_asistente_rag  # noqa: PLC0415
    return consultar_asistente_rag

def _importar_rag_dinamico():
    from asistente_rag import generar_plan_de_accion_dinamico  # noqa: PLC0415
    return generar_plan_de_accion_dinamico


# ════════════════════════════════════════════════════════════════════════════════
# HERRAMIENTAS
# ════════════════════════════════════════════════════════════════════════════════

def _tool_ranking_temas() -> dict[str, Any]:
    """
    Llama a calcular_temas_a_repasar() y formatea el DataFrame como lista
    de registros ordenados de menor a mayor rendimiento.
    """
    calcular_temas_a_repasar = _importar_calcular_temas()
    df = calcular_temas_a_repasar(ruta_csv=_RUTA_CSV)

    registros = df.to_dict(orient="records")

    # Narrativa de texto para el chat
    lineas = ["📊 **Ranking de asignaturas por rendimiento** (de menor a mayor):\n"]
    for i, r in enumerate(registros, 1):
        barra = "▓" * int(r["indice_participacion_promedio"] / 5)  # escala visual
        lineas.append(
            f"{i}. **{r['Topic']}** — índice: {r['indice_participacion_promedio']:.1f}%  "
            f"| nota: {r['nota_promedio']:.2f}  | alumnos: {r['total_alumnos']}  {barra}"
        )

    return {
        "tool_used": "ranking_temas",
        "status": "completado",
        "response_text": "\n".join(lineas),
        "response_data": registros,
    }


def _tool_generar_pdf() -> dict[str, Any]:
    """
    Genera el Reporte_Alertas_Docente.pdf y devuelve la ruta relativa
    para que el frontend pueda construir un enlace de descarga.
    """
    generar_reporte_pdf = _importar_generar_pdf()
    ruta_generada: Path = generar_reporte_pdf(ruta_csv=_RUTA_CSV, ruta_pdf=_RUTA_PDF)

    ruta_relativa = "/reports/" + ruta_generada.name

    return {
        "tool_used": "generar_pdf",
        "status": "completado",
        "response_text": (
            f"✅ **Reporte PDF generado correctamente.**\n\n"
            f"Haz clic en el enlace para descargarlo: "
            f"[{ruta_generada.name}]({ruta_relativa})"
        ),
        "response_data": {
            "ruta_pdf": str(ruta_generada),
            "ruta_relativa": ruta_relativa,
            "nombre_archivo": ruta_generada.name,
        },
    }


def _tool_rag_pedagogico(consulta: str) -> dict[str, Any]:
    """
    Llama al motor RAG con la pregunta del docente.
    Si se detecta un alumno_id en la consulta, usa el Agente de Soluciones
    Dinámicas (generar_plan_de_accion_dinamico) para un plan personalizado.
    De lo contrario, usa consultar_asistente_rag estándar.
    """
    alumno_id_detectado = _detectar_alumno(consulta)

    if alumno_id_detectado:
        # Ruta dinámica: plan de intervención personalizado por alumno
        generar_plan = _importar_rag_dinamico()
        resultado = generar_plan(alumno_id_detectado, consulta)

        respuesta_texto = resultado.get("respuesta", "Sin respuesta del Agente Dinámico.")
        estrategias = resultado.get("estrategias_recuperadas", [])
        motor = resultado.get("motor", "Coach RAG Dinámico")

        if estrategias:
            fuentes = {c.get("fuente", "?") for c in estrategias}
            nota_fuentes = f"\n\n🔍 *Estrategias consultadas: {', '.join(sorted(fuentes))}*"
        else:
            nota_fuentes = ""

        return {
            "tool_used": "rag_pedagogico",
            "status": "completado",
            "response_text": respuesta_texto + nota_fuentes,
            "response_data": {
                "motor": motor,
                "alumno_id": alumno_id_detectado,
                "chunks_recuperados": estrategias,
            },
        }

    # Ruta estándar: consulta general sin alumno específico
    consultar_asistente_rag = _importar_rag()
    resultado = consultar_asistente_rag(pregunta=consulta)

    respuesta_texto = resultado.get("respuesta", "Sin respuesta del RAG.")
    chunks = resultado.get("chunks_recuperados", [])
    motor = resultado.get("motor", "RAG Local")
    alumno_id = resultado.get("alumno_id")

    if chunks:
        fuentes = {c.get("fuente", "?") for c in chunks}
        nota_fuentes = f"\n\n🔍 *Fuentes consultadas: {', '.join(sorted(fuentes))}*"
    else:
        nota_fuentes = ""

    return {
        "tool_used": "rag_pedagogico",
        "status": "completado",
        "response_text": respuesta_texto + nota_fuentes,
        "response_data": {
            "motor": motor,
            "alumno_id": alumno_id,
            "chunks_recuperados": chunks,
        },
    }


# ════════════════════════════════════════════════════════════════════════════════
# ENRUTADOR DE INTENCIÓN
# ════════════════════════════════════════════════════════════════════════════════

# Palabras clave por intención
_KW_RANKING = re.compile(
    r"\b(ranking|peor rendimiento|materias cr[ií]ticas|temas a repasar|asignaturas|"
    r"cu[aá]les son|rendimiento|comparar materias|orden|clasificaci[oó]n)\b",
    re.IGNORECASE,
)

_KW_PDF = re.compile(
    r"\b(generar reporte|crear pdf|documento formal|informe|reporte pdf|descargar|"
    r"exportar|imprimir|generar pdf|genera el pdf)\b",
    re.IGNORECASE,
)

# Detecta alumno_id del tipo A001–A999 en la consulta
_RE_ALUMNO = re.compile(r"\bA(\d{3})\b", re.IGNORECASE)


def _detectar_alumno(consulta: str) -> str | None:
    """Extrae el primer alumno_id encontrado en la consulta (ej. 'A003')."""
    m = _RE_ALUMNO.search(consulta)
    return f"A{m.group(1).zfill(3)}" if m else None


def _decidir_herramienta(consulta: str) -> str:
    """
    Lógica de enrutamiento basada en palabras clave.
    Orden de prioridad: PDF > Ranking > RAG (fallback).
    """
    if _KW_PDF.search(consulta):
        return "pdf"
    if _KW_RANKING.search(consulta):
        return "ranking"
    return "rag"


# ════════════════════════════════════════════════════════════════════════════════
# PUNTO DE ENTRADA PRINCIPAL
# ════════════════════════════════════════════════════════════════════════════════

def ejecutar_consulta_orquestada(consulta: str) -> dict[str, Any]:
    """
    Función principal del agente orquestador.

    Parámetros
    ----------
    consulta : str
        Pregunta o instrucción en lenguaje natural del docente.

    Devuelve
    --------
    dict con claves:
        - tool_used      : nombre de la herramienta utilizada
        - status         : 'completado' | 'error'
        - response_text  : texto Markdown listo para el chat del frontend
        - response_data  : payload estructurado (opcional, para uso programático)
        - error          : mensaje de error (sólo cuando status='error')
    """
    if not consulta or not consulta.strip():
        return {
            "tool_used": "ninguna",
            "status": "error",
            "response_text": "⚠️ La consulta está vacía. Por favor escribe una pregunta.",
            "response_data": {},
            "error": "consulta_vacia",
        }

    herramienta = _decidir_herramienta(consulta)
    alumno_id = _detectar_alumno(consulta)

    log.info("Orquestador → herramienta='%s'  alumno='%s'  consulta='%.80s'",
             herramienta, alumno_id, consulta)

    try:
        if herramienta == "ranking":
            return _tool_ranking_temas()

        if herramienta == "pdf":
            return _tool_generar_pdf()

        # Fallback: motor RAG pedagógico
        return _tool_rag_pedagogico(consulta)

    except Exception as exc:  # noqa: BLE001
        log.exception("Error en herramienta '%s': %s", herramienta, exc)
        return {
            "tool_used": herramienta,
            "status": "error",
            "response_text": (
                f"❌ Ocurrió un error al ejecutar la herramienta **{herramienta}**: "
                f"`{type(exc).__name__}: {exc}`"
            ),
            "response_data": {},
            "error": str(exc),
        }


# ── Prueba rápida en modo CLI ─────────────────────────────────────────────────
if __name__ == "__main__":
    import json

    casos = [
        "¿Cuáles son las materias con peor rendimiento?",
        "Genera el reporte PDF de alertas",
        "Analiza al alumno A003 y dime qué plan de acción sugieres",
        "¿Qué estrategias de aprendizaje activo recomiendas para alumnos con baja participación?",
    ]

    for c in casos:
        print(f"\n{'='*70}")
        print(f"CONSULTA: {c}")
        resultado = ejecutar_consulta_orquestada(c)
        print(f"HERRAMIENTA: {resultado['tool_used']}  |  STATUS: {resultado['status']}")
        print(resultado["response_text"][:400])
