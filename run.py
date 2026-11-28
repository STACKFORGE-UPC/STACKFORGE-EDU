import http.server
import socket
import socketserver
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parent
CARPETA_DATA = RAIZ_PROYECTO / "data"
CARPETA_BACKEND = RAIZ_PROYECTO / "backend"
CARPETA_FRONTEND = RAIZ_PROYECTO / "frontend"
CARPETA_REPORTS = RAIZ_PROYECTO / "reports"

RUTA_DB = CARPETA_DATA / "plataforma_educativa.db"
PUERTO_BACKEND = 8000
PUERTO_FRONTEND = 3000
URL_FRONTEND = f"http://localhost:{PUERTO_FRONTEND}"


class FrontendHandler(http.server.SimpleHTTPRequestHandler):
    """Sirve frontend/ en la raíz y expone /reports y /data para recursos del dashboard."""

    def translate_path(self, path: str) -> str:
        ruta_limpia = path.split("?", 1)[0].split("#", 1)[0]
        if ruta_limpia.startswith("/reports/"):
            rel = ruta_limpia.removeprefix("/reports/")
            return str(CARPETA_REPORTS / rel)
        if ruta_limpia.startswith("/data/"):
            rel = ruta_limpia.removeprefix("/data/")
            return str(CARPETA_DATA / rel)
        return super().translate_path(path)

    def log_message(self, format: str, *args: object) -> None:
        # Silenciar logs HTTP verbosos en consola para mantener salida limpia
        pass


class ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def verificar_entorno() -> None:
    """Verifica carpetas del proyecto e inicializa la base de datos si falta."""
    for carpeta in (CARPETA_DATA, CARPETA_BACKEND, CARPETA_FRONTEND, CARPETA_REPORTS):
        carpeta.mkdir(parents=True, exist_ok=True)

    db_valida = False
    if RUTA_DB.exists():
        try:
            with sqlite3.connect(RUTA_DB) as conn:
                existe_tabla = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alumnos';"
                ).fetchone()
                db_valida = existe_tabla is not None
        except sqlite3.Error:
            db_valida = False

    if not db_valida:
        print("[1/4] Base de datos no inicializada. Ejecutando backend/inicializar_db.py ...")
        subprocess.run(
            [sys.executable, str(CARPETA_BACKEND / "inicializar_db.py")],
            check=True,
        )
    else:
        print(f"[1/4] Estructura y base de datos verificadas ({RUTA_DB.name}).")


def esperar_puerto(host: str, puerto: int, timeout: float = 10.0) -> bool:
    """Espera hasta que un puerto TCP acepte conexiones."""
    inicio = time.monotonic()
    while time.monotonic() - inicio < timeout:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.3)
            if sock.connect_ex((host, puerto)) == 0:
                return True
        time.sleep(0.2)
    return False


def detener_proceso(proc: subprocess.Popen[bytes] | None) -> None:
    """Detiene de forma ordenada un subproceso en ejecución."""
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


def main() -> None:
    verificar_entorno()

    # 2. Lanzar servidor Backend (FastAPI + Uvicorn en puerto 8000)
    print(f"[2/4] Iniciando servidor Backend (FastAPI) en http://127.0.0.1:{PUERTO_BACKEND} ...")
    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "servidor_api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PUERTO_BACKEND),
        ],
        cwd=str(CARPETA_BACKEND),
    )

    # 3. Lanzar servidor Frontend (HTTP Server en puerto 3000)
    handler = lambda *args, **kwargs: FrontendHandler(
        *args, directory=str(CARPETA_FRONTEND), **kwargs
    )
    httpd = ReusableTCPServer(("127.0.0.1", PUERTO_FRONTEND), handler)
    frontend_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    frontend_thread.start()
    print(f"[3/4] Iniciando servidor Frontend (HTTP) en {URL_FRONTEND} ...")

    try:
        esperar_puerto("127.0.0.1", PUERTO_BACKEND, timeout=10.0)
        esperar_puerto("127.0.0.1", PUERTO_FRONTEND, timeout=5.0)

        # 4. Abrir navegador
        print(f"[4/4] Abriendo navegador en {URL_FRONTEND} ...")
        print("Presiona Ctrl + C para detener ambos servidores de forma segura.")
        webbrowser.open(URL_FRONTEND)

        while backend_proc.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nDeteniendo servidores de forma ordenada...")
    finally:
        httpd.shutdown()
        httpd.server_close()
        detener_proceso(backend_proc)
        print("Servidores detenidos correctamente. Puertos liberados.")


if __name__ == "__main__":
    main()
