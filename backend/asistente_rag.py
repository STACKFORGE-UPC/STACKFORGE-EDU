import json
import math
import os
import re
import urllib.error
import urllib.request
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg2

from db_config import conectar_postgres
from sistema_alertas import evaluar_alertas_escolares

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
CARPETA_DATA = RAIZ_PROYECTO / "data"
CARPETA_FRONTEND = RAIZ_PROYECTO / "frontend"

RUTA_CSV = CARPETA_DATA / "xAPI-Edu-Data_enriched.csv"
RUTA_VECTOR_STORE = CARPETA_DATA / "vector_store_lms.json"

STOPWORDS_ES = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al",
    "a", "en", "con", "por", "para", "y", "o", "que", "es", "son", "se", "su",
    "sus", "como", "más", "pero", "si", "no", "este", "esta", "estos", "estas",
}


class _ExtractorLecturasHTML(HTMLParser):
    """Extrae párrafos y encabezados de lectura desde archivos HTML del LMS."""

    def __init__(self) -> None:
        super().__init__()
        self._capturando = False
        self._tag_actual = ""
        self._buffer: list[str] = []
        self.bloques: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"article"}:
            self._capturando = True
        elif self._capturando and tag in {"p", "h1", "h2", "h3", "legend"}:
            self._tag_actual = tag
            self._buffer = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "article":
            self._capturando = False
        elif self._capturando and tag == self._tag_actual:
            texto = " ".join("".join(self._buffer).split())
            if len(texto) > 25:
                self.bloques.append(texto)
            self._tag_actual = ""
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._capturando and self._tag_actual:
            self._buffer.append(data)


def _tokenizar(texto: str) -> list[str]:
    tokens = re.findall(r"[a-záéíóúñü0-9]+", texto.lower())
    return [t for t in tokens if len(t) > 2 and t not in STOPWORDS_ES]


def _segmentar_en_chunks(
    texto: str, tamano_palabras: int = 55, solapamiento: int = 12
) -> list[str]:
    """Divide un texto largo en fragmentos (chunks) con solapamiento."""
    palabras = texto.split()
    if len(palabras) <= tamano_palabras:
        return [texto]

    chunks: list[str] = []
    paso = max(1, tamano_palabras - solapamiento)
    for inicio in range(0, len(palabras), paso):
        fragmento = " ".join(palabras[inicio : inicio + tamano_palabras])
        if fragmento:
            chunks.append(fragmento)
        if inicio + tamano_palabras >= len(palabras):
            break
    return chunks


def ingestar_documentos_lms(
    rutas_html: list[Path] | None = None,
    ruta_store: Path = RUTA_VECTOR_STORE,
) -> dict[str, Any]:
    """
    Extrae textos educativos del LMS, los segmenta en chunks y construye
    una base vectorial local ligera (TF-IDF normalizado + similitud coseno).
    """
    if rutas_html is None:
        rutas_html = [
            CARPETA_FRONTEND / "index.html",
            CARPETA_FRONTEND / "recurso_lectura.html",
        ]

    documentos: list[dict[str, str]] = []
    vistas: set[str] = set()

    for ruta in rutas_html:
        if not ruta.exists():
            continue
        contenido = ruta.read_text(encoding="utf-8")
        extractor = _ExtractorLecturasHTML()
        extractor.feed(contenido)

        texto_completo = " ".join(extractor.bloques)
        for idx, chunk in enumerate(_segmentar_en_chunks(texto_completo), start=1):
            if chunk not in vistas:
                vistas.add(chunk)
                documentos.append(
                    {
                        "id": f"{ruta.name}#chunk-{idx}",
                        "fuente": ruta.name,
                        "texto": chunk,
                    }
                )

    # Construir vocabulario e IDF
    tokens_por_doc = [_tokenizar(d["texto"]) for d in documentos]
    vocabulario = sorted({tok for tokens in tokens_por_doc for tok in tokens})
    indice_vocab = {tok: i for i, tok in enumerate(vocabulario)}
    n_docs = max(1, len(documentos))

    df_counts: Counter[str] = Counter()
    for tokens in tokens_por_doc:
        df_counts.update(set(tokens))

    idf = {
        tok: math.log((1 + n_docs) / (1 + df_counts[tok])) + 1.0
        for tok in vocabulario
    }

    vectores: list[list[float]] = []
    for tokens in tokens_por_doc:
        vec = np.zeros(len(vocabulario), dtype=float)
        tf = Counter(tokens)
        total = max(1, len(tokens))
        for tok, freq in tf.items():
            vec[indice_vocab[tok]] = (freq / total) * idf[tok]
        norma = float(np.linalg.norm(vec))
        if norma > 0:
            vec = vec / norma
        vectores.append(vec.tolist())

    store = {
        "vocabulario": vocabulario,
        "idf": idf,
        "documentos": documentos,
        "vectores": vectores,
    }
    ruta_store.parent.mkdir(parents=True, exist_ok=True)
    ruta_store.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"total_chunks": len(documentos), "vocabulario": len(vocabulario)}


