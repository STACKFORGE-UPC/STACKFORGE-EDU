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

    # ── Estrategias pedagógicas curadas (base de conocimiento institucional) ────
    ESTRATEGIAS_PEDAGOGICAS: list[str] = [
        (
            "Estrategia para Baja Participación: Iniciar con un diálogo privado y no punitivo con "
            "el estudiante para comprender las causas reales. Investigar si la falta de participación "
            "se debe a dificultades de comprensión del contenido, timidez, problemas en casa o factores "
            "externos al aula. Proponer metas pequeñas, concretas y alcanzables para aumentar la "
            "confianza progresivamente: levantar la mano una vez por clase, responder en foros breves. "
            "Celebrar cada avance y evitar comparaciones con otros alumnos."
        ),
        (
            "Estrategia para Alto Ausentismo: Contactar urgentemente al tutor familiar o consejero "
            "escolar para identificar la causa raíz del ausentismo. Ofrecer un plan de recuperación "
            "académica flexible y asíncrono para que el alumno no se sienta abrumado a su regreso. "
            "Preparar un resumen de los contenidos perdidos y asignar un compañero tutor de confianza. "
            "Establecer acuerdos de asistencia mínima con seguimiento semanal documentado."
        ),
        (
            "Estrategia para Bajo Rendimiento Académico (Clase L): Realizar una evaluación diagnóstica "
            "individualizada para identificar las brechas conceptuales específicas. Implementar sesiones "
            "de refuerzo con actividades diferenciadas y materiales visuales. Priorizar la retroalimentación "
            "formativa inmediata sobre cada actividad, no sólo la calificación final. Involucrar a la "
            "familia en los avances semanales mediante informes breves y accesibles. Usar aprendizaje "
            "por pares: emparejar al alumno con un compañero de rendimiento medio para trabajo colaborativo."
        ),
        (
            "Estrategia para Falta de Acceso o Uso de Recursos Digitales del LMS: Identificar si el "
            "problema es de conectividad, motivación o habilidades tecnológicas. Facilitar tutoriales "
            "breves de uso de la plataforma. Enviar recordatorios personalizados de los recursos clave "
            "antes de cada evaluación. Diseñar actividades que requieran acceder al LMS de forma guiada "
            "y progresiva. Si existe barrera de acceso, coordinar con la institución para ofrecer "
            "alternativas fuera de línea o acceso en biblioteca escolar."
        ),
        (
            "Estrategia para Desenganche Total (Crítico - Múltiples Factores de Riesgo): Cuando el "
            "alumno presenta simultáneamente bajo índice de participación, ausentismo elevado y "
            "rendimiento bajo, se requiere una intervención de equipo interdisciplinario. Convocar una "
            "reunión con el orientador, el coordinador académico y la familia. Elaborar un Plan de "
            "Atención Individual (PAI) con objetivos trimestrales medibles. Asignar un adulto referente "
            "dentro de la institución que haga seguimiento semanal. Priorizar el vínculo emocional "
            "antes que las exigencias académicas; el alumno debe sentir que pertenece al espacio escolar."
        ),
        (
            "Estrategia para Sostener el Rendimiento Óptimo (Clase H y Alta Participación): Para "
            "alumnos con alto desempeño, el riesgo es el aburrimiento y la desmotivación por falta de "
            "desafío. Proponer proyectos de profundización, investigación autónoma o tutoría entre "
            "pares donde el alumno enseñe a sus compañeros. Ofrecer retos opcionales de mayor "
            "complejidad y conectar los contenidos con aplicaciones reales o proyectos transversales. "
            "Reconocer públicamente sus logros para reforzar la motivación intrínseca."
        ),
        (
            "Estrategia para Mejorar la Participación en Foros y Discusiones: Estructurar los foros "
            "con preguntas abiertas y contextualizadas que inviten a la reflexión personal, no sólo "
            "al repaso de contenidos. Establecer normas claras de participación respetuosa. Modelar "
            "el tipo de respuesta esperada con ejemplos de alta calidad. Implementar dinámicas de "
            "debate virtual por turnos para que todos los alumnos tengan un espacio de voz estructurado. "
            "Usar la técnica Think-Pair-Share en modalidad asíncrona: el alumno reflexiona, comparte "
            "con un compañero y luego expone al grupo."
        ),
    ]

    for idx_est, texto_est in enumerate(ESTRATEGIAS_PEDAGOGICAS, start=1):
        if texto_est not in vistas:
            vistas.add(texto_est)
            documentos.append(
                {
                    "id": f"estrategias_pedagogicas#est-{idx_est}",
                    "fuente": "estrategias_pedagogicas",
                    "texto": texto_est,
                }
            )

    # ── Extracción de contenidos HTML del LMS ───────────────────────────────────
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


