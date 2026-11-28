"""
Genera el documento PDF de descripción técnica de STACKFORGE.
Uso: python reports/generar_doc_stackforge.py
Salida: reports/STACKFORGE_Documentacion_Tecnica.pdf
"""

from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak, KeepTogether,
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import datetime

# ── Rutas ──────────────────────────────────────────────────────────────────────
RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "reports" / "STACKFORGE_Documentacion_Tecnica.pdf"

# ── Paleta de colores ──────────────────────────────────────────────────────────
AZUL_CORP   = colors.HexColor("#1D4ED8")   # azul corporativo
AZUL_CLARO  = colors.HexColor("#EFF6FF")   # fondo sección
AZUL_MED    = colors.HexColor("#BFDBFE")   # bordes tabla
GRIS_TEXTO  = colors.HexColor("#374151")
GRIS_CLARO  = colors.HexColor("#F9FAFB")
VERDE       = colors.HexColor("#16A34A")
NARANJA     = colors.HexColor("#EA580C")
ROJO        = colors.HexColor("#DC2626")
BLANCO      = colors.white

# ── Estilos ────────────────────────────────────────────────────────────────────
estilos = getSampleStyleSheet()

TITULO1 = ParagraphStyle("titulo1",
    fontSize=22, leading=28, textColor=AZUL_CORP,
    fontName="Helvetica-Bold", spaceAfter=6, alignment=TA_LEFT)

TITULO2 = ParagraphStyle("titulo2",
    fontSize=14, leading=18, textColor=AZUL_CORP,
    fontName="Helvetica-Bold", spaceBefore=14, spaceAfter=4)

TITULO3 = ParagraphStyle("titulo3",
    fontSize=11, leading=14, textColor=GRIS_TEXTO,
    fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=3)

CUERPO = ParagraphStyle("cuerpo",
    fontSize=9.5, leading=14, textColor=GRIS_TEXTO,
    fontName="Helvetica", spaceAfter=4, alignment=TA_JUSTIFY)

BULLET = ParagraphStyle("bullet",
    fontSize=9.5, leading=14, textColor=GRIS_TEXTO,
    fontName="Helvetica", leftIndent=14, spaceAfter=2,
    bulletIndent=4, bulletFontSize=9.5)

CODIGO = ParagraphStyle("codigo",
    fontSize=8.5, leading=13, textColor=colors.HexColor("#1e1e1e"),
    fontName="Courier", leftIndent=10, backColor=colors.HexColor("#F3F4F6"),
    spaceAfter=4, spaceBefore=4)

CAPTION = ParagraphStyle("caption",
    fontSize=8, leading=11, textColor=colors.HexColor("#6B7280"),
    fontName="Helvetica-Oblique", alignment=TA_CENTER, spaceAfter=8)

BADGE_VERDE  = ParagraphStyle("badge_verde",  fontSize=8.5, leading=12,
    textColor=BLANCO, fontName="Helvetica-Bold", alignment=TA_CENTER)
BADGE_AZUL   = ParagraphStyle("badge_azul",   fontSize=8.5, leading=12,
    textColor=BLANCO, fontName="Helvetica-Bold", alignment=TA_CENTER)
BADGE_NARANJA = ParagraphStyle("badge_naranja", fontSize=8.5, leading=12,
    textColor=BLANCO, fontName="Helvetica-Bold", alignment=TA_CENTER)

