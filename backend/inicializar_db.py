import csv
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
CARPETA_DATA = RAIZ_PROYECTO / "data"
RUTA_CSV = CARPETA_DATA / "xAPI-Edu-Data_enriched.csv"
RUTA_DB = CARPETA_DATA / "plataforma_educativa.db"


def conectar(ruta_db: str | Path = RUTA_DB) -> sqlite3.Connection:
    """Abre una conexión SQLite con claves foráneas habilitadas."""
    conn = sqlite3.connect(ruta_db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def inicializar_base_datos(
    ruta_csv: str | Path = RUTA_CSV,
    ruta_db: str | Path = RUTA_DB,
) -> int:
    """
    Crea las tablas alumnos, intentos_lectura y estado_recursos,
    e importa los datos básicos desde xAPI-Edu-Data_enriched.csv.
    """
    with conectar(ruta_db) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS alumnos (
                alumno_id TEXT PRIMARY KEY,
                StageID TEXT NOT NULL,
                GradeID TEXT NOT NULL,
                Topic TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS intentos_lectura (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                tema TEXT NOT NULL,
                numero_intento INTEGER NOT NULL,
                respuesta_correcta INTEGER NOT NULL CHECK (respuesta_correcta IN (0, 1)),
                fecha_hora TEXT NOT NULL,
                FOREIGN KEY (alumno_id) REFERENCES alumnos (alumno_id)
            );

            CREATE TABLE IF NOT EXISTS estado_recursos (
                alumno_id TEXT NOT NULL,
                tema TEXT NOT NULL,
                marcado_leido INTEGER NOT NULL DEFAULT 0 CHECK (marcado_leido IN (0, 1)),
                PRIMARY KEY (alumno_id, tema),
                FOREIGN KEY (alumno_id) REFERENCES alumnos (alumno_id)
            );
            """
        )

        with open(ruta_csv, mode="r", encoding="utf-8", newline="") as archivo:
            lector = csv.DictReader(archivo)
            registros = [
                (
                    fila["alumno_id"],
                    fila["StageID"],
                    fila["GradeID"],
                    fila["Topic"],
                )
                for fila in lector
            ]

        conn.executemany(
            """
            INSERT OR IGNORE INTO alumnos (alumno_id, StageID, GradeID, Topic)
            VALUES (?, ?, ?, ?);
            """,
            registros,
        )

        total_alumnos = conn.execute("SELECT COUNT(*) FROM alumnos;").fetchone()[0]
    return int(total_alumnos)


def registrar_intento(
    alumno_id: str,
    tema: str,
    respuesta_correcta: bool,
    ruta_db: str | Path = RUTA_DB,
) -> dict[str, Any]:
    """
    Registra un nuevo intento en intentos_lectura calculando el numero_intento
    de forma incremental para (alumno_id, tema).
    """
    fecha_hora = datetime.now().isoformat(timespec="seconds")

    with conectar(ruta_db) as conn:
        ultimo_intento = conn.execute(
            """
            SELECT COALESCE(MAX(numero_intento), 0)
            FROM intentos_lectura
            WHERE alumno_id = ? AND tema = ?;
            """,
            (alumno_id, tema),
        ).fetchone()[0]

        numero_intento = int(ultimo_intento) + 1
        cursor = conn.execute(
            """
            INSERT INTO intentos_lectura (
                alumno_id, tema, numero_intento, respuesta_correcta, fecha_hora
            )
            VALUES (?, ?, ?, ?, ?);
            """,
            (alumno_id, tema, numero_intento, int(bool(respuesta_correcta)), fecha_hora),
        )

        conn.execute(
            """
            INSERT OR IGNORE INTO estado_recursos (alumno_id, tema, marcado_leido)
            VALUES (?, ?, 0);
            """,
            (alumno_id, tema),
        )

    return {
        "id": cursor.lastrowid,
        "alumno_id": alumno_id,
        "tema": tema,
        "numero_intento": numero_intento,
        "respuesta_correcta": bool(respuesta_correcta),
        "fecha_hora": fecha_hora,
    }


def puede_marcar_leido(
    alumno_id: str,
    tema: str,
    ruta_db: str | Path = RUTA_DB,
) -> bool:
    """
    Devuelve True si el alumno cuenta con al menos una respuesta correcta
    registrada para ese tema en intentos_lectura.
    """
    with conectar(ruta_db) as conn:
        fila = conn.execute(
            """
            SELECT 1
            FROM intentos_lectura
            WHERE alumno_id = ? AND tema = ? AND respuesta_correcta = 1
            LIMIT 1;
            """,
            (alumno_id, tema),
        ).fetchone()
    return fila is not None


def marcar_recurso_leido(
    alumno_id: str,
    tema: str,
    ruta_db: str | Path = RUTA_DB,
) -> bool:
    """
    Marca el recurso como leído en estado_recursos solo si el alumno
    superó previamente el micro-cuestionario del tema.
    """
    if not puede_marcar_leido(alumno_id, tema, ruta_db):
        return False

    with conectar(ruta_db) as conn:
        conn.execute(
            """
            INSERT INTO estado_recursos (alumno_id, tema, marcado_leido)
            VALUES (?, ?, 1)
            ON CONFLICT (alumno_id, tema)
            DO UPDATE SET marcado_leido = 1;
            """,
            (alumno_id, tema),
        )
    return True


if __name__ == "__main__":
    total = inicializar_base_datos()
    print(f"Base de datos inicializada en: {RUTA_DB}")
    print(f"Alumnos importados en tabla 'alumnos': {total}")

    # Demostración rápida de las funciones auxiliares
    intento_1 = registrar_intento("A001", "IT", False)
    print("Intento 1 registrado:", intento_1)
    print("¿Puede marcar como leído tras intento 1?:", puede_marcar_leido("A001", "IT"))

    intento_2 = registrar_intento("A001", "IT", True)
    print("Intento 2 registrado:", intento_2)
    print("¿Puede marcar como leído tras intento 2?:", puede_marcar_leido("A001", "IT"))
    print("¿Marcado como leído?:", marcar_recurso_leido("A001", "IT"))