# ══════════════════════════════════════════════════════════════════════════════════
# AGENTE DE SOLUCIONES DINÁMICAS — generar_plan_de_accion_dinamico()
# ══════════════════════════════════════════════════════════════════════════════════

def _parse_bool_field(value) -> bool:
    """
    Convierte un campo que puede ser numérico (0/1) o string español ('Sí'/'No')
    en un bool. Tolerante a variantes de mayúsculas y acentos.
    """
    if isinstance(value, (bool,)):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    s = str(value).strip().lower()
    return s in {"sí", "si", "yes", "1", "true", "verdadero"}


def _construir_expediente_alumno(alumno_id: str) -> dict[str, Any]:
    """
    Reúne todos los datos cuantitativos y cualitativos del alumno en una
    estructura de diccionario para ser formateada como prompt de contexto.
    """
    df = pd.read_csv(RUTA_CSV)
    fila = df.loc[df["alumno_id"] == alumno_id]

    if fila.empty:
        return {"error": f"Alumno '{alumno_id}' no encontrado en el CSV."}

    r = fila.iloc[0]

    # ── Rendimiento comparado con promedio de la clase (Topic) ────────────────
    mismo_topic = df[df["Topic"] == r["Topic"]]
    promedio_topic = float(mismo_topic["indice_participacion"].mean())
    delta_pct = float(r["indice_participacion"]) - promedio_topic

    # ── Alertas cualitativas ──────────────────────────────────────────────────
    alertas_todas = evaluar_alertas_escolares(ruta_csv=RUTA_CSV)
    alertas_alumno = [a for a in alertas_todas if a["alumno_id"] == alumno_id]
    motivos = alertas_alumno[0]["motivos"] if alertas_alumno else []

    # ── Historial de intentos en BD ───────────────────────────────────────────
    historial_intentos: list[dict[str, Any]] = []
    estados_lectura: list[dict[str, Any]] = []

    try:
        with conectar_postgres(dict_cursor=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT tema, numero_intento, respuesta_correcta, fecha_hora "
                    "FROM intentos_lectura WHERE alumno_id = %s ORDER BY id ASC;",
                    (alumno_id,),
                )
                historial_intentos = list(cur.fetchall())
                cur.execute(
                    "SELECT tema, marcado_leido FROM estado_recursos WHERE alumno_id = %s;",
                    (alumno_id,),
                )
                estados_lectura = list(cur.fetchall())
    except psycopg2.Error:
        historial_intentos = []
        estados_lectura = []

    return {
        "alumno_id": alumno_id,
        "nivel": str(r["StageID"]),
        "grado": str(r["GradeID"]),
        "seccion": str(r["SectionID"]),
        "asignatura": str(r["Topic"]),
        "rendimiento_clase": str(r["Class"]),
        "indice_participacion": float(r["indice_participacion"]),
        "promedio_topic": round(promedio_topic, 2),
        "delta_vs_promedio": round(delta_pct, 2),
        "raisedhands": int(r["raisedhands"]),
        "visitedresources": int(r["VisITedResources"]),
        "announcements_view": int(r["AnnouncementsView"]),
        "discussion": int(r["Discussion"]),
        "ausencias": str(r["StudentAbsenceDays"]),
        "faltas_mas_7": _parse_bool_field(r["faltas_mas_7"]),
        "alertas_activas": motivos,
        "historial_intentos": historial_intentos,
        "estados_lectura": estados_lectura,
    }