def buscar_contexto_curso(
    consulta: str,
    top_k: int = 3,
    ruta_store: Path = RUTA_VECTOR_STORE,
) -> list[dict[str, Any]]:
    """Recupera los chunks más relevantes de la base vectorial local."""
    if not ruta_store.exists():
        ingestar_documentos_lms(ruta_store=ruta_store)

    store = json.loads(ruta_store.read_text(encoding="utf-8"))
    vocabulario: list[str] = store["vocabulario"]
    idf: dict[str, float] = store["idf"]
    documentos: list[dict[str, str]] = store["documentos"]
    matriz = np.array(store["vectores"], dtype=float)

    if not documentos or not vocabulario:
        return []

    indice_vocab = {tok: i for i, tok in enumerate(vocabulario)}
    tokens_q = _tokenizar(consulta)
    vec_q = np.zeros(len(vocabulario), dtype=float)
    tf_q = Counter(tokens_q)
    total_q = max(1, len(tokens_q))
    for tok, freq in tf_q.items():
        if tok in indice_vocab:
            vec_q[indice_vocab[tok]] = (freq / total_q) * idf[tok]

    norma_q = float(np.linalg.norm(vec_q))
    if norma_q > 0:
        vec_q = vec_q / norma_q

    similitudes = matriz @ vec_q
    indices_top = np.argsort(similitudes)[::-1][:top_k]

    resultados: list[dict[str, Any]] = []
    for idx in indices_top:
        resultados.append(
            {
                "id": documentos[idx]["id"],
                "fuente": documentos[idx]["fuente"],
                "similitud": round(float(similitudes[idx]), 4),
                "texto": documentos[idx]["texto"],
            }
        )
    return resultados


