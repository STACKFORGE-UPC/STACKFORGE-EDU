import csv
import logging
from pathlib import Path
from typing import Any

import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agente_orquestador import ejecutar_consulta_orquestada
from analisis_academico import (
    calcular_indice_participacion,
    calcular_temas_a_repasar,
    clasificar_estado_alumno,
)
from asistente_rag import consultar_asistente_rag
from inicializar_db import (
    inicializar_base_datos,
    puede_marcar_leido,
    registrar_intento,
)

log = logging.getLogger("stackforge.api")

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
CARPETA_DATA = RAIZ_PROYECTO / "data"
RUTA_CSV = CARPETA_DATA / "xAPI-Edu-Data_enriched.csv"

# Respuestas correctas esperadas por tema (alineado con recurso_lectura.html)
RESPUESTAS_CORRECTAS: dict[str, str] = {
    "IT": "b",
    "default": "b",
}

app = FastAPI(
    title="API Plataforma Educativa STACKFORGE",
    description="Endpoints para analítica docente y registro de micro-cuestionarios en PostgreSQL.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

for carpeta, ruta_mount in [
    ("frontend", RAIZ_PROYECTO / "frontend"),
    ("reports", RAIZ_PROYECTO / "reports"),
    ("data", CARPETA_DATA),
]:
    if ruta_mount.exists():
        app.mount(f"/{carpeta}", StaticFiles(directory=str(ruta_mount)), name=carpeta)


class IntentoLecturaRequest(BaseModel):
    alumno_id: str = Field(..., min_length=1, examples=["A001"])
    tema: str = Field(..., min_length=1, examples=["IT"])
    respuesta: str = Field(..., min_length=1, examples=["b"])


class SimuladorIntervencionRequest(BaseModel):
    raisedhands: int = Field(..., ge=0, le=100, examples=[10])
    VisITedResources: int = Field(..., ge=0, le=100, examples=[5])
    AnnouncementsView: int = Field(..., ge=0, le=100, examples=[8])
    Discussion: int = Field(..., ge=0, le=100, examples=[12])
    StudentAbsenceDays: str = Field(..., min_length=1, examples=["Above-7"])


class ConsultaAgenteRequest(BaseModel):
    pregunta: str = Field(..., min_length=1, examples=["¿Cuáles son las materias críticas a repasar?"])


@app.on_event("startup")
def asegurar_base_datos() -> None:
    """Garantiza que las tablas en PostgreSQL estén inicializadas al arrancar."""
    try:
        inicializar_base_datos(RUTA_CSV)
    except psycopg2.OperationalError as exc:
        log.warning(
            "No se pudo conectar a PostgreSQL al iniciar (%s). "
            "Verifica las variables DB_HOST/DB_USER/DB_PASSWORD en .env.",
            exc,
        )


@app.get("/alumnos/riesgo")
def obtener_alumnos_en_riesgo() -> dict[str, Any]:
    """Devuelve la lista de alumnos con indice_participacion < 25%."""
    alumnos_riesgo: list[dict[str, Any]] = []

    with open(RUTA_CSV, mode="r", encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        for fila in lector:
            indice = float(fila["indice_participacion"])
            if indice < 25:
                alumnos_riesgo.append(
                    {
                        "alumno_id": fila["alumno_id"],
                        "StageID": fila["StageID"],
                        "GradeID": fila["GradeID"],
                        "Topic": fila["Topic"],
                        "VisITedResources": int(fila["VisITedResources"]),
                        "indice_participacion": indice,
                        "faltas_mas_7": fila["faltas_mas_7"],
                        "Class": fila["Class"],
                    }
                )

    return {
        "total": len(alumnos_riesgo),
        "alumnos": alumnos_riesgo,
    }


@app.get("/reporte/temas")
def obtener_reporte_temas() -> dict[str, Any]:
    """Devuelve el ranking de asignaturas críticas ordenado de menor a mayor."""
    tabla = calcular_temas_a_repasar(RUTA_CSV)
    return {
        "total_temas": len(tabla),
        "temas": tabla.to_dict(orient="records"),
    }


@app.post("/lectura/registrar_intento")
def registrar_intento_lectura(payload: IntentoLecturaRequest) -> dict[str, Any]:
    """
    Valida la respuesta enviada desde el frontend, registra el intento en PostgreSQL
    e indica si se habilita el botón 'Marcar como leído'.
    """
    respuesta_esperada = RESPUESTAS_CORRECTAS.get(
        payload.tema, RESPUESTAS_CORRECTAS["default"]
    )
    es_correcta = payload.respuesta.strip().lower() == respuesta_esperada.lower()

    try:
        intento = registrar_intento(
            alumno_id=payload.alumno_id.strip(),
            tema=payload.tema.strip(),
            respuesta_correcta=es_correcta,
        )
    except psycopg2.IntegrityError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"El alumno '{payload.alumno_id}' no existe en la base de datos.",
        ) from exc
    except psycopg2.OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail="Base de datos PostgreSQL no disponible. Revisa la configuración en .env.",
        ) from exc

    habilitar = puede_marcar_leido(
        alumno_id=payload.alumno_id.strip(),
        tema=payload.tema.strip(),
    )

    mensaje = (
        "Respuesta correcta. Botón 'Marcar como leído' habilitado."
        if habilitar
        else "Respuesta incorrecta. Revisa la lectura e inténtalo de nuevo."
    )

    return {
        "alumno_id": payload.alumno_id.strip(),
        "tema": payload.tema.strip(),
        "respuesta_correcta": es_correcta,
        "numero_intento": intento["numero_intento"],
        "habilitar_marcar_leido": habilitar,
        "mensaje": mensaje,
        "intento": intento,
    }