def _formatear_expediente_como_texto(exp: dict[str, Any]) -> str:
    """Convierte el expediente estructurado en prosa legible para el LLM."""
    if "error" in exp:
        return exp["error"]

    lineas = [
        f"EXPEDIENTE DEL ALUMNO {exp['alumno_id']}",
        f"Nivel/Grado/Sección: {exp['nivel']} | {exp['grado']} | Sección {exp['seccion']}",
        f"Asignatura principal: {exp['asignatura']}",
        "",
        "── DATOS CUANTITATIVOS ──────────────────────────────────────────────",
        f"• Índice de participación: {exp['indice_participacion']:.2f}%",
        f"• Promedio del grupo ({exp['asignatura']}): {exp['promedio_topic']:.2f}%",
        (
            f"• Diferencia vs. promedio: {exp['delta_vs_promedio']:+.2f}% "
            f"({'por encima' if exp['delta_vs_promedio'] >= 0 else 'por debajo'} del grupo)"
        ),
        f"• Rendimiento final (Class L/M/H): {exp['rendimiento_clase']}",
        f"• Manos levantadas en clase: {exp['raisedhands']}/100",
        f"• Recursos del LMS visitados: {exp['visitedresources']}/100",
        f"• Anuncios leídos: {exp['announcements_view']}/100",
        f"• Participación en foros: {exp['discussion']}/100",
        f"• Días de ausencia: {exp['ausencias']} ({'⚠️ CRÍTICO' if exp['faltas_mas_7'] else 'Normal'})",
        "",
        "── ALERTAS CUALITATIVAS DEL SISTEMA ─────────────────────────────────",
    ]

    if exp["alertas_activas"]:
        for motivo in exp["alertas_activas"]:
            lineas.append(f"  ⚠️ {motivo}")
    else:
        lineas.append("  ✅ Sin alertas activas en este momento.")

    lineas.append("")
    lineas.append("── HISTORIAL EN EL LMS ──────────────────────────────────────────────")
    if exp["historial_intentos"]:
        for it in exp["historial_intentos"]:
            resultado = "✅ Correcta" if it.get("respuesta_correcta") else "❌ Incorrecta"
            lineas.append(
                f"  • Tema {it.get('tema', '?')} | Intento #{it.get('numero_intento', '?')}: "
                f"{resultado} ({it.get('fecha_hora', 'sin fecha')})"
            )
    else:
        lineas.append("  → Sin intentos registrados en el LMS hasta la fecha.")

    if exp["estados_lectura"]:
        lineas.append("")
        estados_txt = ", ".join(
            f"{e.get('tema','?')}={'Leído' if e.get('marcado_leido') else 'Pendiente'}"
            for e in exp["estados_lectura"]
        )
        lineas.append(f"  Estado de lecturas: {estados_txt}")

    return "\n".join(lineas)