# ── Helper: tabla con estilo corporativo ────────────────────────────────────────
def tabla_corp(datos, anchos, cabecera=True, col_color=None):
    t = Table(datos, colWidths=anchos, repeatRows=1 if cabecera else 0)
    base_style = [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL_CORP),
        ("TEXTCOLOR",  (0, 0), (-1, 0), BLANCO),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        ("TOPPADDING",    (0, 0), (-1, 0), 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [GRIS_CLARO, BLANCO]),
        ("FONTNAME",   (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE",   (0, 1), (-1, -1), 8.5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        ("TOPPADDING",    (0, 1), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.4, AZUL_MED),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]
    if col_color:
        for fila_idx, color in col_color:
            base_style.append(("BACKGROUND", (0, fila_idx), (-1, fila_idx), color))
    t.setStyle(TableStyle(base_style))
    return t

def hr(color=AZUL_CORP, espesor=0.6):
    return HRFlowable(width="100%", thickness=espesor, color=color, spaceAfter=6, spaceBefore=4)

def seccion(titulo):
    """Encabezado de sección con barra azul."""
    return [hr(), Paragraph(titulo, TITULO2), Spacer(1, 2)]

def sub(titulo):
    return Paragraph(titulo, TITULO3)

def p(texto):
    return Paragraph(texto, CUERPO)

def b(texto, icono="●"):
    return Paragraph(f"{icono}  {texto}", BULLET)

def cod(texto):
    return Paragraph(texto, CODIGO)

# ── Encabezado / pie de página ─────────────────────────────────────────────────
def _encabezado_pie(canvas, doc):
    canvas.saveState()
    w, h = A4
    # Franja superior
    canvas.setFillColor(AZUL_CORP)
    canvas.rect(0, h - 1.1*cm, w, 1.1*cm, fill=1, stroke=0)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.setFillColor(BLANCO)
    canvas.drawString(1.5*cm, h - 0.72*cm, "STACKFORGE — Plataforma de Analítica Educativa con IA")
    canvas.drawRightString(w - 1.5*cm, h - 0.72*cm, "Documentación Técnica")

    # Franja inferior
    canvas.setFillColor(AZUL_CORP)
    canvas.rect(0, 0, w, 0.8*cm, fill=1, stroke=0)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(BLANCO)
    fecha = datetime.date.today().strftime("%d/%m/%Y")
    canvas.drawString(1.5*cm, 0.26*cm, f"Generado: {fecha}  |  Versión 2.0")
    canvas.drawRightString(w - 1.5*cm, 0.26*cm, f"Página {doc.page}")
    canvas.restoreState()

# ══════════════════════════════════════════════════════════════════════════════
# CONTENIDO
# ══════════════════════════════════════════════════════════════════════════════
story = []

# ── PORTADA ────────────────────────────────────────────────────────────────────
story.append(Spacer(1, 2.5*cm))
story.append(Paragraph("STACKFORGE", ParagraphStyle("portada_titulo",
    fontSize=38, leading=44, textColor=AZUL_CORP, fontName="Helvetica-Bold",
    alignment=TA_CENTER)))
story.append(Spacer(1, 0.3*cm))
story.append(Paragraph("Plataforma de Analítica Educativa con Inteligencia Artificial",
    ParagraphStyle("portada_sub",
    fontSize=16, leading=22, textColor=GRIS_TEXTO, fontName="Helvetica",
    alignment=TA_CENTER)))
story.append(Spacer(1, 0.6*cm))
story.append(HRFlowable(width="60%", thickness=2, color=AZUL_CORP,
    hAlign="CENTER", spaceAfter=0.6*cm))
story.append(Paragraph("Documentación Técnica Completa",
    ParagraphStyle("portada_doc",
    fontSize=12, leading=16, textColor=colors.HexColor("#6B7280"),
    fontName="Helvetica-Oblique", alignment=TA_CENTER)))
story.append(Spacer(1, 2.5*cm))

# Tabla de portada con metadata
meta = [
    ["Campo", "Detalle"],
    ["Versión del sistema", "2.0.0"],
    ["Fecha de documento", datetime.date.today().strftime("%d de %B de %Y")],
    ["Stack principal", "Python 3.13 · FastAPI · SQLite · TF-IDF RAG"],
    ["Interfaz", "HTML5 · Tailwind CSS v4 · SPA sin framework"],
    ["Base de datos destino", "SQLite (desarrollo) · PostgreSQL (producción)"],
    ["Número de alumnos en dataset", "480 registros (xAPI-Edu-Data)"],
]
story.append(tabla_corp(meta, [5*cm, 10*cm]))
story.append(Spacer(1, 1*cm))
story.append(Paragraph(
    "Este documento describe la arquitectura, módulos, flujos de datos y funcionalidades "
    "de la plataforma STACKFORGE, construida para apoyar la gestión académica "
    "con análisis de riesgo temprano, inteligencia artificial pedagógica y reportes automáticos.",
    ParagraphStyle("portada_desc",
    fontSize=10, leading=15, textColor=GRIS_TEXTO, fontName="Helvetica",
    alignment=TA_JUSTIFY, leftIndent=1*cm, rightIndent=1*cm)))

story.append(PageBreak())

# ── 1. DESCRIPCIÓN GENERAL ─────────────────────────────────────────────────────
story += seccion("1. ¿Qué es STACKFORGE?")
story.append(p(
    "STACKFORGE es un sistema integral de seguimiento y alertas tempranas para estudiantes, "
    "diseñado para instituciones educativas de nivel secundario y universitario. "
    "Combina análisis estadístico, inteligencia artificial basada en recuperación aumentada "
    "(RAG) y un portal web interactivo para docentes y alumnos."))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Problemática que resuelve"))
story.append(p(
    "Los docentes carecen de herramientas inmediatas para identificar qué alumnos están "
    "en riesgo académico, cuáles asignaturas presentan mayor rezago y cómo personalizar "
    "las intervenciones pedagógicas. STACKFORGE centraliza estos datos y los transforma "
    "en alertas accionables, reportes en PDF y planes de intervención generados por IA."))

story.append(Spacer(1, 0.3*cm))
story.append(sub("Tres perfiles de usuario"))
filas_perfiles = [
    ["Perfil", "Acceso", "Funciones principales"],
    ["👨‍🏫 Docente", "Dashboard Docente", "Alertas de riesgo · Ranking de asignaturas · PDF · Simulador IA"],
    ["🎓 Estudiante", "Portal Alumno (ej. A042)", "Velocímetro SVG · Alertas · Lectura con micro-cuestionario"],
    ["🤖 Sistema IA", "Motor RAG (backend)", "Clasifica estados · Genera planes de intervención pedagógica"],
]
story.append(tabla_corp(filas_perfiles, [3.5*cm, 4.5*cm, 9*cm]))
story.append(Spacer(1, 0.4*cm))

# ── 2. ARQUITECTURA ────────────────────────────────────────────────────────────
story += seccion("2. Arquitectura del Sistema")
story.append(p(
    "La plataforma sigue una arquitectura cliente-servidor de tres capas: "
    "datos persistentes, lógica de negocio (backend Python) y presentación (frontend SPA)."))
story.append(Spacer(1, 0.2*cm))

story.append(sub("Diagrama de capas (descripción)"))
capas = [
    ["Capa", "Tecnología", "Puerto / Ruta", "Descripción"],
    ["Frontend SPA", "HTML5 · Tailwind CSS v4", "http://localhost:3000", "Una sola página con 3 vistas: Docente, Alumno, Lectura"],
    ["Backend API", "Python 3.13 · FastAPI · Uvicorn", "http://localhost:8000", "API REST con CORS; sirve estáticos de frontend/"],
    ["Motor RAG", "NumPy TF-IDF + Ollama (opcional)", "Proceso interno", "Indexa LMS, recupera chunks y sintetiza planes pedagógicos"],
    ["Base de datos", "SQLite 3 → PostgreSQL", "data/plataforma_educativa.db", "Alumnos, intentos de lectura, estado de recursos"],
    ["Datos analíticos", "CSV xAPI-Edu-Data (480 alumnos)", "data/xAPI-Edu-Data_enriched.csv", "Métricas de participación, Topic, GradeID, alertas"],
    ["Orquestador", "Python run.py", "Proceso raíz", "Lanza ambos servidores y abre el navegador automáticamente"],
]
story.append(tabla_corp(capas, [3*cm, 4*cm, 4.5*cm, 5.5*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Flujo de arranque (run.py)"))
pasos_arranque = [
    "① Verifica que existan las carpetas data/, backend/, frontend/, reports/",
    "② Detecta si data/plataforma_educativa.db existe; si no, ejecuta backend/inicializar_db.py automáticamente",
    "③ Lanza FastAPI (backend/servidor_api.py) en hilo de fondo en el puerto 8000",
    "④ Lanza http.server en la carpeta frontend/ en el puerto 3000",
    "⑤ Abre http://localhost:3000 en el navegador del sistema",
    "⑥ Captura Ctrl+C y detiene ambos servidores limpiamente (watchdog opcional activo)",
]
for paso in pasos_arranque:
    story.append(b(paso, "→"))
story.append(Spacer(1, 0.3*cm))

# ── 3. ESTRUCTURA DE ARCHIVOS ──────────────────────────────────────────────────
story += seccion("3. Estructura de Archivos del Proyecto")
archivos = [
    ["Archivo / Carpeta", "Tamaño", "Propósito"],
    ["run.py", "10.5 KB", "Launcher DevOps: inicia servidores y abre navegador"],
    ["requirements.txt", "0.1 KB", "Dependencias Python del proyecto"],
    ["backend/servidor_api.py", "7.6 KB", "API FastAPI: 4 endpoints REST + modelos Pydantic"],
    ["backend/analisis_academico.py", "4.6 KB", "Rankings, avance individual y clasificación de estado"],
    ["backend/asistente_rag.py", "14.8 KB", "Motor RAG TF-IDF: ingesta, indexado y síntesis pedagógica"],
    ["backend/inicializar_db.py", "6.5 KB", "Crea y puebla la base de datos (SQLite o PostgreSQL)"],
    ["backend/sistema_alertas.py", "3.3 KB", "Evalúa alertas académicas por alumno"],
    ["backend/validar_indice.py", "4.4 KB", "ANOVA / Eta² + genera grafico_validacion.png"],
    ["backend/generar_pdf_reporte.py", "7.5 KB", "ReportLab → PDF de alertas para el docente"],
    ["backend/migrar_a_postgres.py", "10.6 KB", "Script de migración SQLite → PostgreSQL"],
    ["backend/db_config.py", "1.6 KB", "Configuración centralizada de conexión a PostgreSQL (.env)"],
    ["data/xAPI-Edu-Data_enriched.csv", "43.2 KB", "Dataset de 480 alumnos con métricas de participación"],
    ["data/plataforma_educativa.db", "56 KB", "Base SQLite: alumnos, intentos_lectura, estado_recursos"],
    ["data/vector_store_lms.json", "16 KB", "Base vectorial TF-IDF del contenido LMS (chunks)"],
    ["frontend/index.html", "56.2 KB", "SPA unificada con 4 pestañas Docente + Portal Alumno + Lectura"],
    ["frontend/styles.css", "22.6 KB", "Tailwind CSS compilado (producción)"],
    ["frontend/styles_v2.css", "28.9 KB", "STACKFORGE Design System v2 (variables CSS, sf-* clases)"],
    ["reports/Reporte_Alertas_Docente.pdf", "11.1 KB", "Reporte PDF generado con ReportLab"],
    ["reports/grafico_validacion.png", "86 KB", "Boxplot ANOVA de validación del índice de participación"],
]
story.append(tabla_corp(archivos, [6*cm, 2*cm, 9*cm]))
story.append(PageBreak())

# ── 4. MÓDULOS BACKEND ─────────────────────────────────────────────────────────
story += seccion("4. Módulos Backend (Python)")

# 4.1 servidor_api.py
story.append(sub("4.1  servidor_api.py — API REST (FastAPI)"))
story.append(p(
    "Es el núcleo de comunicación del sistema. Define la aplicación FastAPI con CORS habilitado "
    "para permitir peticiones desde el frontend en el puerto 3000. Monta las carpetas "
    "frontend/, reports/ y data/ como archivos estáticos accesibles vía HTTP."))
story.append(Spacer(1, 0.2*cm))
endpoints = [
    ["Método", "Ruta", "Descripción", "Respuesta"],
    ["GET", "/alumnos/riesgo", "Lista alumnos con participación < 25%",
     "{ total, alumnos[] } con StageID, Topic, indice_participacion"],
    ["GET", "/reporte/temas", "Ranking de asignaturas críticas",
     "{ total_temas, temas[] } ordenado de menor a mayor participación"],
    ["POST", "/lectura/registrar_intento", "Valida respuesta micro-cuestionario",
     "{ correcto, habilitar_marcar_leido, numero_intento }"],
    ["POST", "/simulador/generar_plan", "Clasifica estado y genera plan de intervención IA",
     "{ estado, indice, ficha, plan_intervencion, chunks }"],
]
story.append(tabla_corp(endpoints, [1.6*cm, 4.8*cm, 5.5*cm, 5.1*cm]))
story.append(Spacer(1, 0.3*cm))

# 4.2 analisis_academico.py
story.append(sub("4.2  analisis_academico.py — Análisis y Clasificación"))
story.append(p(
    "Contiene las funciones matemáticas centrales del sistema. Opera directamente sobre "
    "el CSV enriquecido y la base de datos para derivar métricas de participación."))
story.append(Spacer(1, 0.2*cm))
funciones_ana = [
    ["Función", "Descripción"],
    ["calcular_temas_a_repasar(csv)", "Agrupa alumnos por Topic y calcula el índice_participacion promedio. Devuelve DataFrame ordenado."],
    ["obtener_avance_alumno(alumno_id)", "Retorna el perfil completo de un alumno: notas, participación, alertas y temas pendientes."],
    ["calcular_indice_participacion(datos)", "Promedia raisedhands + VisITedResources + AnnouncementsView + Discussion (escala 0–100)."],
    ["clasificar_estado_alumno(datos)", "Clasifica en 'Crítico', 'Preventivo', 'Estable' u 'Óptimo' según umbrales de índice y ausencias."],
]
story.append(tabla_corp(funciones_ana, [5.5*cm, 11.5*cm]))
story.append(Spacer(1, 0.2*cm))
story.append(p("Lógica de clasificación de estados:"))
story.append(cod("Crítico    → índice < 25  ó  (índice < 40 Y ausencias > 7 días)"))
story.append(cod("Preventivo → índice < 45  ó  ausencias > 7 días"))
story.append(cod("Óptimo     → índice >= 70"))
story.append(cod("Estable    → cualquier otro caso"))
story.append(Spacer(1, 0.3*cm))

# 4.3 asistente_rag.py
story.append(sub("4.3  asistente_rag.py — Motor de Inteligencia Artificial (RAG)"))
story.append(p(
    "Implementa un pipeline completo de Retrieval-Augmented Generation (RAG) usando "
    "exclusivamente librerías estándar de Python + NumPy, sin dependencias de API externas "
    "ni cuotas. Ollama es soportado como capa LLM opcional."))
story.append(Spacer(1, 0.2*cm))

fases_rag = [
    ["Fase", "Función", "Descripción técnica"],
    ["① Ingesta", "ingestar_documentos_lms()", "Lee archivos HTML del LMS, extrae texto de etiquetas <article>, segmenta en chunks de ~400 tokens con solapamiento de 40 tokens."],
    ["② Indexado", "_vectorizar_corpus()", "Construye matriz TF-IDF sobre el corpus de chunks. Serializa el índice vectorial en data/vector_store_lms.json."],
    ["③ Recuperación", "_recuperar_chunks(pregunta, k)", "Tokeniza la pregunta, proyecta en el espacio TF-IDF y calcula similitud coseno. Devuelve los k chunks más relevantes."],
    ["④ Síntesis", "_sintetizar_respuesta(ficha, chunks)", "Detecta patrones en la ficha analítica (inasistencias, recursos visitados, discusión) y construye un plan pedagógico estructurado en 3 secciones."],
    ["⑤ Consulta", "consultar_asistente_rag(pregunta, ficha_externa)", "Orquesta todo el pipeline. Acepta ficha_externa del Simulador (sin necesidad de alumno_id real en la DB)."],
    ["⑥ Fallback LLM", "— Ollama (opcional) —", "Si Ollama está instalado y activo en localhost:11434, el sistema usa el LLM local para enriquecer la síntesis pedagógica."],
]
story.append(tabla_corp(fases_rag, [1.5*cm, 4.5*cm, 11*cm]))
story.append(Spacer(1, 0.3*cm))

# 4.4 sistema_alertas.py
story.append(sub("4.4  sistema_alertas.py — Motor de Alertas"))
story.append(p(
    "Evalúa cada alumno del CSV y determina si está en alerta académica. "
    "Una alerta se activa cuando el alumno tiene más de 7 días de ausencia (StudentAbsenceDays = 'Above-7') "
    "o cuando su índice de participación calculado cae por debajo del umbral del 25%. "
    "Las alertas se clasifican en tres niveles de severidad: "
    "<b>Crítico (rojo)</b>, <b>Preventivo (naranja)</b> y <b>Normal (verde)</b>."))
story.append(Spacer(1, 0.3*cm))

# 4.5 validar_indice.py
story.append(sub("4.5  validar_indice.py — Validación Estadística"))
story.append(p(
    "Realiza análisis estadístico formal sobre el índice de participación para validar "
    "su poder discriminante. Ejecuta un ANOVA de un factor entre los grupos de rendimiento "
    "del CSV (Class: L, M, H). Calcula el Eta² (tamaño del efecto) para medir qué proporción "
    "de la varianza del rendimiento final explica el índice de participación. "
    "Genera reports/grafico_validacion.png (boxplot) como evidencia visual."))
story.append(Spacer(1, 0.3*cm))

# 4.6 generar_pdf_reporte.py
story.append(sub("4.6  generar_pdf_reporte.py — Reporte PDF Institucional"))
story.append(p(
    "Usa ReportLab para generar reports/Reporte_Alertas_Docente.pdf: un documento "
    "formal con portada, tabla de alumnos en riesgo, ranking de asignaturas críticas, "
    "gráfico de validación estadística y pie de página con fecha. Puede ser descargado "
    "directamente desde el botón del Dashboard del Docente."))

story.append(PageBreak())

# ── 5. FRONTEND ────────────────────────────────────────────────────────────────
story += seccion("5. Frontend — SPA Unificada (index.html)")
story.append(p(
    "El frontend es una Single Page Application (SPA) construida en HTML5 puro, sin "
    "frameworks JavaScript. Usa Tailwind CSS v4 (compilado localmente por CLI) y el "
    "sistema de diseño propio STACKFORGE v2 (styles_v2.css) con variables CSS para "
    "colores, tipografía y componentes sf-* reutilizables."))
story.append(Spacer(1, 0.3*cm))

vistas = [
    ["Vista / Panel", "Pestaña", "Componentes principales"],
    ["Dashboard Docente — Alertas", "Tab 1", "Tarjetas de alumno en riesgo con badge de estado (rojo/naranja/verde) · Contador total"],
    ["Dashboard Docente — Asignaturas", "Tab 2", "Tabla de ranking de Topics con índice promedio y barra de progreso"],
    ["Dashboard Docente — Validación", "Tab 3", "Boxplot ANOVA embebido · Métricas F-stat y Eta² · Botón descarga PDF"],
    ["Simulador de Intervención", "Tab 4", "Formulario 5 campos · 3 presets (Crítico/Preventivo/Óptimo) · Plan RAG con banner de color"],
    ["Portal del Estudiante", "Panel separado", "Velocímetro SVG animado · Alertas personales · Roadmap de lecturas"],
    ["Recurso de Lectura LMS", "Modal en Alumno", "Texto educativo · Micro-cuestionario de opción múltiple · Botón 'Marcar como leído'"],
]
story.append(tabla_corp(vistas, [4.5*cm, 2.5*cm, 10*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Comunicación con la API"))
story.append(p(
    "El frontend llama a la API usando fetch() nativo con await/async. "
    "La constante API_BASE = 'http://127.0.0.1:8000' centraliza el host del backend. "
    "Para el Simulador de Intervención, si la API no responde, el JS ejecuta un "
    "fallback local que espeja la misma lógica de clasificación del backend."))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Velocímetro SVG del Estudiante"))
story.append(p(
    "El Gauge SVG (viewBox 260×160, radio 100 px) muestra el índice de participación "
    "del alumno seleccionado y lo compara con el promedio del grupo. Dos arcos "
    "semicirculares representan el valor del alumno (azul corporativo) y el promedio "
    "(gris claro). La aguja rota animadamente al cargar, apuntando al percentil "
    "del alumno. Leyendas de colores (Crítico / Preventivo / Óptimo) anclan "
    "visualmente los umbrales de riesgo."))

story.append(Spacer(1, 0.3*cm))
story.append(sub("Design System STACKFORGE v2"))
clases_ds = [
    ["Clase CSS (sf-*)", "Uso"],
    ["sf-card", "Tarjeta con sombra, borde redondeado y padding estándar"],
    ["sf-btn / sf-btn-primary", "Botón base y variante azul corporativo"],
    ["sf-alert / sf-alert-red/amber/green", "Banner de estado con icono y color semántico"],
    ["sf-badge / sf-badge-riesgo", "Etiqueta pequeña de clasificación de estado"],
    ["sf-tab / sf-tab.active", "Pestaña de navegación con indicador activo"],
    ["sf-gauge-wrap", "Contenedor responsivo del velocímetro SVG"],
    ["sf-progress", "Barra de progreso horizontal con color semántico"],
]
story.append(tabla_corp(clases_ds, [5.5*cm, 11.5*cm]))

story.append(PageBreak())

# ── 6. DATOS ───────────────────────────────────────────────────────────────────
story += seccion("6. Datos y Base de Conocimiento")

story.append(sub("6.1  Dataset CSV — xAPI-Edu-Data_enriched.csv"))
story.append(p(
    "El CSV contiene 480 registros de estudiantes con 19 variables originales del estándar "
    "xAPI (Experience API) enriquecidas con columnas derivadas calculadas por "
    "backend/procesar_dataset.py:"))
story.append(Spacer(1, 0.2*cm))
cols_csv = [
    ["Columna", "Tipo", "Descripción"],
    ["alumno_id", "str", "Identificador único generado (ej. A001–A480)"],
    ["raisedhands", "int (0-100)", "Veces que el alumno levantó la mano en clase"],
    ["VisITedResources", "int (0-100)", "Número de recursos del LMS visitados"],
    ["AnnouncementsView", "int (0-100)", "Anuncios del curso leídos"],
    ["Discussion", "int (0-100)", "Participaciones en foros de discusión"],
    ["StudentAbsenceDays", "str", "'Under-7' o 'Above-7' días de ausencia"],
    ["Topic", "str", "Asignatura: IT, Math, Arabic, Science, English, etc."],
    ["StageID", "str", "Nivel educativo: lowerlevel, MiddleSchool, HighSchool"],
    ["GradeID", "str", "Grado: G-02 a G-12"],
    ["Class", "str", "Rendimiento final: L (bajo), M (medio), H (alto)"],
    ["indice_participacion", "float (0-100)", "Promedio de los 4 indicadores de participación (derivado)"],
    ["faltas_mas_7", "int (0/1)", "1 si StudentAbsenceDays = 'Above-7' (derivado)"],
]
story.append(tabla_corp(cols_csv, [4.5*cm, 3*cm, 9.5*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("6.2  Base de datos SQLite — plataforma_educativa.db"))
story.append(p("La base de datos relacional almacena el historial operativo en tiempo real:"))
tablas_db = [
    ["Tabla", "Columnas clave", "Propósito"],
    ["alumnos", "alumno_id, StageID, GradeID, Topic", "Catálogo de alumnos sincronizado con el CSV"],
    ["intentos_lectura", "alumno_id, tema, respuesta_correcta, timestamp, numero_intento", "Historial de cada intento del micro-cuestionario"],
    ["estado_recursos", "alumno_id, tema, marcado_leido, fecha_marcado", "Rastrea qué lecturas ha completado cada alumno"],
]
story.append(tabla_corp(tablas_db, [3.5*cm, 6*cm, 7.5*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("6.3  Base Vectorial RAG — vector_store_lms.json"))
story.append(p(
    "El motor RAG indexa el contenido textual de los recursos del LMS (recurso_lectura.html, "
    "index.html) usando TF-IDF puro con NumPy. El índice vectorial se persiste en "
    "data/vector_store_lms.json con 6+ chunks de ~400 tokens cada uno. "
    "Al recibir una pregunta, el sistema calcula similitud coseno y devuelve "
    "los 3 chunks más relevantes para fundamentar el plan pedagógico."))

story.append(PageBreak())

# ── 7. SIMULADOR DE INTERVENCIÓN ───────────────────────────────────────────────
story += seccion("7. Simulador de Intervención Temprana (IA)")
story.append(p(
    "El Simulador es la funcionalidad de IA más avanzada de STACKFORGE. Permite a un docente "
    "ingresar los indicadores hipotéticos de cualquier alumno (incluso sin datos históricos) "
    "y recibir en segundos un plan de intervención pedagógica generado automáticamente por el motor RAG."))
story.append(Spacer(1, 0.2*cm))

story.append(sub("Flujo completo de una consulta al Simulador"))
pasos_sim = [
    ["Paso", "Responsable", "Acción"],
    ["1", "Docente (Frontend)", "Rellena el formulario con 5 indicadores: raisedhands, VisITedResources, AnnouncementsView, Discussion, StudentAbsenceDays"],
    ["2", "Frontend JS", "fetch POST a /simulador/generar_plan con JSON del formulario"],
    ["3", "servidor_api.py", "Valida el payload con el modelo Pydantic SimuladorIntervencionRequest"],
    ["4", "analisis_academico.py", "calcular_indice_participacion() → promedia los 4 campos numéricos"],
    ["5", "analisis_academico.py", "clasificar_estado_alumno() → asigna Crítico/Preventivo/Estable/Óptimo"],
    ["6", "servidor_api.py", "Construye la ficha_analitica (texto estructurado con todos los indicadores)"],
    ["7", "asistente_rag.py", "consultar_asistente_rag(ficha_externa=ficha_analitica) → recupera chunks + sintetiza plan"],
    ["8", "Frontend JS", "Muestra banner de color (rojo/naranja/azul/verde), plan como lista y texto completo RAG"],
]
story.append(tabla_corp(pasos_sim, [1*cm, 4.5*cm, 11.5*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Ejemplo de respuesta JSON del Simulador"))
story.append(cod('{ "estado": "Crítico",'))
story.append(cod('  "indice_participacion": 7.25,'))
story.append(cod('  "indicadores": { "raisedhands": 8, "VisITedResources": 5, ... },'))
story.append(cod('  "motor": "Sintetizador RAG Local",'))
story.append(cod('  "plan_intervencion": "=== RESPUESTA DEL ASISTENTE PEDAGÓGICO (RAG) ==='))
story.append(cod('    [1. Diagnóstico] ... [2. Plan de Intervención] ... [3. Fundamento]",'))
story.append(cod('  "chunks_recuperados": [ { "id": "recurso_lectura.html#chunk-1", "similitud": 0.21 } ]'))
story.append(cod('}'))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Tabla de clasificación de estados"))
estados_tabla = [
    ["Estado", "Color en UI", "Condición lógica"],
    ["Crítico", "🔴 Rojo", "índice < 25  ó  (índice < 40 Y ausencias > 7 días)"],
    ["Preventivo", "🟠 Naranja", "índice < 45  ó  ausencias > 7 días"],
    ["Estable", "🔵 Azul", "índice entre 45 y 69 con asistencia normal"],
    ["Óptimo", "🟢 Verde", "índice >= 70 con asistencia normal"],
]
story.append(tabla_corp(estados_tabla, [2.5*cm, 2.5*cm, 12*cm]))

story.append(PageBreak())

# ── 8. TECNOLOGÍAS ─────────────────────────────────────────────────────────────
story += seccion("8. Stack Tecnológico")

tech_stack = [
    ["Capa", "Tecnología", "Versión", "Rol en el sistema"],
    ["Lenguaje", "Python", "3.13", "Backend, scripts, motor RAG, generación de PDF"],
    ["API Framework", "FastAPI + Uvicorn", "0.115 / 0.34", "Servidor HTTP asíncrono con documentación automática (OpenAPI)"],
    ["Base de datos", "SQLite 3", "Built-in", "Almacenamiento local de intentos y estado de recursos"],
    ["BD Producción", "PostgreSQL + psycopg2", "17 / 2.9", "Base relacional destino para escala (migración incluida)"],
    ["Análisis datos", "Pandas", "2.x", "Lectura y manipulación del CSV de 480 alumnos"],
    ["Estadística", "SciPy", "1.x", "ANOVA, Eta², validación del índice de participación"],
    ["Visualización", "Matplotlib + Seaborn", "3.x", "Generación del boxplot de validación (PNG)"],
    ["PDF", "ReportLab", "4.x", "Reporte institucional descargable"],
    ["IA / RAG", "NumPy TF-IDF", "2.x", "Vectorización, similitud coseno, recuperación de chunks"],
    ["LLM (opcional)", "Ollama", "Local", "Mejora la síntesis pedagógica si está instalado"],
    ["Frontend", "HTML5 + Tailwind CSS v4", "v4.3.5", "SPA sin framework; CSS compilado localmente"],
    ["Gestión CSS", "Tailwind CLI + npm", "npm 10", "Compilación de utility classes desde input.css"],
    ["Orquestación", "subprocess + threading", "stdlib", "Gestión de procesos hijo sin dependencias externas"],
    ["Vigilancia", "watchdog", "6.x", "Recarga automática al modificar archivos (opcional)"],
    ["Config secrets", "python-dotenv", "1.x", "Variables de entorno desde .env para credenciales DB"],
    ["HTTP test", "httpx", "0.29", "TestClient de FastAPI para pruebas de integración"],
]
story.append(tabla_corp(tech_stack, [3*cm, 3.5*cm, 2*cm, 8.5*cm]))
story.append(PageBreak())

# ── 9. CONFIGURACIÓN Y DESPLIEGUE ──────────────────────────────────────────────
story += seccion("9. Configuración y Despliegue")

story.append(sub("9.1  Instalación rápida"))
story.append(cod("# 1. Clonar o ubicarse en el directorio del proyecto"))
story.append(cod("cd C:\\Users\\TAQUIRI\\Documents\\STACKFORGE"))
story.append(Spacer(1, 0.1*cm))
story.append(cod("# 2. Instalar dependencias Python"))
story.append(cod("C:/Users/TAQUIRI/AppData/Local/Programs/Python/Python313/python.exe -m pip install -r requirements.txt"))
story.append(Spacer(1, 0.1*cm))
story.append(cod("# 3. (Opcional) Reconstruir CSS si se modificó el HTML"))
story.append(cod("npm install ; npm run build:css"))
story.append(Spacer(1, 0.1*cm))
story.append(cod("# 4. Lanzar el sistema completo"))
story.append(cod("C:/Users/TAQUIRI/AppData/Local/Programs/Python/Python313/python.exe run.py"))
story.append(Spacer(1, 0.3*cm))

story.append(sub("9.2  Variables de entorno (.env)"))
story.append(p(
    "Para activar PostgreSQL como base de datos de producción, crea el archivo .env "
    "en la raíz del proyecto basándote en .env.example:"))
story.append(cod("DB_HOST=localhost"))
story.append(cod("DB_PORT=5432"))
story.append(cod("DB_NAME=stackforge_edu"))
story.append(cod("DB_USER=postgres"))
story.append(cod("DB_PASSWORD=tu_clave_segura"))
story.append(Spacer(1, 0.2*cm))
story.append(p(
    "Si el archivo .env no existe o PostgreSQL no está disponible, el sistema "
    "cae automáticamente al modo SQLite (modo desarrollo, sin configuración adicional)."))
story.append(Spacer(1, 0.3*cm))

story.append(sub("9.3  Migración a PostgreSQL"))
story.append(p(
    "Una vez configurado el .env, ejecuta el script de migración para transferir "
    "todos los datos de SQLite a PostgreSQL:"))
story.append(cod("C:/Users/TAQUIRI/AppData/Local/Programs/Python/Python313/python.exe backend/migrar_a_postgres.py"))
story.append(Spacer(1, 0.3*cm))

story.append(sub("9.4  Re-indexar el motor RAG"))
story.append(p(
    "Si se agrega nuevo contenido al LMS (archivos HTML en frontend/), "
    "re-ejecuta la ingesta para actualizar la base vectorial:"))
story.append(cod("C:/Users/TAQUIRI/AppData/Local/Programs/Python/Python313/python.exe backend/asistente_rag.py"))
story.append(Spacer(1, 0.3*cm))

story.append(sub("9.5  Endpoints disponibles en modo desarrollo"))
story.append(b("Frontend SPA:  http://localhost:3000"))
story.append(b("API REST:      http://localhost:8000"))
story.append(b("Documentación API (Swagger): http://localhost:8000/docs"))
story.append(b("Documentación API (ReDoc):   http://localhost:8000/redoc"))
story.append(Spacer(1, 0.3*cm))

# ── 10. PRUEBAS ────────────────────────────────────────────────────────────────
story += seccion("10. Pruebas de Verificación")
story.append(p(
    "El proyecto incluye comandos de verificación integrados para validar "
    "sintaxis, lógica y comportamiento de los endpoints sin necesidad de "
    "servidores externos:"))
story.append(Spacer(1, 0.2*cm))

pruebas = [
    ["Prueba", "Comando", "Resultado esperado"],
    ["Sintaxis Python", "python -m py_compile backend/*.py", "Sin salida = sin errores"],
    ["Funciones de clasificación", "python -c 'from analisis_academico import clasificar_estado_alumno; ...'", "Crítico/Preventivo/Estable/Óptimo"],
    ["Endpoint Simulador", "FastAPI TestClient con httpx", "HTTP 200, JSON con estado e índice"],
    ["Ingesta RAG", "python backend/asistente_rag.py", "RAG_CHUNKS: 6 (o más)"],
    ["API en vivo", "curl http://localhost:8000/alumnos/riesgo", "JSON con alumnos en riesgo del CSV"],
]
story.append(tabla_corp(pruebas, [3.5*cm, 6*cm, 7.5*cm]))
story.append(Spacer(1, 0.3*cm))

story.append(sub("Resultados de la última verificación (28/11/2026)"))
resultados = [
    ["Verificación", "Estado", "Detalle"],
    ["py_compile de los 3 módulos modificados", "✅ OK", "SYNTAX_OK sin advertencias"],
    ["calcular_indice_participacion() — 4 casos", "✅ OK", "Crítico:7.25 · Preventivo:29.5 · Estable:53.25 · Óptimo:77.5"],
    ["clasificar_estado_alumno() — 4 casos", "✅ OK", "Los 4 estados clasifican correctamente"],
    ["POST /simulador/generar_plan (Crítico)", "✅ OK", "HTTP 200 · estado=Crítico · Motor=Sintetizador RAG Local"],
    ["POST /simulador/generar_plan (Óptimo)", "✅ OK", "HTTP 200 · estado=Óptimo · índice=77.5"],
    ["httpx 0.29.0 instalado", "✅ OK", "Python 3.13"],
    ["Todos los archivos .py compilan", "✅ OK", "ALL_FILES_SYNTAX_OK"],
]
story.append(tabla_corp(resultados, [6*cm, 2*cm, 9*cm]))

story.append(PageBreak())

# ── 11. GLOSARIO ───────────────────────────────────────────────────────────────
story += seccion("11. Glosario")
glosario = [
    ["Término", "Definición"],
    ["RAG", "Retrieval-Augmented Generation: combina búsqueda vectorial con síntesis de texto para respuestas contextualizadas"],
    ["TF-IDF", "Term Frequency–Inverse Document Frequency: peso estadístico de palabras para medir relevancia sin embeddings neurales"],
    ["xAPI", "Experience API (Tin Can API): estándar de seguimiento de experiencias de aprendizaje digital"],
    ["índice_participacion", "Promedio de raisedhands + VisITedResources + AnnouncementsView + Discussion (escala 0–100)"],
    ["LMS", "Learning Management System: plataforma de gestión de aprendizaje (aquí simulada con recurso_lectura.html)"],
    ["ANOVA", "Analysis of Variance: prueba estadística para comparar medias entre más de dos grupos"],
    ["Eta²", "Medida del tamaño del efecto en ANOVA: proporción de varianza total explicada por el factor (participación)"],
    ["Chunk", "Fragmento de texto de ~400 tokens extraído del contenido del LMS para indexado vectorial"],
    ["SPA", "Single Page Application: aplicación web que carga una sola página HTML y actualiza el contenido dinámicamente con JS"],
    ["Uvicorn", "Servidor ASGI ultrarrápido que sirve aplicaciones FastAPI en producción"],
    ["Pydantic", "Librería Python de validación de datos por tipos; usada por FastAPI para validar payloads de la API"],
    ["CORS", "Cross-Origin Resource Sharing: política HTTP que permite al frontend (puerto 3000) llamar al backend (8000)"],
    ["Watchdog", "Librería Python que monitorea cambios en el sistema de archivos; activa recarga automática en run.py"],
    ["Ollama", "Motor de LLM local (llama3, mistral, etc.) que STACKFORGE usa opcionalmente para enriquecer el RAG"],
    ["Fallback", "Comportamiento alternativo activado cuando el servicio principal no está disponible (ej.: JS local si API no responde)"],
]
story.append(tabla_corp(glosario, [4*cm, 13*cm]))

# ── CIERRE ─────────────────────────────────────────────────────────────────────
story.append(Spacer(1, 0.5*cm))
story.append(hr(AZUL_CORP, 1.2))
story.append(Paragraph(
    "STACKFORGE — Documentación Técnica v2.0  |  Generado automáticamente con ReportLab",
    ParagraphStyle("footer_doc", fontSize=8, textColor=colors.HexColor("#9CA3AF"),
    fontName="Helvetica-Oblique", alignment=TA_CENTER)))

# ── Construcción del PDF ────────────────────────────────────────────────────────
doc = SimpleDocTemplate(
    str(SALIDA),
    pagesize=A4,
    topMargin=1.8*cm,
    bottomMargin=1.4*cm,
    leftMargin=1.8*cm,
    rightMargin=1.8*cm,
    title="STACKFORGE — Documentación Técnica",
    author="STACKFORGE AI System",
    subject="Plataforma de Analítica Educativa con IA",
    creator="ReportLab + Antigravity AI",
)

doc.build(story, onFirstPage=_encabezado_pie, onLaterPages=_encabezado_pie)
print(f"PDF generado exitosamente: {SALIDA}")