@app.post("/simulador/generar_plan")
def generar_plan_simulador(payload: SimuladorIntervencionRequest) -> dict[str, Any]:
    """
    Clasifica el estado de un alumno simulado y genera un plan de intervención
    pedagógica personalizado mediante el motor RAG.
    """
    datos = payload.model_dump()
    indice = calcular_indice_participacion(datos)
    estado = clasificar_estado_alumno(datos)

    ficha_analitica = "\n".join(
        [
            "FICHA ANALÍTICA DE SIMULACIÓN DE INTERVENCIÓN TEMPRANA",
            f"- Estado clasificado: {estado}",
            f"- Índice de participación calculado: {indice:.2f}%",
            f"- Manos levantadas (raisedhands): {datos['raisedhands']}",
            f"- Recursos visitados (VisITedResources): {datos['VisITedResources']}",
            f"- Anuncios vistos (AnnouncementsView): {datos['AnnouncementsView']}",
            f"- Participación en foros (Discussion): {datos['Discussion']}",
            f"- Días de ausencia (StudentAbsenceDays): {datos['StudentAbsenceDays']}",
        ]
    )

    instruccion = (
        f"Genera un plan de intervención pedagógica detallado para un alumno en estado [{estado}] "
        f"con los siguientes indicadores: índice de participación={indice:.2f}%, "
        f"raisedhands={datos['raisedhands']}, VisITedResources={datos['VisITedResources']}, "
        f"AnnouncementsView={datos['AnnouncementsView']}, Discussion={datos['Discussion']}, "
        f"StudentAbsenceDays={datos['StudentAbsenceDays']}. "
        "Recupera estrategias de aprendizaje activo, autoevaluación y retroalimentación."
    )

    resultado_rag = consultar_asistente_rag(
        pregunta=instruccion,
        ficha_externa=ficha_analitica,
    )

    return {
        "estado": estado,
        "indice_participacion": indice,
        "indicadores": datos,
        "ficha_analitica": ficha_analitica,
        "motor": resultado_rag["motor"],
        "plan_intervencion": resultado_rag["respuesta"],
        "chunks_recuperados": resultado_rag["chunks_recuperados"],
    }


@app.post("/agente/chat")
def chat_agente_orquestador(payload: ConsultaAgenteRequest) -> dict[str, Any]:
    """
    Invoca al Agente Orquestador para resolver la consulta del docente
    utilizando herramientas de análisis académico, generación de reportes PDF
    o el motor RAG pedagógico.
    """
    return ejecutar_consulta_orquestada(payload.pregunta.strip())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("servidor_api:app", host="127.0.0.1", port=8000, reload=True)