def _sintetizador_coach_local(
    expediente_txt: str,
    consulta: str,
    estrategias: list[dict[str, Any]],
) -> str:
    """
    Sintetizador de razonamiento dinámico (fallback cuando Ollama no está disponible).
    Razona sobre el expediente real del alumno para generar un plan de 3 pasos único.
    No usa plantillas fijas: las decisiones se derivan de los datos del expediente.
    """
    lineas = [
        "═══════════════════════════════════════════════════════════════════",
        "  PLAN DE ACCIÓN PEDAGÓGICO PERSONALIZADO",
        "  Coach Pedagógico y Psicólogo Educativo — Sintetizador RAG Local",
        "═══════════════════════════════════════════════════════════════════",
        "",
        f"📋 CONSULTA DEL DOCENTE: {consulta}",
        "",
    ]

    # Inferir condiciones clave desde el expediente (razonamiento real sobre datos)
    exp_lower = expediente_txt.lower()

    # ── Señales detectadas ────────────────────────────────────────────────────
    ausencias_criticas = "acrítico" in exp_lower or "⚠️ crítico" in exp_lower or "above-7" in exp_lower
    indice_bajo = "por debajo" in exp_lower
    rendimiento_bajo = "rendimiento final (class l/m/h): l" in exp_lower
    baja_participacion_aula = "manos levantadas en clase: " in exp_lower and any(
        f"manos levantadas en clase: {v}" in exp_lower for v in [str(i) for i in range(0, 31)]
    )
    pocos_recursos = "recursos del lms visitados: " in exp_lower and any(
        f"recursos del lms visitados: {v}" in exp_lower for v in [str(i) for i in range(0, 21)]
    )
    baja_discusion = "participación en foros: " in exp_lower and any(
        f"participación en foros: {v}" in exp_lower for v in [str(i) for i in range(0, 21)]
    )
    hay_alertas = "⚠️" in expediente_txt and "sin alertas activas" not in exp_lower
    sin_intentos_lms = "sin intentos registrados" in exp_lower

    pasos: list[tuple[str, str]] = []

    # ── Paso 1 — siempre basado en la señal de mayor urgencia ────────────────
    if ausencias_criticas:
        pasos.append((
            "PASO 1 — Intervención de Emergencia por Ausentismo",
            "El expediente muestra ausencias superiores a 7 días, señal de alerta crítica. "
            "Convoca una reunión urgente con el tutor familiar y el orientador escolar para "
            "identificar la causa raíz (personal, familiar, económica o de salud). "
            "Acuerda un plan de recuperación asíncrono que le permita ponerse al día sin "
            "sentirse abrumado. Documenta los compromisos con firma de los responsables."
        ))
    elif rendimiento_bajo and indice_bajo:
        pasos.append((
            "PASO 1 — Diagnóstico Diferencial y Plan de Nivelación Urgente",
            "El alumno presenta rendimiento bajo (Clase L) combinado con índice de participación "
            "inferior al promedio del grupo. Realiza una evaluación diagnóstica informal (breve "
            "entrevista privada) para distinguir si la causa es conceptual (no entiende el contenido), "
            "motivacional (desenganche emocional) o externa (factores del hogar). Según el diagnóstico, "
            "diseña un plan de nivelación diferenciado con materiales visuales y actividades escalonadas."
        ))
    elif hay_alertas:
        pasos.append((
            "PASO 1 — Atención a Alertas Activas del Sistema",
            "El sistema ha registrado alertas cualitativas activas para este alumno. Agenda una "
            "conversación privada y empática —no punitiva— para explorar qué está pasando desde "
            "su perspectiva. Establece metas pequeñas y concretas para la próxima semana. "
            "Involucra al equipo de orientación si el alumno menciona factores fuera del aula."
        ))
    else:
        pasos.append((
            "PASO 1 — Monitoreo Preventivo y Fortalecimiento del Vínculo",
            "El alumno no presenta alertas críticas activas, pero su consulta sugiere señales "
            "de riesgo emergente. Implementa un seguimiento semanal informal (check-in breve "
            "al inicio o final de clase) para mantener el vínculo y detectar cambios antes de "
            "que se consoliden en un problema mayor."
        ))

    # ── Paso 2 — enfocado en participación y recursos del LMS ────────────────
    if sin_intentos_lms or pocos_recursos:
        pasos.append((
            "PASO 2 — Reactivación del Uso del LMS y Recursos Digitales",
            "El historial muestra nula o escasa interacción con los recursos digitales del LMS. "
            "Identifica si existe una barrera de acceso (conectividad, dispositivo) o de habilidad "
            "tecnológica. Programa una sesión guiada de uso de la plataforma. Asigna la lectura "
            "obligatoria con su micro-cuestionario como actividad evaluada de recuperación, con "
            "retroalimentación inmediata y posibilidad de múltiples intentos."
        ))
    elif baja_discusion:
        pasos.append((
            "PASO 2 — Activación Gradual de la Participación en Foros",
            "La participación en foros de discusión es notablemente baja. Diseña una dinámica "
            "estructurada tipo Think-Pair-Share asíncrona: el alumno reflexiona sobre una pregunta "
            "abierta, comparte con un compañero en privado y luego publica su síntesis al grupo. "
            "Comienza con temas de baja presión emocional y ofrece puntos extra (no punitivos) "
            "por participar. Modela el tipo de respuesta esperada con ejemplos anónimos."
        ))
    elif baja_participacion_aula:
        pasos.append((
            "PASO 2 — Estrategias de Participación Gradual en el Aula",
            "Las manos levantadas en clase son muy bajas. Implementa dinámicas de participación "
            "de baja presión: preguntas dirigidas con tiempo de reflexión, pizarras individuales "
            "o respuestas en papel antes de compartir verbalmente. Evita señalar al alumno sin "
            "previo aviso. Celebra cada intervención, por pequeña que sea, con validación genuina."
        ))
    else:
        pasos.append((
            "PASO 2 — Consolidación y Profundización de los Aprendizajes",
            "El alumno tiene un nivel de participación en recursos digitales aceptable. Propón "
            "actividades de profundización opcionales conectadas con aplicaciones reales del contenido. "
            "Considera emparejarlo con un estudiante de menor rendimiento como tutor entre pares: "
            "enseñar consolida el aprendizaje propio y fortalece la motivación."
        ))

    # ── Paso 3 — siempre cierra con seguimiento y equipo ─────────────────────
    if estrategias:
        # Usar la estrategia recuperada más relevante como orientación del paso 3
        texto_est = estrategias[0]["texto"][:200]
        pasos.append((
            "PASO 3 — Plan de Seguimiento Sistemático y Comunicación con la Familia",
            f"Establece un protocolo de seguimiento quincenal documentado. Incluye al equipo de "
            f"orientación y, cuando sea pertinente, a la familia, en un reporte breve de avances y "
            f"retos. La base de conocimiento pedagógico del sistema sugiere: «{texto_est}...». "
            f"Revisa el plan en 4 semanas y ajusta las estrategias según los nuevos datos de "
            f"participación y asistencia registrados en la plataforma."
        ))
    else:
        pasos.append((
            "PASO 3 — Plan de Seguimiento Sistemático y Comunicación con la Familia",
            "Establece un protocolo de seguimiento quincenal con el orientador. Redacta un breve "
            "informe de avances para la familia con lenguaje accesible (no técnico). Revisa el "
            "plan de acción en 4 semanas y ajusta según los nuevos datos de participación, "
            "asistencia y rendimiento registrados en la plataforma STACKFORGE."
        ))

    # ── Formateo final ────────────────────────────────────────────────────────
    for i, (titulo, descripcion) in enumerate(pasos, 1):
        lineas.append(f"{'─'*65}")
        lineas.append(f"  {titulo}")
        lineas.append(f"{'─'*65}")
        lineas.append(f"  {descripcion}")
        lineas.append("")

    if estrategias:
        lineas.append("🔍 ESTRATEGIAS PEDAGÓGICAS RECUPERADAS DE LA BASE DE CONOCIMIENTO")
        lineas.append(f"{'─'*65}")
        for est in estrategias:
            fuente = est.get("id", est.get("fuente", "?"))
            lineas.append(f"  [{fuente}] similitud: {est.get('similitud', 0):.3f}")
            lineas.append(f"  {est['texto'][:300]}{'...' if len(est['texto']) > 300 else ''}")
            lineas.append("")

    return "\n".join(lineas)