def obtener_ficha_alumno(
    alumno_id: str,
    ruta_csv: Path = RUTA_CSV,
) -> str:
    """
    Recupera la ficha analítica de un alumno desde xAPI-Edu-Data_enriched.csv
    y su historial de intentos desde PostgreSQL como texto limpio.
    """
    df = pd.read_csv(ruta_csv)
    fila = df.loc[df["alumno_id"] == alumno_id]
    if fila.empty:
        return f"No se encontró información analítica para el alumno '{alumno_id}'."

    r = fila.iloc[0]
    alertas = [
        a for a in evaluar_alertas_escolares(ruta_csv=ruta_csv)
        if a["alumno_id"] == alumno_id
    ]
    motivos_alerta = alertas[0]["motivos"] if alertas else ["Sin alertas activas"]

    lineas = [
        f"FICHA ANALÍTICA DEL ALUMNO {alumno_id}",
        f"- Nivel / Grado: {r['StageID']} | {r['GradeID']} (Sección {r['SectionID']})",
        f"- Asignatura principal: {r['Topic']} | Rendimiento (Class): {r['Class']}",
        f"- Índice de participación: {float(r['indice_participacion']):.2f}%",
        (
            f"- Desglose: manos levantadas={int(r['raisedhands'])}, "
            f"recursos visitados={int(r['VisITedResources'])}, "
            f"anuncios vistos={int(r['AnnouncementsView'])}, "
            f"discusión={int(r['Discussion'])}"
        ),
        f"- Inasistencias: {r['StudentAbsenceDays']} (faltas > 7: {r['faltas_mas_7']})",
        f"- Alertas activas ({len(motivos_alerta) if alertas else 0}): {', '.join(motivos_alerta)}",
    ]

    try:
        with conectar_postgres(dict_cursor=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT tema, numero_intento, respuesta_correcta, fecha_hora
                    FROM intentos_lectura
                    WHERE alumno_id = %s
                    ORDER BY id ASC;
                    """,
                    (alumno_id,),
                )
                intentos = cur.fetchall()
                cur.execute(
                    """
                    SELECT tema, marcado_leido
                    FROM estado_recursos
                    WHERE alumno_id = %s;
                    """,
                    (alumno_id,),
                )
                estados = cur.fetchall()

        if intentos:
            lineas.append("- Historial de intentos en LMS:")
            for it in intentos:
                estado_txt = "Correcta" if it["respuesta_correcta"] else "Incorrecta"
                lineas.append(
                    f"  * Tema {it['tema']} | Intento #{it['numero_intento']}: "
                    f"{estado_txt} ({it['fecha_hora']})"
                )
        else:
            lineas.append("- Historial de intentos en LMS: Sin intentos registrados aún.")

        if estados:
            resumen_leido = ", ".join(
                f"{e['tema']}={'Leído' if e['marcado_leido'] else 'Pendiente'}"
                for e in estados
            )
            lineas.append(f"- Estado de lecturas: {resumen_leido}")
    except psycopg2.Error:
        lineas.append("- Historial de intentos en LMS: PostgreSQL no disponible en este entorno.")

    return "\n".join(lineas)


def _llamar_ollama(prompt: str, modelo: str = "llama3.2") -> str | None:
    """Intenta consultar un servidor Ollama local si está disponible."""
    payload = json.dumps(
        {"model": modelo, "prompt": prompt, "stream": False}
    ).encode("utf-8")
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def _sintetizar_respuesta_pedagogica(
    pregunta: str,
    ficha_alumno: str | None,
    chunks_curso: list[dict[str, Any]],
) -> str:
    """Genera una respuesta estructurada y accionable basada en el contexto recuperado."""
    partes: list[str] = ["=== RESPUESTA DEL ASISTENTE PEDAGÓGICO (RAG) ==="]

    if ficha_alumno:
        partes.append("\n[1. Diagnóstico del Alumno]")
        partes.append(ficha_alumno)

        partes.append("\n[2. Plan de Intervención Pedagógica Sugerido]")
        texto_lower = ficha_alumno.lower()
        pasos_agregados = False

        if "above-7" in texto_lower or "inasistencias críticas" in texto_lower or "faltas > 7: sí" in texto_lower:
            partes.append(
                "• Seguimiento de asistencia: Contactar al apoderado/tutor y revisar causas de las inasistencias (> 7 días)."
            )
            pasos_agregados = True

        if "visitedresources" in texto_lower or "lecturas y recursos pendientes" in texto_lower or "crítico" in texto_lower or "preventivo" in texto_lower:
            partes.append(
                "• Nivelación de contenidos: Asignar la lectura guiada del LMS con micro-cuestionario obligatorio y retroalimentación inmediata."
            )
            pasos_agregados = True

        if "raisedhands" in texto_lower or "discussion" in texto_lower or "baja participación" in texto_lower:
            partes.append(
                "• Activación en aula y foros: Implementar preguntas dirigidas de baja presión y metas semanales breves en foros de discusión."
            )
            pasos_agregados = True

        if "announcementsview" in texto_lower:
            partes.append(
                "• Comunicación y seguimiento: Activar recordatorios semanales de anuncios clave y verificar lectura antes de evaluaciones."
            )
            pasos_agregados = True

        if not pasos_agregados:
            partes.append(
                "• Consolidación del aprendizaje: Mantener el ritmo actual mediante retos de profundización y tutoría entre pares."
            )

    if chunks_curso:
        partes.append("\n[3. Fundamento del Contenido del Curso Recuperado]")
        for chunk in chunks_curso[:2]:
            partes.append(f"• ({chunk['id']}): {chunk['texto']}")

    if not ficha_alumno and not chunks_curso:
        partes.append(
            f"No se encontró contexto específico para: '{pregunta}'. "
            "Verifica el ID del alumno o ejecuta la ingesta de documentos."
        )

    return "\n".join(partes)


def consultar_asistente_rag(
    pregunta: str,
    usar_ollama: bool = False,
    modelo_ollama: str = "llama3.2",
    ficha_externa: str | None = None,
) -> dict[str, Any]:
    """
    Motor RAG: combina búsqueda vectorial del curso con la ficha del alumno
    (o una ficha simulada externa) y genera la respuesta pedagógica.
    """
    match_id = re.search(r"\b(A\d{3})\b", pregunta.upper())
    alumno_id = match_id.group(1) if match_id else None

    ficha_alumno = ficha_externa or (obtener_ficha_alumno(alumno_id) if alumno_id else None)
    chunks_curso = buscar_contexto_curso(pregunta, top_k=3)

    prompt_completo = (
        "Eres un asesor pedagógico experto. Responde en español de forma clara y accionable.\n\n"
        f"PREGUNTA DEL DOCENTE:\n{pregunta}\n\n"
        f"DATOS DEL ALUMNO:\n{ficha_alumno or 'No aplica'}\n\n"
        "FRAGMENTOS DEL CURSO:\n"
        + "\n".join(f"- {c['texto']}" for c in chunks_curso)
    )

    respuesta_llm = _llamar_ollama(prompt_completo, modelo=modelo_ollama) if usar_ollama else None
    motor_usado = f"Ollama ({modelo_ollama})" if respuesta_llm else "Sintetizador RAG Local"
    respuesta = respuesta_llm or _sintetizar_respuesta_pedagogica(
        pregunta, ficha_alumno, chunks_curso
    )

    return {
        "pregunta": pregunta,
        "alumno_id": alumno_id,
        "motor": motor_usado,
        "chunks_recuperados": chunks_curso,
        "respuesta": respuesta,
    }


if __name__ == "__main__":
    info_ingesta = ingestar_documentos_lms()
    print(f"Base vectorial actualizada: {info_ingesta}\n")

    consulta_ejemplo = (
        "¿Por qué el alumno A003 tiene alertas de riesgo y qué plan de "
        "intervención pedagógica me sugieres?"
    )
    resultado = consultar_asistente_rag(consulta_ejemplo, usar_ollama=False)
    print(f"Motor utilizado: {resultado['motor']}\n")
    print(resultado["respuesta"])
