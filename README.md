# STACKFORGE — Plataforma de Analítica Educativa con IA

Sistema integral de seguimiento y alertas tempranas para estudiantes, con backend FastAPI, frontend SPA y módulo RAG.

---

## Estructura del Proyecto

```
STACKFORGE/
├── run.py                    # Launcher DevOps: inicia ambos servidores y abre el navegador
├── requirements.txt          # Dependencias Python
├── package.json              # Script de build para Tailwind CSS
│
├── data/
│   ├── xAPI-Edu-Data_enriched.csv   # Dataset de 480 alumnos con métricas de participación
│   ├── plataforma_educativa.db      # SQLite: alumnos, intentos_lectura, estado_recursos
│   └── vector_store_lms.json        # Base vectorial TF-IDF para el módulo RAG
│
├── backend/
│   ├── servidor_api.py       # FastAPI: endpoints REST + CORS
│   ├── inicializar_db.py     # Crea y puebla la base de datos SQLite
│   ├── procesar_dataset.py   # Genera el CSV enriquecido desde el raw
│   ├── sistema_alertas.py    # Evalúa alertas académicas por alumno
│   ├── analisis_academico.py # Rankings de asignaturas y avance individual
│   ├── validar_indice.py     # ANOVA / Eta² + genera grafico_validacion.png
│   ├── generar_pdf_reporte.py# ReportLab → Reporte_Alertas_Docente.pdf
│   └── asistente_rag.py      # Módulo RAG: TF-IDF + Ollama (opcional)
│
├── frontend/
│   ├── index.html            # SPA unificada (Docente + Estudiante + Lectura)
│   ├── styles.css            # Tailwind CSS compilado (producción)
│   ├── input.css             # Fuente Tailwind para rebuild
│   ├── dashboard_docente.html
│   ├── dashboard_alumno.html
│   └── recurso_lectura.html
│
└── reports/
    ├── grafico_validacion.png
    └── Reporte_Alertas_Docente.pdf
```

---

## Inicio Rápido

### 1. Instalar dependencias Python

```powershell
pip install -r requirements.txt
```

> **Nota:** Si usas Python 3.13, reemplaza `pip` por:
> `C:/Users/TAQUIRI/AppData/Local/Programs/Python/Python313/python.exe -m pip install -r requirements.txt`

### 2. (Opcional) Reconstruir CSS de Tailwind

Solo si modificaste clases en `frontend/index.html`:

```powershell
npm install
npm run build:css
```

### 3. Lanzar el sistema completo

```powershell
python run.py
```

El launcher realiza automáticamente:
- ✅ Verifica carpetas del proyecto
- ✅ Inicializa la base de datos si no existe (`backend/inicializar_db.py`)
- ✅ Arranca FastAPI en `http://127.0.0.1:8000`
- ✅ Arranca el servidor frontend en `http://localhost:3000`
- ✅ Abre el navegador en `http://localhost:3000`
- ✅ Captura `Ctrl+C` y detiene ambos servidores limpiamente

---

## Endpoints de la API (puerto 8000)

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/alumnos/riesgo` | Lista de alumnos con participación < 25% |
| `GET` | `/reporte/temas` | Ranking de asignaturas críticas |
| `POST` | `/lectura/registrar_intento` | Valida respuesta del alumno y habilita "Marcar como leído" |

Body del POST:
```json
{ "alumno_id": "A042", "tema": "Algebra", "respuesta": "respuesta del alumno" }
```

---

## Módulo de IA (RAG)

`backend/asistente_rag.py` proporciona análisis pedagógico personalizado:

```powershell
python backend/asistente_rag.py
```

- Indexa el contenido del LMS con TF-IDF vectorial
- Recupera la ficha analítica del alumno desde el CSV y la base de datos
- Genera planes de intervención pedagógica
- Se conecta a **Ollama** (si está instalado) para respuestas LLM reales, o usa el sintetizador local como fallback

**Consulta de ejemplo:**
```
¿Por qué el alumno A003 tiene alertas de riesgo y qué plan de intervención pedagógica me sugieres?
```

---

## Vista del Sistema

### Vista Docente
- Dashboard con alumnos en riesgo (`participación < 25%`)
- Ranking de asignaturas críticas
- Validación estadística (ANOVA, Eta²) con gráfico boxplot
- Botón de descarga del PDF institucional

### Portal Estudiante (ej. A042)
- Perfil con velocímetro SVG de participación vs. promedio del salón
- Alertas personalizadas en tiempo real
- Roadmap de lecturas (completadas / pendientes)
- Modal interactivo con micro-cuestionario y botón "Marcar como leído"

---

## Tecnologías

| Capa | Tecnología |
|------|-----------|
| Backend | Python 3.13, FastAPI, Uvicorn |
| Base de datos | SQLite 3, Pandas |
| Estadística | SciPy (ANOVA), Matplotlib, Seaborn |
| PDF | ReportLab |
| IA / RAG | NumPy TF-IDF, Ollama (opcional) |
| Frontend | HTML5, Tailwind CSS v4 (CLI build) |
| Orquestación | Python `subprocess`, `threading`, `http.server` |