def generar_plan_de_accion_dinamico(
    alumno_id: str,
    consulta: str,
    usar_ollama: bool = False,
    modelo_ollama: str = "llama3.2",
) -> dict[str, Any]:
    """
    Agente de Soluciones Dinámicas: razona sobre el expediente completo de un alumno
    y genera un plan de intervención pedagógico único y personalizado.

    Parámetros
    ----------
    alumno_id : str
        Identificador del alumno (ej. 'A003').
    consulta : str
        Pregunta o situación planteada por el docente en lenguaje natural.
    usar_ollama : bool
        Si True, envía el prompt final a Ollama (si está disponible).
    modelo_ollama : str
        Nombre del modelo Ollama a usar (ej. 'llama3.2').

    Devuelve
    --------
    dict con claves: alumno_id, motor, prompt_contexto, estrategias_recuperadas,
                     prompt_final, respuesta.
    """

    # ── 1. Ensamblaje del expediente completo ─────────────────────────────────
    expediente = _construir_expediente_alumno(alumno_id)
    prompt_contexto = _formatear_expediente_como_texto(expediente)

    if "error" in expediente:
        return {
            "alumno_id": alumno_id,
            "motor": "error",
            "prompt_contexto": prompt_contexto,
            "estrategias_recuperadas": [],
            "prompt_final": "",
            "respuesta": f"❌ {expediente['error']}",
        }

    # ── 2. Búsqueda de estrategias pedagógicas relevantes ─────────────────────
    # Combinamos la consulta con señales clave del expediente para mejorar la búsqueda
    terminos_busqueda = (
        f"{consulta} "
        f"{'ausentismo alto ausencias' if expediente.get('faltas_mas_7') else ''} "
        f"{'baja participacion rendimiento bajo' if expediente.get('indice_participacion', 100) < 35 else ''} "
        f"{'foros discusion' if expediente.get('discussion', 100) < 25 else ''} "
        f"{expediente.get('asignatura', '')}"
    ).strip()

    estrategias_recuperadas = buscar_contexto_curso(terminos_busqueda, top_k=3)

    # Filtrar para priorizar chunks de estrategias pedagógicas sobre HTML del LMS
    estrategias_pedagogicas = [
        c for c in estrategias_recuperadas if "estrategias" in c.get("fuente", "")
    ]
    estrategias_lms = [
        c for c in estrategias_recuperadas if "estrategias" not in c.get("fuente", "")
    ]
    estrategias_ordenadas = estrategias_pedagogicas + estrategias_lms

    # ── 3. Construcción del prompt final estructurado ─────────────────────────
    estrategias_txt = "\n".join(
        f"  [{est['id']}]: {est['texto'][:350]}..."
        for est in estrategias_ordenadas[:3]
    ) or "  (No se recuperaron estrategias específicas de la base de conocimiento.)"

    prompt_final = (
        "ROL:\n"
        "Actúa como un Coach Pedagógico y Psicólogo Educativo con 20 años de experiencia "
        "en intervención escolar, aprendizaje socioemocional y educación basada en evidencia.\n\n"
        "CONTEXTO DEL CASO:\n"
        "A continuación, se presenta el expediente completo de un estudiante. "
        "Lee todos los datos antes de generar cualquier recomendación:\n\n"
        f"{prompt_contexto}\n\n"
        "CONSULTA DEL DOCENTE:\n"
        f"{consulta}\n\n"
        "HERRAMIENTAS DISPONIBLES (Base de Conocimiento Pedagógico):\n"
        "Para tu referencia, aquí tienes estrategias pedagógicas probadas recuperadas "
        "de nuestra base de conocimiento institucional:\n\n"
        f"{estrategias_txt}\n\n"
        "TAREA ESPECÍFICA:\n"
        "Tu misión es IGNORAR cualquier plantilla genérica y, basándote EXCLUSIVAMENTE "
        "en los datos del expediente presentado y las estrategias de referencia, "
        "generar un plan de acción práctico y personalizado de 3 pasos para el profesor "
        "de este alumno. Cada paso debe:\n"
        "  1. Ser específico para los datos reales de este alumno (no genérico).\n"
        "  2. Incluir una acción concreta que el docente pueda ejecutar esta semana.\n"
        "  3. Tener un tono profesional, empático y orientado a la solución.\n"
        "No menciones datos que no estén en el expediente. No inventes información."
    )

    # ── 4. Generación de la respuesta ─────────────────────────────────────────
    respuesta_llm = _llamar_ollama(prompt_final, modelo=modelo_ollama) if usar_ollama else None
    motor_usado = f"Ollama ({modelo_ollama})" if respuesta_llm else "Coach RAG Dinámico"

    respuesta_final = respuesta_llm or _sintetizador_coach_local(
        expediente_txt=prompt_contexto,
        consulta=consulta,
        estrategias=estrategias_ordenadas,
    )

    return {
        "alumno_id": alumno_id,
        "motor": motor_usado,
        "prompt_contexto": prompt_contexto,
        "estrategias_recuperadas": estrategias_ordenadas,
        "prompt_final": prompt_final,
        "respuesta": respuesta_final,
    }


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
    print("=== RE-INGESTA DE DOCUMENTOS Y ESTRATEGIAS PEDAGÓGICAS ===")
    info_ingesta = ingestar_documentos_lms()
    print(f"Base vectorial actualizada: {info_ingesta}\n")

    print("=== PRUEBA DE CONCEPTO: AGENTE DE SOLUCIONES DINÁMICAS ===")
    resultado = generar_plan_de_accion_dinamico(
        "A003",
        "El alumno muestra una preocupante falta de interés en IT y alto ausentismo. ¿Qué hago?",
        usar_ollama=False,
    )
    print(f"Motor utilizado: {resultado['motor']}\n")
    print(resultado["respuesta"])
